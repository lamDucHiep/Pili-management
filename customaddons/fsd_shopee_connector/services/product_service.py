# -*- coding: utf-8 -*-
import json

from odoo import _, api, fields, SUPERUSER_ID
from odoo.exceptions import UserError

from .shopee_client_factory import ShopeeClientFactory


class ShopeeProductService:
    def __init__(self, account):
        self.account = account
        self.env = account.env
        self.client = ShopeeClientFactory.get_client(account)

    def import_mock_products(self):
        if self.account.environment != 'mock':
            raise UserError(_('Mock product import is only available in mock environment.'))
        return self.import_products(operation='import_product_mock')

    def import_products(self, operation='import_product'):
        created = 0
        updated = 0
        skipped = 0
        received = 0
        offset = 0
        page_size = 50

        while True:
            response = self.client.list_products(offset=offset, page_size=page_size)
            list_products = self._extract_product_list(response)
            received += len(list_products)

            for product_data in self._expand_product_payloads(list_products):
                normalized = self._normalize_product_payload(product_data)
                if not normalized.get('item_id') or not normalized.get('seller_sku'):
                    skipped += 1
                    self._log_product_not_found(normalized or product_data, operation=operation)
                    continue
                product = self.find_odoo_product(
                    seller_sku=normalized.get('seller_sku'),
                    item_id=normalized.get('item_id'),
                    model_id=normalized.get('model_id'),
                    log_error=False,
                )
                if not product:
                    skipped += 1
                    self._log_product_not_found(normalized, operation=operation)
                    continue

                mapping = self._find_mapping(
                    seller_sku=normalized.get('seller_sku'),
                    item_id=normalized.get('item_id'),
                    model_id=normalized.get('model_id'),
                )
                vals = self._prepare_mapping_vals(product, normalized)
                if mapping:
                    mapping.write(vals)
                    updated += 1
                else:
                    self.env['shopee.product.mapping'].create(vals)
                    created += 1

            if len(list_products) < page_size:
                break
            offset += page_size

        self.account._log_sync(
            operation=operation,
            endpoint='mock://product/list' if self.account.environment == 'mock' else '/api/v2/product/get_item_list',
            method='MOCK' if self.account.environment == 'mock' else 'GET',
            request_payload={'account_id': self.account.id},
            response_payload={
                'received': received,
                'created': created,
                'updated': updated,
                'skipped': skipped,
            },
            status='success',
        )
        return {
            'received': received,
            'created': created,
            'updated': updated,
            'skipped': skipped,
        }

    def sync_categories(self):
        response = self.client.get_categories()
        categories = self._extract_category_list(response)
        Category = self.env['shopee.category'].sudo()
        existing = Category.search([('account_id', '=', self.account.id)])
        existing_by_id = {
            category.shopee_category_id: category
            for category in existing
        }
        seen_ids = set()
        created = 0
        updated = 0

        for category_data in categories:
            normalized = self._normalize_category_payload(category_data)
            if not normalized.get('shopee_category_id') or not normalized.get('name'):
                continue
            seen_ids.add(normalized['shopee_category_id'])
            category = existing_by_id.get(normalized['shopee_category_id'])
            vals = {
                'account_id': self.account.id,
                'shopee_category_id': normalized['shopee_category_id'],
                'name': normalized['name'],
                'complete_name': normalized['name'],
                'parent_shopee_category_id': normalized.get('parent_shopee_category_id') or '',
                'is_leaf': normalized.get('is_leaf', True),
                'active': True,
            }
            if category:
                category.write(vals)
                updated += 1
            else:
                category = Category.create(vals)
                existing_by_id[category.shopee_category_id] = category
                created += 1

            if self.account.environment == 'mock' and category.is_leaf:
                self._sync_size_chart_templates(category)

        self._link_category_parents(existing_by_id)
        deactivated = existing.filtered(lambda category: category.shopee_category_id not in seen_ids)
        if deactivated:
            deactivated.write({'active': False})

        self.account._log_sync(
            operation='sync_categories',
            endpoint='/api/v2/product/get_category',
            method='MOCK' if self.account.environment == 'mock' else 'GET',
            request_payload={'account_id': self.account.id},
            response_payload={
                'received': len(categories),
                'created': created,
                'updated': updated,
                'deactivated': len(deactivated),
            },
            status='success',
        )
        return {
            'received': len(categories),
            'created': created,
            'updated': updated,
            'deactivated': len(deactivated),
        }

    def sync_category_metadata(self, category, language='en'):
        category.ensure_one()
        if category.account_id != self.account or not category.is_leaf:
            raise UserError(_('Select a leaf Shopee category belonging to this account.'))
        category = category.sudo()
        category_id = int(category.shopee_category_id)
        attribute_response = self.client.get_attribute_tree([category_id], language=language)
        limit_response = self.client.get_item_limit(category_id)
        brand_count, brand_mandatory = self._sync_category_brands(category, language=language)
        attribute_count = self._sync_category_attributes(category, attribute_response)
        channel_count = self.sync_logistics_channels()
        size_chart_count = self._sync_size_chart_templates(category)

        weight_limit = limit_response.get('weight_limit') or {}
        dimension_limit = limit_response.get('dimension_limit') or {}
        gtin_limit = limit_response.get('gtin_limit') or {}
        dts_limit = limit_response.get('dts_limit') or {}
        pre_order_limit = dts_limit.get('days_to_ship_limit') or {}
        size_chart_limit = limit_response.get('size_chart_limit') or {}
        gtin_rule = str(gtin_limit.get('gtin_validation_rule') or 'OPTIONAL').upper()
        if gtin_rule not in ('MANDATORY', 'FLEXIBLE', 'OPTIONAL'):
            gtin_rule = 'OPTIONAL'
        category.write({
            'metadata_synced_at': fields.Datetime.now(),
            'weight_mandatory': bool(weight_limit.get('weight_mandatory', True)),
            'dimension_mandatory': bool(dimension_limit.get('dimension_mandatory')),
            'gtin_validation_rule': gtin_rule,
            'brand_mandatory': brand_mandatory,
            'pre_order_min_days': int(pre_order_limit.get('min_limit') or 0),
            'pre_order_max_days': int(pre_order_limit.get('max_limit') or 0),
            'non_pre_order_days_to_ship': int(dts_limit.get('non_pre_order_days_to_ship') or 0),
            'size_chart_mandatory': bool(size_chart_limit.get('size_chart_mandatory')),
            'support_image_size_chart': bool(size_chart_limit.get('support_image_size_chart')),
            'support_template_size_chart': bool(size_chart_limit.get('support_template_size_chart')),
        })
        result = {
            'attribute_count': attribute_count,
            'brand_count': brand_count,
            'channel_count': channel_count,
            'size_chart_count': size_chart_count,
            'weight_mandatory': category.weight_mandatory,
            'dimension_mandatory': category.dimension_mandatory,
            'gtin_validation_rule': category.gtin_validation_rule,
            'brand_mandatory': category.brand_mandatory,
            'size_chart_mandatory': category.size_chart_mandatory,
        }
        self.account._log_sync(
            operation='sync_product_requirements',
            endpoint='product_metadata',
            method='MOCK' if self.account.environment == 'mock' else 'GET',
            request_payload={'category_id': category_id, 'language': language},
            response_payload=result,
            status='success',
        )
        return result

    def sync_logistics_channels(self):
        response = self.client.get_logistics_channel_list()
        channel_payloads = response.get('logistics_channel_list') or response.get('channel_list') or []
        Channel = self.env['shopee.logistics.channel'].sudo()
        existing = Channel.search([('account_id', '=', self.account.id)])
        existing_by_id = {channel.shopee_logistic_id: channel for channel in existing}
        seen = set()
        for payload in channel_payloads:
            logistic_id = str(payload.get('logistics_channel_id') or payload.get('logistic_id') or '')
            if not logistic_id:
                continue
            seen.add(logistic_id)
            weight_limit = payload.get('weight_limit') or {}
            dimension_limit = payload.get('item_max_dimension') or {}
            volume_limit = payload.get('volume_limit') or {}
            vals = {
                'account_id': self.account.id,
                'shopee_logistic_id': logistic_id,
                'name': payload.get('logistics_channel_name') or payload.get('logistic_name') or logistic_id,
                'active': True,
                'shop_enabled': bool(payload.get('enabled')),
                'force_enable': bool(payload.get('force_enable')),
                'compulsory_channel': bool(payload.get('compulsory_channel')),
                'fee_type': payload.get('fee_type') if payload.get('fee_type') in (
                    'SIZE_SELECTION', 'SIZE_INPUT', 'FIXED_DEFAULT_PRICE', 'CUSTOM_PRICE'
                ) else False,
                'item_min_weight': float(weight_limit.get('item_min_weight') or 0.0),
                'item_max_weight': float(weight_limit.get('item_max_weight') or 0.0),
                'max_height': float(dimension_limit.get('height') or 0.0),
                'max_width': float(dimension_limit.get('width') or 0.0),
                'max_length': float(dimension_limit.get('length') or 0.0),
                'max_dimension_sum': float(dimension_limit.get('dimension_sum') or 0.0),
                'max_volume': float(volume_limit.get('item_max_volume') or 0.0),
                'relation_rules_json': json.dumps(payload.get('channel_relation_rules') or []),
            }
            channel = existing_by_id.get(logistic_id)
            if channel:
                channel.write(vals)
            else:
                channel = Channel.create(vals)
                existing_by_id[logistic_id] = channel
            channel.size_ids.unlink()
            for size in payload.get('size_list') or []:
                size_id = str(size.get('size_id') or '')
                if size_id:
                    self.env['shopee.logistics.channel.size'].sudo().create({
                        'channel_id': channel.id,
                        'shopee_size_id': size_id,
                        'name': size.get('name') or size_id,
                        'default_price': float(size.get('default_price') or 0.0),
                    })
        stale = existing.filtered(lambda channel: channel.shopee_logistic_id not in seen)
        if stale:
            stale.write({'active': False})
        return len(seen)

    def _sync_size_chart_templates(self, category):
        category.size_chart_template_ids.unlink()
        response = self.client.get_size_chart_list(int(category.shopee_category_id))
        templates = response.get('size_chart_list') or []
        count = 0
        for payload in templates:
            template_id = str(payload.get('size_chart_id') or '')
            if not template_id:
                continue
            self.env['shopee.category.size.chart.template'].sudo().create({
                'category_id': category.id,
                'shopee_size_chart_id': template_id,
                'name': payload.get('name') or payload.get('size_chart_name') or ('Size Chart %s' % template_id),
                'active': True,
            })
            count += 1
        return count

    def upload_image(self, image_data, image_name=None):
        return self.client.upload_image(image_data=image_data, image_name=image_name)

    def _sync_category_attributes(self, category, response):
        category.attribute_ids.unlink()
        result_list = response.get('list') or response.get('category_list') or []
        category_payload = next((
            item for item in result_list
            if str(item.get('category_id') or '') == category.shopee_category_id
        ), result_list[0] if result_list else {})
        attribute_tree = category_payload.get('attribute_tree') or category_payload.get('attribute_list') or []
        count = 0
        for sequence, payload in enumerate(attribute_tree, start=1):
            count += self._create_category_attribute(category, payload, sequence=sequence)
        return count

    def _create_category_attribute(self, category, payload, sequence=10, parent_value=False, dependency_path=''):
        attribute_id = str(payload.get('attribute_id') or '')
        if not attribute_id:
            return 0
        info = payload.get('attribute_info') or {}
        path = '%s/%s' % (dependency_path, attribute_id) if dependency_path else attribute_id
        attribute = self.env['shopee.category.attribute'].sudo().create({
            'category_id': category.id,
            'shopee_attribute_id': attribute_id,
            'dependency_path': path,
            'parent_value_id': parent_value.id if parent_value else False,
            'name': payload.get('name') or payload.get('attribute_name') or attribute_id,
            'sequence': sequence,
            'mandatory': bool(payload.get('mandatory')),
            'input_type': int(info.get('input_type') or 0),
            'validation_type': int(info.get('input_validation_type') or 0),
            'format_type': int(info.get('format_type') or 0),
            'max_value_count': int(info.get('max_value_count') or 1),
            'support_search_value': bool(info.get('support_search_value')),
            'units_json': json.dumps(info.get('attribute_unit_list') or []),
        })
        count = 1
        seen_value_ids = set()
        for value_payload in payload.get('attribute_value_list') or []:
            value_id = str(value_payload.get('value_id') if value_payload.get('value_id') is not None else '')
            if not value_id:
                continue
            seen_value_ids.add(value_id)
            value = self.env['shopee.category.attribute.value'].sudo().create({
                'attribute_id': attribute.id,
                'shopee_value_id': value_id,
                'name': value_payload.get('name') or value_payload.get('original_value_name') or value_id,
                'value_unit': value_payload.get('value_unit') or '',
            })
            for child_sequence, child in enumerate(value_payload.get('child_attribute_list') or [], start=1):
                count += self._create_category_attribute(
                    category, child, sequence=child_sequence,
                    parent_value=value, dependency_path='%s:%s' % (path, value_id),
                )
        if attribute.support_search_value:
            self._sync_searchable_attribute_values(attribute, seen_value_ids)
        return count

    def _sync_searchable_attribute_values(self, attribute, seen_value_ids=None):
        seen_value_ids = set(seen_value_ids or [])
        cursor = 0
        while True:
            response = self.client.search_attribute_value_list(
                int(attribute.shopee_attribute_id), value_name='', cursor=cursor, limit=100,
            )
            for value_payload in response.get('value_list') or []:
                value_id = str(value_payload.get('value_id') if value_payload.get('value_id') is not None else '')
                value_name = value_payload.get('value_name') or value_payload.get('name') or ''
                if not value_id or not value_name or value_id in seen_value_ids:
                    continue
                self.env['shopee.category.attribute.value'].sudo().create({
                    'attribute_id': attribute.id,
                    'shopee_value_id': value_id,
                    'name': value_name,
                    'value_unit': value_payload.get('value_unit') or '',
                })
                seen_value_ids.add(value_id)
            page_info = response.get('page_info') or {}
            if not page_info.get('has_next'):
                break
            next_cursor = int(page_info.get('cursor') or 0)
            if next_cursor <= cursor:
                break
            cursor = next_cursor

    def _sync_category_brands(self, category, language='en'):
        category.brand_ids.unlink()
        offset = 0
        brand_count = 0
        mandatory = False
        while True:
            response = self.client.get_brand_list(
                int(category.shopee_category_id), offset=offset, page_size=100, status=1, language=language,
            )
            mandatory = mandatory or bool(response.get('is_mandatory'))
            for brand in response.get('brand_list') or []:
                brand_id = str(brand.get('brand_id') if brand.get('brand_id') is not None else '')
                original_name = brand.get('original_brand_name') or brand.get('display_brand_name') or ''
                if not brand_id or not original_name:
                    continue
                self.env['shopee.category.brand'].sudo().create({
                    'category_id': category.id,
                    'shopee_brand_id': brand_id,
                    'original_name': original_name,
                    'name': brand.get('display_brand_name') or original_name,
                })
                brand_count += 1
            if not response.get('has_next_page'):
                break
            next_offset = int(response.get('next_offset') or 0)
            if next_offset <= offset:
                break
            offset = next_offset
        return brand_count, mandatory

    def push_product(self, product_template, payload):
        self._validate_push_payload(product_template, payload)
        payload = dict(payload)
        self._attach_product_images(payload)
        add_item_payload = self._prepare_add_item_payload(payload)
        response = self.client.add_item(add_item_payload)
        item_id = str(response.get('item_id') or '')
        if not item_id and isinstance(response.get('item'), dict):
            item_id = str(response['item'].get('item_id') or '')
        if not item_id:
            raise UserError(_('Shopee response did not include item_id.'))

        try:
            result = self._finalize_pushed_product_mapping(
                payload=payload,
                add_item_response=response,
                item_id=item_id,
            )
        except Exception as error:
            cleanup_error = self._cleanup_created_item(item_id, error)
            if cleanup_error:
                raise UserError(_(
                    'Shopee item was created but product push failed before mappings were saved. '
                    'Cleanup delete_item also failed for item_id %(item_id)s. '
                    'Original error: %(original_error)s. Cleanup error: %(cleanup_error)s'
                ) % {
                    'item_id': item_id,
                    'original_error': error,
                    'cleanup_error': cleanup_error,
                }) from error
            raise UserError(_(
                'Shopee item was created but product push failed before mappings were saved. '
                'Cleanup delete_item completed for item_id %(item_id)s. Original error: %(original_error)s'
            ) % {
                'item_id': item_id,
                'original_error': error,
            }) from error

        return {
            'item_id': item_id,
            'mapping_count': result['mapping_count'],
            'raw': response,
            'variation_raw': result['variation_response'],
        }

    def _finalize_pushed_product_mapping(self, payload, add_item_response, item_id):
        tier_variation = payload.get('tier_variation') or []
        variant_models = payload.get('model_list') or []
        variation_response = {}
        if tier_variation:
            variation_payload = self._prepare_tier_variation_payload(item_id, payload)
            variation_response = self.client.init_tier_variation(variation_payload)

        mapping_count = 0
        response_models = self._response_model_map(variation_response)
        if tier_variation and not response_models:
            response_models = self._fetch_model_map(item_id)
        for model_payload in variant_models:
            product = self.env['product.product'].sudo().browse(model_payload.get('odoo_product_id'))
            if not product:
                continue
            seller_sku = model_payload.get('seller_sku')
            response_model = response_models.get(seller_sku, {})
            normalized = {
                'shop_id': str(add_item_response.get('shop_id') or self.account.shop_id or ''),
                'item_id': item_id,
                'model_id': str(response_model.get('model_id') or ''),
                'seller_sku': seller_sku,
                'item_name': payload.get('item_name') or '',
            }
            mapping = self._find_mapping(
                seller_sku=seller_sku,
                item_id=item_id,
                model_id=normalized.get('model_id'),
            )
            if not mapping:
                mapping = self.env['shopee.product.mapping'].sudo().search([
                    ('account_id', '=', self.account.id),
                    ('product_id', '=', product.id),
                    ('seller_sku', '=', seller_sku),
                ], limit=1)

            vals = self._prepare_mapping_vals(product, normalized)
            if mapping:
                mapping.write(vals)
            else:
                self.env['shopee.product.mapping'].sudo().create(vals)
            mapping_count += 1
        return {
            'mapping_count': mapping_count,
            'variation_response': variation_response,
        }

    def _cleanup_created_item(self, item_id, original_error):
        try:
            response = self.client.delete_item(item_id)
        except Exception as cleanup_error:
            self._log_push_cleanup(
                item_id=item_id,
                original_error=original_error,
                response_payload=getattr(cleanup_error, 'response_payload', {}),
                status='failed',
                error_message=str(cleanup_error),
            )
            return cleanup_error

        self._log_push_cleanup(
            item_id=item_id,
            original_error=original_error,
            response_payload=response,
            status='success',
        )
        return False

    def _log_push_cleanup(
        self,
        item_id,
        original_error,
        response_payload=None,
        status='success',
        error_message=False,
    ):
        log_vals = {
            'operation': 'push_product_cleanup_delete_item',
            'endpoint': '/api/v2/product/delete_item',
            'method': 'MOCK' if self.account.environment == 'mock' else 'POST',
            'request_payload': {
                'item_id': item_id,
                'original_error': str(original_error),
            },
            'response_payload': response_payload or {},
            'status': status,
            'error_message': error_message,
        }
        try:
            with self.env.registry.cursor() as cursor:
                cleanup_env = api.Environment(cursor, SUPERUSER_ID, dict(self.env.context))
                account = cleanup_env['shopee.account'].browse(self.account.id).exists()
                if account:
                    account._log_sync(**log_vals)
                    cursor.commit()
        except Exception:
            self.account._log_sync(**log_vals)

    def delete_product_mappings(self, mappings):
        mappings = mappings.sudo().filtered(lambda mapping: mapping.account_id == self.account)
        result = {
            'deleted_item_count': 0,
            'deleted_mapping_count': 0,
            'failed_item_count': 0,
            'failures': [],
        }
        if not mappings:
            return result

        mappings_by_item_id = {}
        for mapping in mappings:
            item_id = str(mapping.item_id or '')
            if item_id:
                mappings_by_item_id.setdefault(item_id, self.env['shopee.product.mapping'].sudo())
                mappings_by_item_id[item_id] |= mapping

        if not mappings_by_item_id:
            return {
                'deleted_item_count': 0,
                'deleted_mapping_count': 0,
                'failed_item_count': 1,
                'failures': [{
                    'item_id': '',
                    'error': _('Shopee mapping has no item_id to delete on Shopee.'),
                }],
            }

        for item_id, item_mappings in mappings_by_item_id.items():
            mapping_count = len(item_mappings)
            try:
                with self.env.cr.savepoint():
                    response = self.client.delete_item(item_id)
                    item_mappings.unlink()
            except Exception as error:
                if self._is_delete_item_already_absent_error(error):
                    response = getattr(error, 'response_payload', {}) or {}
                    item_mappings.unlink()
                    result['deleted_item_count'] += 1
                    result['deleted_mapping_count'] += mapping_count
                    self._log_delete_mapping(
                        item_id=item_id,
                        mapping_count=mapping_count,
                        response_payload=response,
                        status='success',
                        error_message=_('Shopee item was already absent; local mappings were removed.'),
                    )
                    continue

                failure = {
                    'item_id': item_id,
                    'error': str(error),
                    'response_payload': getattr(error, 'response_payload', {}) or {},
                }
                result['failures'].append(failure)
                result['failed_item_count'] += 1
                self._log_delete_mapping(
                    item_id=item_id,
                    mapping_count=mapping_count,
                    response_payload=failure['response_payload'],
                    status='failed',
                    error_message=str(error),
                )
                continue

            result['deleted_item_count'] += 1
            result['deleted_mapping_count'] += mapping_count
            self._log_delete_mapping(
                item_id=item_id,
                mapping_count=mapping_count,
                response_payload=response,
                status='success',
            )
        return result

    def _log_delete_mapping(
        self,
        item_id,
        mapping_count,
        response_payload=None,
        status='success',
        error_message=False,
    ):
        self.account._log_sync(
            operation='delete_product_mapping',
            endpoint='/api/v2/product/delete_item',
            method='MOCK' if self.account.environment == 'mock' else 'POST',
            request_payload={
                'item_id': item_id,
                'mapping_count': mapping_count,
            },
            response_payload=response_payload or {},
            status=status,
            error_message=error_message,
        )

    def _is_delete_item_already_absent_error(self, error):
        response_payload = getattr(error, 'response_payload', {}) or {}
        values = [
            response_payload.get('error') if isinstance(response_payload, dict) else '',
            response_payload.get('message') if isinstance(response_payload, dict) else '',
            str(error),
        ]
        haystack = ' '.join(str(value or '').lower() for value in values)
        return any(marker in haystack for marker in (
            'item_not_exist',
            'item_not_found',
            'not exist',
            'not found',
            'does not exist',
            'already deleted',
        ))

    def _extract_product_list(self, response):
        if not isinstance(response, dict):
            return []
        for field_name in ('products', 'item', 'item_list'):
            value = response.get(field_name)
            if isinstance(value, list):
                return value
        return []

    def _extract_category_list(self, response):
        if not isinstance(response, dict):
            return []
        for field_name in ('category_list', 'categories', 'category'):
            value = response.get(field_name)
            if isinstance(value, list):
                return value
        return []

    def _normalize_category_payload(self, category_data):
        if not isinstance(category_data, dict):
            return {}
        category_id = (
            category_data.get('category_id')
            or category_data.get('catid')
            or category_data.get('id')
        )
        parent_id = (
            category_data.get('parent_category_id')
            or category_data.get('parent_catid')
            or category_data.get('parent_id')
            or ''
        )
        name = (
            category_data.get('category_name')
            or category_data.get('display_name')
            or category_data.get('name')
            or ''
        )
        has_children = category_data.get('has_children')
        if has_children is None:
            has_children = category_data.get('has_child')
        is_leaf = category_data.get('is_leaf')
        if is_leaf is None:
            is_leaf = not bool(has_children)
        return {
            'shopee_category_id': str(category_id or ''),
            'parent_shopee_category_id': str(parent_id or ''),
            'name': name,
            'is_leaf': bool(is_leaf),
        }

    def _link_category_parents(self, categories_by_id):
        for category in categories_by_id.values():
            parent = categories_by_id.get(category.parent_shopee_category_id)
            complete_name = category.name
            if parent:
                complete_name = '%s / %s' % (parent.complete_name, category.name)
            category.write({
                'parent_id': parent.id if parent else False,
                'complete_name': complete_name,
            })

    def _expand_product_payloads(self, products):
        for product_data in products:
            item_id = product_data.get('item_id') if isinstance(product_data, dict) else False
            if not item_id or self.account.environment == 'mock':
                yield product_data
                continue

            base_items = self._get_real_item_base_payloads(item_id)
            model_items = self._get_real_model_payloads(item_id)
            if model_items:
                for model_data in model_items:
                    merged = dict(base_items[0] if base_items else product_data)
                    merged.update(model_data)
                    merged.setdefault('item_id', item_id)
                    yield merged
                continue

            if base_items:
                for base_item in base_items:
                    base_item.setdefault('item_id', item_id)
                    yield base_item
                continue

            yield product_data

    def _get_real_item_base_payloads(self, item_id):
        if not hasattr(self.client, 'get_item_base_info'):
            return []
        response = self.client.get_item_base_info([item_id])
        return self._extract_product_list(response)

    def _get_real_model_payloads(self, item_id):
        if not hasattr(self.client, 'get_model_list'):
            return []
        response = self.client.get_model_list(item_id)
        if not isinstance(response, dict):
            return []
        for field_name in ('model', 'model_list'):
            value = response.get(field_name)
            if isinstance(value, list):
                return value
        return []

    def _normalize_product_payload(self, product_data):
        if not isinstance(product_data, dict):
            return {}
        item_id = product_data.get('item_id')
        model_id = product_data.get('model_id')
        seller_sku = (
            product_data.get('seller_sku')
            or product_data.get('item_sku')
            or product_data.get('model_sku')
            or product_data.get('seller_stock_sku')
        )
        return {
            'shop_id': str(product_data.get('shop_id') or self.account.shop_id or ''),
            'item_id': str(item_id or ''),
            'model_id': str(model_id or ''),
            'seller_sku': seller_sku,
            'item_name': product_data.get('item_name') or product_data.get('model_name') or '',
        }

    def _normalize_pushed_product_payload(self, response, payload):
        response = response or {}
        item_id = response.get('item_id')
        model_id = response.get('model_id')
        if isinstance(response.get('item'), dict):
            item_id = item_id or response['item'].get('item_id')
            model_id = model_id or response['item'].get('model_id')
        return {
            'shop_id': str(response.get('shop_id') or self.account.shop_id or ''),
            'item_id': str(item_id or ''),
            'model_id': str(model_id or ''),
            'seller_sku': response.get('seller_sku') or payload.get('seller_sku'),
            'item_name': response.get('item_name') or payload.get('item_name') or '',
        }

    def _response_model_map(self, response):
        if not isinstance(response, dict):
            return {}
        model_list = response.get('model') or response.get('model_list') or []
        if isinstance(response.get('response'), dict):
            model_list = (
                response['response'].get('model')
                or response['response'].get('model_list')
                or model_list
            )
        return {
            model.get('model_sku') or model.get('seller_sku'): model
            for model in model_list
            if model.get('model_sku') or model.get('seller_sku')
        }

    def _fetch_model_map(self, item_id):
        if not hasattr(self.client, 'get_model_list'):
            return {}
        response = self.client.get_model_list(item_id)
        return self._response_model_map(response)

    def _prepare_add_item_payload(self, payload):
        add_item_payload = {
            key: value
            for key, value in payload.items()
            if key not in ('tier_variation', 'model_list', 'category_name')
        }
        model_list = payload.get('model_list') or []
        if model_list:
            model = model_list[0]
            add_item_payload.update({
                'original_price': float(model.get('original_price') or 0.0),
                'seller_stock': [{'stock': int(model.get('stock') or 0)}],
                'item_sku': model.get('seller_sku') or '',
            })
        if not add_item_payload.get('gtin_code'):
            category = self.env['shopee.category'].sudo().search([
                ('account_id', '=', self.account.id),
                ('shopee_category_id', '=', str(payload.get('category_id') or '')),
            ], limit=1)
            if category.gtin_validation_rule == 'FLEXIBLE':
                add_item_payload['gtin_code'] = model_list[0].get('gtin_code') if model_list else '00'
                add_item_payload['gtin_code'] = add_item_payload['gtin_code'] or '00'
            elif category.gtin_validation_rule == 'MANDATORY' and model_list:
                add_item_payload['gtin_code'] = model_list[0].get('gtin_code')
        return self._clean_payload(add_item_payload)

    def _prepare_tier_variation_payload(self, item_id, payload):
        models = []
        for model_payload in payload.get('model_list') or []:
            stock = int(model_payload.get('stock') or 0)
            models.append(self._clean_payload({
                'tier_index': model_payload.get('tier_index') or [],
                'original_price': float(model_payload.get('original_price') or 0.0),
                'model_sku': model_payload.get('seller_sku') or '',
                'seller_stock': [{'stock': stock}],
                'gtin_code': model_payload.get('gtin_code'),
            }))
        return {
            'item_id': int(item_id),
            'standardise_tier_variation': self._prepare_standardise_tier_variation(
                payload.get('tier_variation') or []
            ),
            'model': models,
        }

    def _prepare_standardise_tier_variation(self, tier_variation):
        standardise_tiers = []
        for tier in tier_variation:
            standardise_tiers.append({
                'variation_id': int(tier.get('variation_id') or 0),
                'variation_group_id': int(tier.get('variation_group_id') or 0),
                'variation_name': tier.get('name') or tier.get('variation_name') or '',
                'variation_option_list': [
                    self._prepare_standardise_variation_option(option)
                    for option in tier.get('option_list') or tier.get('variation_option_list') or []
                ],
            })
        return standardise_tiers

    def _prepare_standardise_variation_option(self, option):
        image = option.get('image') if isinstance(option.get('image'), dict) else {}
        option_payload = {
            'variation_option_id': int(option.get('variation_option_id') or 0),
            'variation_option_name': option.get('option') or option.get('variation_option_name') or '',
        }
        image_id = option.get('image_id') or image.get('image_id')
        if image_id:
            option_payload['image_id'] = image_id
        return option_payload

    def _clean_payload(self, payload):
        if isinstance(payload, dict):
            return {
                key: self._clean_payload(value)
                for key, value in payload.items()
                if value is not None
            }
        if isinstance(payload, list):
            return [self._clean_payload(value) for value in payload]
        return payload

    def _attach_product_images(self, payload):
        image_data = payload.pop('image_data', False)
        image_name = payload.pop('image_name', False)
        if not image_data:
            raise UserError(_('Product image is required before pushing to Shopee.'))
        response = self.client.upload_image(image_data=image_data, image_name=image_name)
        image_id = response.get('image_id') or response.get('image_info', {}).get('image_id')
        if not image_id:
            raise UserError(_('Shopee image upload response did not include image_id.'))
        payload['image'] = {
            'image_id_list': [image_id],
        }
        return payload

    def find_odoo_product(self, seller_sku=False, item_id=False, model_id=False, log_error=True):
        mapping = self._find_mapping(seller_sku=seller_sku, item_id=item_id, model_id=model_id)
        if mapping:
            return mapping.product_id

        product = self._find_product_by_seller_sku(seller_sku)
        if product:
            return product

        if log_error:
            self._log_product_not_found({
                'seller_sku': seller_sku,
                'item_id': item_id,
                'model_id': model_id,
            }, operation='resolve_order_product')
        return self.env['product.product']

    def find_odoo_product_for_order_line(self, order_line_data):
        return self.find_odoo_product(
            seller_sku=order_line_data.get('seller_sku'),
            item_id=order_line_data.get('item_id'),
            model_id=order_line_data.get('model_id'),
            log_error=True,
        )

    def _find_mapping(self, seller_sku=False, item_id=False, model_id=False):
        Mapping = self.env['shopee.product.mapping'].sudo()
        domain = [
            ('account_id', '=', self.account.id),
            ('active', '=', True),
        ]
        if item_id and model_id:
            mapping = Mapping.search(domain + [
                ('item_id', '=', str(item_id)),
                ('model_id', '=', str(model_id)),
            ], limit=1)
            if mapping:
                return mapping
        if item_id:
            mapping = Mapping.search(domain + [
                ('item_id', '=', str(item_id)),
                ('model_id', 'in', [False, '']),
            ], limit=1)
            if mapping:
                return mapping
        if seller_sku:
            return Mapping.search(domain + [('seller_sku', '=', seller_sku)], limit=1)
        return Mapping.browse()

    def _find_product_by_seller_sku(self, seller_sku):
        if not seller_sku:
            return self.env['product.product']
        return self.env['product.product'].sudo().search([
            ('default_code', '=', seller_sku),
        ], limit=1)

    def _prepare_mapping_vals(self, product, product_data):
        return {
            'account_id': self.account.id,
            'product_id': product.id,
            'shop_id': str(product_data.get('shop_id') or self.account.shop_id or ''),
            'item_id': str(product_data.get('item_id') or ''),
            'model_id': str(product_data.get('model_id') or ''),
            'seller_sku': product_data.get('seller_sku'),
            'active': True,
        }

    def _validate_push_payload(self, product_template, payload):
        if not product_template:
            raise UserError(_('Odoo product is required.'))
        required_fields = ('item_name', 'category_id', 'model_list', 'weight')
        missing = [field_name for field_name in required_fields if payload.get(field_name) in (None, '')]
        if missing:
            raise UserError(_('Missing Shopee product fields: %s') % ', '.join(missing))
        if float(payload.get('weight') or 0.0) <= 0:
            raise UserError(_('Shopee weight must be greater than 0.'))
        self._validate_category_contract(payload)
        for model_payload in payload.get('model_list') or []:
            if float(model_payload.get('original_price') or 0.0) <= 0:
                raise UserError(_('Shopee model price must be greater than 0.'))
            if int(model_payload.get('stock') or 0) < 0:
                raise UserError(_('Shopee model stock cannot be negative.'))
            if not model_payload.get('seller_sku'):
                raise UserError(_('Every Shopee model requires seller_sku.'))

    def _validate_category_contract(self, payload):
        category = self.env['shopee.category'].sudo().search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', str(payload.get('category_id') or '')),
            ('active', '=', True),
        ], limit=1)
        if not category or not category.metadata_synced_at:
            raise UserError(_('Sync Shopee requirements for the selected category before pushing.'))

        submitted_attributes = {
            str(item.get('attribute_id')): item.get('attribute_value_list') or []
            for item in payload.get('attribute_list') or []
            if isinstance(item, dict)
        }
        selected_value_ids = {
            str(value.get('value_id'))
            for values in submitted_attributes.values()
            for value in values
            if isinstance(value, dict)
        }
        for attribute in category.attribute_ids:
            dependency_active = (
                not attribute.parent_value_id
                or attribute.parent_value_id.shopee_value_id in selected_value_ids
            )
            values = submitted_attributes.get(attribute.shopee_attribute_id, [])
            if attribute.mandatory and dependency_active and not values:
                raise UserError(_('Mandatory Shopee attribute is missing: %s') % attribute.name)
            if len(values) > max(1, attribute.max_value_count):
                raise UserError(_('Too many values submitted for Shopee attribute: %s') % attribute.name)
            allowed_value_ids = set(attribute.value_ids.mapped('shopee_value_id'))
            allowed_units = set(attribute.available_units())
            for value in values:
                value_id = str(value.get('value_id') if value.get('value_id') is not None else '')
                if value_id == '0' and not value.get('original_value_name'):
                    raise UserError(_('Custom value name is required for attribute: %s') % attribute.name)
                if value_id == '0' and attribute.input_type in (1, 4):
                    raise UserError(_('Custom values are not allowed for Shopee attribute: %s') % attribute.name)
                if value_id == '0' and attribute.validation_type == 1:
                    try:
                        int(value.get('original_value_name'))
                    except (TypeError, ValueError) as error:
                        raise UserError(_('Shopee attribute %s requires an integer value.') % attribute.name) from error
                if value_id == '0' and attribute.validation_type == 3:
                    try:
                        float(value.get('original_value_name'))
                    except (TypeError, ValueError) as error:
                        raise UserError(_('Shopee attribute %s requires a numeric value.') % attribute.name) from error
                if allowed_value_ids and value_id != '0' and value_id not in allowed_value_ids:
                    raise UserError(_('Invalid value for Shopee attribute: %s') % attribute.name)
                if allowed_units and value.get('value_unit') and value['value_unit'] not in allowed_units:
                    raise UserError(_('Invalid unit for Shopee attribute: %s') % attribute.name)
                if attribute.format_type == 2 and allowed_units and not value.get('value_unit'):
                    raise UserError(_('A unit is required for Shopee attribute: %s') % attribute.name)

        if category.brand_mandatory and not payload.get('brand'):
            raise UserError(_('Brand is mandatory for this Shopee category.'))
        if payload.get('brand'):
            brand_id = str(payload['brand'].get('brand_id'))
            if not category.brand_ids.filtered(lambda brand: brand.shopee_brand_id == brand_id):
                raise UserError(_('The selected brand is not valid for this Shopee category.'))
        size_chart = payload.get('size_chart_info') or {}
        if category.size_chart_mandatory and not size_chart.get('size_chart') and not size_chart.get('size_chart_id'):
            raise UserError(_('A size chart is mandatory for this Shopee category.'))
        if size_chart.get('size_chart') and not category.support_image_size_chart:
            raise UserError(_('This Shopee category does not support image size charts.'))
        if size_chart.get('size_chart_id') and not category.support_template_size_chart:
            raise UserError(_('This Shopee category does not support template size charts.'))

        pre_order = payload.get('pre_order') or {}
        if pre_order.get('is_pre_order'):
            days_to_ship = int(pre_order.get('days_to_ship') or 0)
            if days_to_ship <= 0:
                raise UserError(_('days_to_ship is required for pre-order items.'))
            if category.pre_order_min_days and days_to_ship < category.pre_order_min_days:
                raise UserError(_('days_to_ship is below the Shopee category minimum.'))
            if category.pre_order_max_days and days_to_ship > category.pre_order_max_days:
                raise UserError(_('days_to_ship exceeds the Shopee category maximum.'))

        dimension = payload.get('dimension') or {}
        if category.dimension_mandatory and not dimension:
            raise UserError(_('Package dimensions are mandatory for this Shopee category.'))
        if dimension and any(int(dimension.get(name) or 0) <= 0 for name in (
            'package_height', 'package_length', 'package_width'
        )):
            raise UserError(_('Package dimensions must be positive integers.'))

        gtin = str(payload.get('gtin_code') or '')
        has_variations = bool(payload.get('tier_variation'))
        if not has_variations:
            if category.gtin_validation_rule == 'MANDATORY' and (not gtin or gtin == '00'):
                raise UserError(_('A valid GTIN is mandatory for this Shopee category.'))
            if category.gtin_validation_rule == 'FLEXIBLE' and not gtin:
                raise UserError(_('Enter a GTIN or 00 for this Shopee category.'))

        logistic_info = payload.get('logistic_info') or []
        enabled_ids = {
            str(item.get('logistic_id')) for item in logistic_info
            if isinstance(item, dict) and item.get('enabled') is True
        }
        if not enabled_ids:
            raise UserError(_('Enable at least one Shopee logistics channel.'))
        channels = self.account.logistics_channel_ids.filtered(lambda channel: channel.active and channel.shop_enabled)
        valid_ids = set(channels.mapped('shopee_logistic_id'))
        if enabled_ids - valid_ids:
            raise UserError(_('The payload contains an unavailable Shopee logistics channel.'))
        compulsory = channels.filtered('compulsory_channel')
        if compulsory and not (enabled_ids & set(compulsory.mapped('shopee_logistic_id'))):
            raise UserError(_('At least one compulsory Shopee logistics channel must be enabled.'))
        force_enabled = channels.filtered('force_enable')
        missing_force_enabled = set(force_enabled.mapped('shopee_logistic_id')) - enabled_ids
        if missing_force_enabled:
            raise UserError(_('Force-enabled Shopee logistics channels cannot be disabled: %s') % ', '.join(sorted(missing_force_enabled)))
        by_id = {str(item.get('logistic_id')): item for item in logistic_info if isinstance(item, dict)}
        for channel in channels.filtered(lambda value: value.shopee_logistic_id in enabled_ids):
            item = by_id[channel.shopee_logistic_id]
            if channel.fee_type == 'SIZE_SELECTION':
                size_id = str(item.get('size_id') if item.get('size_id') is not None else '')
                if not channel.size_ids.filtered(lambda size: size.shopee_size_id == size_id):
                    raise UserError(_('A valid logistics size is required for %s.') % channel.name)
            if channel.fee_type == 'CUSTOM_PRICE':
                if 'shipping_fee' not in item:
                    raise UserError(_('Shipping fee is required for %s.') % channel.name)
                if float(item.get('shipping_fee') or 0.0) < 0:
                    raise UserError(_('Shipping fee cannot be negative for %s.') % channel.name)
            try:
                relation_rules = json.loads(channel.relation_rules_json or '[]')
            except (TypeError, ValueError):
                relation_rules = []
            for relation_rule in relation_rules:
                related_ids = {str(value) for value in relation_rule.get('related_enabled_channels') or []}
                missing_related = related_ids - enabled_ids
                if missing_related:
                    raise UserError(_('Enable related logistics channels %(channels)s required by %(channel)s.') % {
                        'channels': ', '.join(sorted(missing_related)),
                        'channel': channel.name,
                    })
            weight = float(payload.get('weight') or 0.0)
            if channel.item_min_weight and weight < channel.item_min_weight:
                raise UserError(_('Weight is below the minimum for %s.') % channel.name)
            if channel.item_max_weight and weight > channel.item_max_weight:
                raise UserError(_('Weight exceeds the maximum for %s.') % channel.name)
            if dimension:
                dimension_limits = (
                    ('package_height', channel.max_height),
                    ('package_width', channel.max_width),
                    ('package_length', channel.max_length),
                )
                if any(maximum and dimension[field_name] > maximum for field_name, maximum in dimension_limits):
                    raise UserError(_('Package dimensions exceed the limit for %s.') % channel.name)
                if channel.max_dimension_sum and sum(dimension.values()) > channel.max_dimension_sum:
                    raise UserError(_('Package dimension sum exceeds the limit for %s.') % channel.name)
                volume = dimension['package_height'] * dimension['package_width'] * dimension['package_length']
                if channel.max_volume and volume > channel.max_volume:
                    raise UserError(_('Package volume exceeds the limit for %s.') % channel.name)

    def _log_product_not_found(self, product_data, operation):
        self.account._log_sync(
            operation=operation,
            endpoint='product_mapping',
            method='MOCK' if self.account.environment == 'mock' else 'GET',
            request_payload=product_data,
            response_payload={},
            status='failed',
            error_message=_(
                'Cannot find Odoo product for Shopee product. seller_sku=%(seller_sku)s, item_id=%(item_id)s, model_id=%(model_id)s'
            ) % {
                'seller_sku': product_data.get('seller_sku') or '',
                'item_id': product_data.get('item_id') or '',
                'model_id': product_data.get('model_id') or '',
            },
        )
