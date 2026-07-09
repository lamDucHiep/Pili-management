# -*- coding: utf-8 -*-
import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, new_test_user, tagged

from odoo.addons.fsd_shopee_connector.services.shopee_client_base import ShopeeClientError
from odoo.addons.fsd_shopee_connector.services.shopee_mock_client import ShopeeMockClient
from odoo.addons.fsd_shopee_connector.services.product_service import ShopeeProductService
from odoo.addons.fsd_shopee_connector.services.shopee_real_client import ShopeeRealClient
from odoo.addons.fsd_shopee_connector.controllers.main import ShopeeController


@tagged('post_install', '-at_install')
class TestShopeeMockFlows(TransactionCase):
    SAMPLE_IMAGE = (
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII='
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Product = cls.env['product.product'].sudo()
        cls.ProductTemplate = cls.env['product.template'].sudo()
        cls.ProductAttribute = cls.env['product.attribute'].sudo()
        cls.ProductAttributeValue = cls.env['product.attribute.value'].sudo()
        cls.Account = cls.env['shopee.account'].sudo()
        cls.Category = cls.env['shopee.category'].sudo()
        cls.Mapping = cls.env['shopee.product.mapping'].sudo()
        cls.ShopeeOrder = cls.env['shopee.order'].sudo()
        cls.SyncLog = cls.env['shopee.sync.log'].sudo()
        cls.PushProductWizard = cls.env['shopee.push.product.wizard'].sudo()
        cls.ShipOrderWizard = cls.env['shopee.ship.order.wizard'].sudo()

    def setUp(self):
        super().setUp()
        self.account = self.Account.create({
            'name': 'Mock Shopee Test Shop',
            'environment': 'mock',
            'partner_id': '1000',
            'partner_key': 'mock_partner_key',
            'shop_id': '100000',
            'callback_base_url': 'https://odoo.example.test',
        })

    def _create_product(self, default_code='MOCK-SKU-001'):
        vals = {
            'name': default_code,
            'default_code': default_code,
            'list_price': 100000.0,
            'image_1920': self.SAMPLE_IMAGE,
        }
        if 'is_storable' in self.Product._fields:
            vals['is_storable'] = True
        elif 'detailed_type' in self.Product._fields:
            vals['detailed_type'] = 'product'
        elif 'type' in self.Product._fields:
            vals['type'] = 'product'
        return self.Product.create(vals)

    def _create_variant_template(self):
        color = self.ProductAttribute.create({'name': 'Color'})
        red = self.ProductAttributeValue.create({'name': 'Red', 'attribute_id': color.id})
        blue = self.ProductAttributeValue.create({'name': 'Blue', 'attribute_id': color.id})
        template = self.ProductTemplate.create({
            'name': 'PUSH-TEMPLATE-VARIANTS',
            'list_price': 100000.0,
            'image_1920': self.SAMPLE_IMAGE,
            'attribute_line_ids': [
                (0, 0, {
                    'attribute_id': color.id,
                    'value_ids': [(6, 0, [red.id, blue.id])],
                }),
            ],
        })
        for variant in template.product_variant_ids:
            value_name = variant.product_template_attribute_value_ids.product_attribute_value_id.name
            variant.default_code = 'PUSH-%s' % value_name.upper()
        return template

    def _add_stock(self, product, quantity=10.0):
        if 'stock.quant' not in self.env:
            return
        location = self.env.ref('stock.stock_location_stock', raise_if_not_found=False)
        if location:
            self.env['stock.quant'].sudo()._update_available_quantity(product, location, quantity)

    def _load_push_requirements(self, wizard):
        wizard.action_load_requirements()
        attribute_line = wizard.attribute_line_ids.filtered(lambda line: line.attribute_id.mandatory)[:1]
        if attribute_line:
            attribute_line.value_ids = [(6, 0, attribute_line.attribute_id.value_ids[:1].ids)]
        if wizard.category_id.brand_mandatory:
            wizard.brand_id = wizard.category_id.brand_ids.filtered(
                lambda brand: brand.shopee_brand_id != '0'
            )[:1]
        wizard.write({
            'package_height': 10,
            'package_length': 20,
            'package_width': 15,
            'gtin_code': '00',
        })
        return wizard

    def _create_mapping(self, product=None, item_id='900000001', model_id=''):
        product = product or self._create_product()
        return self.Mapping.create({
            'account_id': self.account.id,
            'product_id': product.id,
            'shop_id': self.account.shop_id,
            'item_id': item_id,
            'model_id': model_id,
            'seller_sku': product.default_code,
        })

    def _authorize(self):
        self.account.action_authorize()
        self.assertTrue(self.account.access_token)
        self.assertTrue(self.account.refresh_token)

    def test_authorize_and_token_mock_data(self):
        authorize_url = self.account.build_authorize_url()
        self.assertIn('code=MOCK_CODE', authorize_url)
        self.assertIn('shop_id=100000', authorize_url)
        state = parse_qs(urlsplit(authorize_url).query).get('state', [''])[0]
        self.assertTrue(state)
        self.assertNotEqual(state, str(self.account.id))
        self.assertEqual(self.account.auth_state, state)
        self.assertGreater(self.account.auth_state_expire_at, fields.Datetime.now())

        self._authorize()
        self.assertEqual(self.account.shop_id, '100000')
        self.assertGreater(self.account.token_expire_at, fields.Datetime.now())

    def test_authorization_state_can_be_cleared(self):
        self.account.build_authorize_url()
        self.assertTrue(self.account.auth_state)

        self.account.clear_authorization_state()

        self.assertFalse(self.account.auth_state)
        self.assertFalse(self.account.auth_state_expire_at)

    def test_callback_account_lookup_requires_valid_state(self):
        state = self.account.prepare_authorization_state()
        controller = ShopeeController()

        account = controller._get_account({'state': state}, env=self.env)
        invalid = controller._get_account({'state': 'invalid-state'}, env=self.env)

        self.assertEqual(account, self.account)
        self.assertFalse(invalid)

    def test_callback_account_lookup_rejects_expired_state(self):
        state = self.account.prepare_authorization_state()
        self.account.auth_state_expire_at = fields.Datetime.now() - timedelta(minutes=1)
        controller = ShopeeController()

        account = controller._get_account({'state': state}, env=self.env)

        self.assertFalse(account)
        self.assertFalse(self.account.auth_state)

    def test_mock_product_list_creates_available_mappings(self):
        product_a = self._create_product('PHASE8-REAL-SKU-001')
        product_b = self._create_product('PHASE8-REAL-SKU-002')

        result = self.account._get_product_service().import_mock_products()

        self.assertGreaterEqual(result['received'], 2)
        self.assertEqual(result['skipped'], 0)
        self.assertTrue(self.Mapping.search([
            ('account_id', '=', self.account.id),
            ('product_id', '=', product_a.id),
            ('seller_sku', '=', product_a.default_code),
        ], limit=1))
        self.assertTrue(self.Mapping.search([
            ('account_id', '=', self.account.id),
            ('product_id', '=', product_b.id),
            ('seller_sku', '=', product_b.default_code),
        ], limit=1))

    def test_sync_categories_mock_creates_leaf_categories(self):
        result = self.account._get_product_service().sync_categories()

        self.assertEqual(result['received'], 4)
        leaf = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
            ('is_leaf', '=', True),
            ('active', '=', True),
        ], limit=1)
        self.assertTrue(leaf)
        self.assertEqual(leaf.complete_name, 'Mock Fashion / Mock Shirts')
        self.assertTrue(leaf.size_chart_template_ids)

    def test_sync_category_metadata_caches_production_requirements(self):
        self.account._get_product_service().sync_categories()
        category = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
        ], limit=1)

        result = self.account._get_product_service().sync_category_metadata(category)

        self.assertTrue(category.metadata_synced_at)
        self.assertTrue(category.dimension_mandatory)
        self.assertTrue(category.brand_mandatory)
        self.assertEqual(category.gtin_validation_rule, 'FLEXIBLE')
        mandatory_attribute = category.attribute_ids.filtered('mandatory')[:1]
        self.assertTrue(mandatory_attribute)
        self.assertTrue(mandatory_attribute.value_ids)
        self.assertIn('Cotton', mandatory_attribute.value_ids.mapped('name'))
        self.assertTrue(category.brand_ids)
        self.assertTrue(category.size_chart_template_ids)
        self.assertTrue(any(
            name.startswith('Size Chart')
            for name in category.size_chart_template_ids.mapped('name')
        ))
        brand_results = self.env['shopee.category.brand'].name_search(
            'Mock',
            domain=[('category_id', '=', category.id)],
        )
        self.assertTrue(brand_results)
        self.assertTrue(self.account.logistics_channel_ids.filtered('compulsory_channel'))
        self.assertGreaterEqual(result['attribute_count'], 1)

    def test_category_form_sync_requirements_action_loads_attribute_values(self):
        self.account._get_product_service().sync_categories()
        category = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
        ], limit=1)
        user = new_test_user(
            self.env,
            login='shopee_category_sync_user',
            groups='base.group_user',
            name='Shopee Category Sync User',
            email='shopee_category_sync_user@example.com',
        )

        action = category.with_user(user).action_sync_requirements()

        self.assertEqual(action['res_model'], 'shopee.category')
        self.assertEqual(action['res_id'], category.id)
        material = category.sudo().attribute_ids.filtered(lambda attr: attr.shopee_attribute_id == '4990')[:1]
        self.assertTrue(material)
        self.assertTrue(material.value_ids)
        self.assertIn('Cotton', material.value_ids.mapped('name'))

    def test_category_sync_populates_size_chart_templates_for_dropdown(self):
        self.account._get_product_service().sync_categories()
        category = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
        ], limit=1)

        self.account._get_product_service().sync_category_metadata(category)

        templates = category.size_chart_template_ids
        self.assertTrue(templates)
        self.assertEqual(templates[0].shopee_size_chart_id, '700024641')
        self.assertTrue(templates[0].name)

    def test_sync_category_metadata_uses_service_rights_for_readonly_cache(self):
        self.account._get_product_service().sync_categories()
        category = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
        ], limit=1)
        user = new_test_user(
            self.env,
            login='shopee_requirement_user',
            groups='base.group_user',
            name='Shopee Requirement User',
            email='shopee_requirement_user@example.com',
        )

        result = self.account.with_user(user)._get_product_service().sync_category_metadata(
            category.with_user(user)
        )

        synced_category = category.sudo()
        self.assertTrue(synced_category.metadata_synced_at)
        self.assertTrue(synced_category.attribute_ids)
        self.assertTrue(result['channel_count'])

    def test_push_wizard_rejects_missing_mandatory_category_attribute(self):
        product = self._create_product('PUSH-MISSING-ATTRIBUTE')
        self.account._get_product_service().sync_categories()
        category = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
        ], limit=1)
        wizard = self.PushProductWizard.create({
            'account_id': self.account.id,
            'product_tmpl_id': product.product_tmpl_id.id,
            'item_name': product.name,
            'description': product.name,
            'category_id': category.id,
            'weight': 0.2,
            'condition': 'NEW',
        })
        wizard.action_load_requirements()
        wizard.write({
            'brand_id': category.brand_ids.filtered(lambda brand: brand.shopee_brand_id != '0')[:1].id,
            'package_height': 10,
            'package_length': 20,
            'package_width': 15,
            'gtin_code': '00',
        })

        with self.assertRaisesRegex(UserError, 'Mandatory Shopee attribute'):
            wizard.action_push_product()

    def test_product_push_button_opens_wizard(self):
        product = self._create_product('PUSH-SKU-OPEN-WIZARD')

        action = product.product_tmpl_id.action_push_to_shopee()

        self.assertEqual(action['res_model'], 'shopee.push.product.wizard')
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['context']['default_product_tmpl_id'], product.product_tmpl_id.id)
        self.assertTrue(action['context']['default_account_id'])

    def test_product_template_can_push_to_unmapped_accounts(self):
        product = self._create_product('PUSH-SKU-MAPPED')
        template = product.product_tmpl_id
        self._create_mapping(product=product)
        second_account = self.Account.create({
            'name': 'Second Mock Shopee Test Shop',
            'environment': 'mock',
            'partner_id': '1001',
            'partner_key': 'mock_partner_key_2',
            'shop_id': '200000',
            'callback_base_url': 'https://odoo.example.test',
        })

        template.invalidate_recordset(['shopee_mapping_count', 'has_shopee_mapping'])

        self.assertTrue(template.has_shopee_mapping)
        self.assertEqual(template.shopee_mapping_count, 1)
        self.assertTrue(template.can_push_to_shopee)

        action = template.action_push_to_shopee()

        self.assertEqual(action['res_model'], 'shopee.push.product.wizard')
        self.assertEqual(action['context']['default_account_id'], second_account.id)
        self.assertIn(second_account.id, action['context']['allowed_shopee_account_ids'])
        self.assertNotIn(self.account.id, action['context']['allowed_shopee_account_ids'])

    def test_push_product_wizard_rejects_account_already_mapped(self):
        product = self._create_product('PUSH-SKU-MAPPED-WIZARD')
        template = product.product_tmpl_id
        self._create_mapping(product=product)

        wizard = self.PushProductWizard.create({
            'account_id': self.account.id,
            'product_tmpl_id': template.id,
            'item_name': template.name,
            'description': template.name,
            'weight': 0.2,
            'condition': 'NEW',
        })

        with self.assertRaises(UserError):
            wizard.action_push_product()

    def test_product_mapping_delete_action_removes_shopee_item_and_local_mappings(self):
        product = self._create_product('PUSH-SKU-DELETE-MAPPING')
        template = product.product_tmpl_id
        mapping = self._create_mapping(product=product)

        action = mapping.action_delete_shopee_item_and_mapping()

        template.invalidate_recordset(['shopee_mapping_count', 'has_shopee_mapping'])
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(action['params']['type'], 'success')
        self.assertEqual(action['params']['next']['tag'], 'reload')
        delete_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'delete_item_mock'),
            ('status', '=', 'success'),
        ], order='id desc', limit=1)
        self.assertTrue(delete_log)
        delete_request = json.loads(delete_log.request_payload)
        self.assertEqual(delete_request['body']['item_id'], 900000001)
        self.assertFalse(template.has_shopee_mapping)
        self.assertFalse(self.Mapping.search([
            ('account_id', '=', self.account.id),
            ('product_id', '=', product.id),
            ('active', '=', True),
        ], limit=1))

    def test_product_mapping_delete_action_keeps_partial_success_when_later_item_fails(self):
        first_product = self._create_product('PUSH-SKU-DELETE-PARTIAL-1')
        second_product = self._create_product('PUSH-SKU-DELETE-PARTIAL-2')
        first_mapping = self._create_mapping(product=first_product, item_id='900000101')
        second_mapping = self._create_mapping(product=second_product, item_id='900000102')
        deleted_item_ids = []

        def delete_item_partial(client, item_id):
            deleted_item_ids.append(str(item_id))
            if str(item_id) == '900000102':
                raise ShopeeClientError(
                    'mock delete item failed',
                    request_payload={'body': {'item_id': int(item_id)}},
                    response_payload={'error': 'delete_failed'},
                )
            return {
                'item_id': int(item_id),
                'item_status': 'DELETED',
                'success': True,
            }

        with patch.object(ShopeeMockClient, 'delete_item', delete_item_partial):
            action = (first_mapping | second_mapping).action_delete_shopee_item_and_mapping()

        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(action['params']['type'], 'warning')
        self.assertEqual(deleted_item_ids, ['900000101', '900000102'])
        self.assertFalse(self.Mapping.search([
            ('account_id', '=', self.account.id),
            ('item_id', '=', '900000101'),
            ('active', '=', True),
        ], limit=1))
        self.assertTrue(self.Mapping.search([
            ('account_id', '=', self.account.id),
            ('item_id', '=', '900000102'),
            ('active', '=', True),
        ], limit=1))
        failed_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'delete_product_mapping'),
            ('status', '=', 'failed'),
        ], order='id desc', limit=1)
        self.assertTrue(failed_log)
        self.assertIn('mock delete item failed', failed_log.error_message)

    def test_push_product_mock_creates_mapping(self):
        product = self._create_product('PUSH-SKU-001')
        template = product.product_tmpl_id
        self.account._get_product_service().sync_categories()
        category = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
        ], limit=1)
        wizard = self.PushProductWizard.create({
            'account_id': self.account.id,
            'product_tmpl_id': template.id,
            'item_name': 'Mock pushed product',
            'description': 'Mock pushed product description',
            'category_id': category.id,
            'weight': 0.2,
            'condition': 'NEW',
            'size_chart_image_id': self.SAMPLE_IMAGE,
            'size_chart_image_name': 'size-chart.png',
        })

        self._load_push_requirements(wizard)

        action = wizard.action_push_product()

        self.assertEqual(action['tag'], 'display_notification')
        mapping = self.Mapping.search([
            ('account_id', '=', self.account.id),
            ('product_id', '=', product.id),
            ('seller_sku', '=', product.default_code),
            ('item_id', '=', str(900000000 + template.id)),
        ], limit=1)
        self.assertTrue(mapping)
        success_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'add_item_mock'),
            ('status', '=', 'success'),
        ], order='id desc', limit=1)
        self.assertTrue(success_log)
        self.assertIn('/api/v2/product/add_item', success_log.endpoint)
        add_item_request = json.loads(success_log.request_payload)
        self.assertEqual(
            add_item_request['body']['image']['image_id_list'],
            ['mock-image-%s' % sum(ord(char) for char in template.name)],
        )
        self.assertEqual(
            add_item_request['body']['size_chart_info']['size_chart'],
            'mock-image-%s' % sum(ord(char) for char in 'size-chart.png'),
        )
        self.assertTrue(add_item_request['body']['attribute_list'])
        self.assertTrue(add_item_request['body']['logistic_info'])
        self.assertEqual(add_item_request['body']['dimension']['package_height'], 10)
        self.assertIn('brand', add_item_request['body'])
        self.assertIn('seller_stock', add_item_request['body'])
        upload_logs = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'upload_image_mock'),
            ('status', '=', 'success'),
        ], order='id desc')
        size_chart_log = upload_logs.filtered(lambda log: 'size-chart.png' in (log.request_payload or ''))[:1]
        self.assertTrue(size_chart_log)

    def test_push_template_variants_mock_creates_model_mappings(self):
        template = self._create_variant_template()
        self.account._get_product_service().sync_categories()
        category = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
        ], limit=1)
        wizard = self.PushProductWizard.create({
            'account_id': self.account.id,
            'product_tmpl_id': template.id,
            'item_name': template.name,
            'description': template.name,
            'category_id': category.id,
            'weight': 0.2,
            'condition': 'NEW',
        })

        self._load_push_requirements(wizard)

        wizard.action_push_product()

        mappings = self.Mapping.search([
            ('account_id', '=', self.account.id),
            ('product_id', 'in', template.product_variant_ids.ids),
            ('item_id', '=', str(900000000 + template.id)),
        ])
        self.assertEqual(len(mappings), len(template.product_variant_ids))
        self.assertTrue(all(mapping.model_id for mapping in mappings))
        add_item_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'add_item_mock'),
            ('status', '=', 'success'),
        ], order='id desc', limit=1)
        init_variation_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'init_tier_variation_mock'),
            ('status', '=', 'success'),
        ], order='id desc', limit=1)
        self.assertTrue(add_item_log)
        self.assertTrue(init_variation_log)
        add_item_request = json.loads(add_item_log.request_payload)
        init_variation_request = json.loads(init_variation_log.request_payload)
        self.assertNotIn('model_list', add_item_request['body'])
        self.assertNotIn('odoo_product_id', json.dumps(add_item_request['body']))
        self.assertEqual(init_variation_request['body']['item_id'], 900000000 + template.id)
        self.assertNotIn('tier_variation', init_variation_request['body'])
        self.assertIn('standardise_tier_variation', init_variation_request['body'])
        standardise_tier = init_variation_request['body']['standardise_tier_variation'][0]
        self.assertEqual(standardise_tier['variation_name'], 'Color')
        self.assertEqual(
            standardise_tier['variation_option_list'][0]['variation_option_name'],
            'Red',
        )
        self.assertEqual(len(init_variation_request['body']['model']), len(template.product_variant_ids))
        self.assertNotIn('odoo_product_id', json.dumps(init_variation_request['body']))

    def test_push_template_variants_cleanup_item_when_variation_fails(self):
        template = self._create_variant_template()
        self.account._get_product_service().sync_categories()
        category = self.Category.search([
            ('account_id', '=', self.account.id),
            ('shopee_category_id', '=', '100001'),
        ], limit=1)
        self.account._get_product_service().sync_category_metadata(category)
        attribute = category.attribute_ids.filtered('mandatory')[:1]
        attribute_value = attribute.value_ids[:1]
        brand = category.brand_ids.filtered(lambda value: value.shopee_brand_id != '0')[:1]
        channel = self.account.logistics_channel_ids.filtered(
            lambda value: value.active and value.shop_enabled and value.compulsory_channel
        )[:1]
        payload = {
            'item_name': template.name,
            'description': template.name,
            'category_id': 100001,
            'image_data': self.SAMPLE_IMAGE,
            'image_name': template.name,
            'weight': 0.2,
            'condition': 'NEW',
            'item_status': 'UNLIST',
            'dimension': {'package_height': 10, 'package_length': 20, 'package_width': 15},
            'logistic_info': [{'logistic_id': int(channel.shopee_logistic_id), 'enabled': True}],
            'attribute_list': [{
                'attribute_id': int(attribute.shopee_attribute_id),
                'attribute_value_list': [{
                    'value_id': int(attribute_value.shopee_value_id),
                    'original_value_name': attribute_value.name,
                }],
            }],
            'brand': {'brand_id': int(brand.shopee_brand_id), 'original_brand_name': brand.original_name},
            'tier_variation': [
                {
                    'name': 'Color',
                    'option_list': [
                        {'option': 'Red'},
                        {'option': 'Blue'},
                    ],
                },
            ],
            'model_list': [
                {
                    'seller_sku': variant.default_code,
                    'original_price': 100000.0,
                    'stock': 0,
                    'odoo_product_id': variant.id,
                    'tier_index': [index],
                }
                for index, variant in enumerate(template.product_variant_ids)
            ],
        }

        def init_tier_variation_fail(client, variation_payload):
            raise ShopeeClientError(
                'mock init tier variation failed',
                request_payload={'body': variation_payload},
                response_payload={'error': 'variation_failed'},
            )

        deleted_item_ids = []

        def delete_item_spy(client, item_id):
            deleted_item_ids.append(str(item_id))
            return {
                'item_id': int(item_id),
                'item_status': 'DELETED',
                'success': True,
            }

        with patch.object(ShopeeMockClient, 'init_tier_variation', init_tier_variation_fail), \
                patch.object(ShopeeMockClient, 'delete_item', delete_item_spy), \
                patch.object(ShopeeProductService, '_log_push_cleanup') as cleanup_log_spy:
            with self.assertRaises(UserError):
                self.account._get_product_service().push_product(template, payload)

        item_id = str(900000000 + template.id)
        self.assertFalse(self.Mapping.search([
            ('account_id', '=', self.account.id),
            ('product_id', 'in', template.product_variant_ids.ids),
            ('item_id', '=', item_id),
        ], limit=1))
        self.assertEqual(deleted_item_ids, [item_id])
        cleanup_log_spy.assert_called_once()
        cleanup_call = cleanup_log_spy.call_args.kwargs
        self.assertEqual(cleanup_call['item_id'], item_id)
        self.assertEqual(cleanup_call['status'], 'success')
        self.assertIn('mock init tier variation failed', str(cleanup_call['original_error']))

    def test_push_product_wizard_syncs_categories_without_selected_category(self):
        product = self._create_product('PUSH-SKU-SYNC-CATEGORY')
        wizard = self.PushProductWizard.create({
            'account_id': self.account.id,
            'product_tmpl_id': product.product_tmpl_id.id,
            'item_name': 'Mock pushed product',
            'weight': 0.2,
            'condition': 'NEW',
        })

        action = wizard.action_sync_categories()

        self.assertEqual(action['res_model'], 'shopee.push.product.wizard')
        self.assertTrue(self.Category.search([
            ('account_id', '=', self.account.id),
            ('is_leaf', '=', True),
        ], limit=1))

    def test_real_product_import_normalizes_item_and_model_payloads(self):
        product = self._create_product('REAL-SKU-001')
        account = self.Account.create({
            'name': 'Real Shopee Test Shop',
            'environment': 'sandbox',
            'partner_id': '1000',
            'partner_key': 'real_partner_key',
            'shop_id': '100000',
            'access_token': 'real_access_token',
            'callback_base_url': 'https://odoo.example.test',
        })

        with patch.object(ShopeeRealClient, 'list_products', return_value={'item': [{'item_id': 900001111}]}), \
                patch.object(ShopeeRealClient, 'get_item_base_info', return_value={
                    'item_list': [
                        {
                            'item_id': 900001111,
                            'item_name': 'Real Shopee Product',
                            'item_sku': 'REAL-SKU-001',
                        },
                    ],
                }), \
                patch.object(ShopeeRealClient, 'get_model_list', return_value={
                    'model': [
                        {
                            'model_id': 910001111,
                            'model_sku': 'REAL-SKU-001',
                        },
                    ],
                }):
            result = account._get_product_service().import_products()

        self.assertEqual(result['created'], 1)
        self.assertEqual(result['skipped'], 0)
        mapping = self.Mapping.search([
            ('account_id', '=', account.id),
            ('product_id', '=', product.id),
            ('item_id', '=', '900001111'),
            ('model_id', '=', '910001111'),
            ('seller_sku', '=', 'REAL-SKU-001'),
        ], limit=1)
        self.assertTrue(mapping)

    def test_import_order_mock_success(self):
        self._authorize()
        self._create_mapping()

        summary = self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))

        self.assertEqual(summary['fetched'], 1)
        self.assertEqual(summary['created'], 1)
        order = self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ])
        self.assertEqual(len(order), 1)
        self.assertTrue(order.sale_order_id)
        self.assertEqual(order.sale_order_id.state, 'sale')
        self.assertEqual(order.tracking_number, 'SPXVNREADY001')

    def test_import_order_mock_does_not_duplicate_order(self):
        self._authorize()
        self._create_mapping()
        service = self.account._get_order_service()

        first = service.import_orders(statuses=('READY_TO_SHIP',))
        second = service.import_orders(statuses=('READY_TO_SHIP',))

        self.assertEqual(first['created'], 1)
        self.assertEqual(second['updated'], 1)
        self.assertEqual(self.ShopeeOrder.search_count([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ]), 1)

    def test_import_unpaid_order_mock_skips_sale_order_creation(self):
        self._authorize()
        self._create_mapping()

        summary = self.account._get_order_service().import_orders(statuses=('UNPAID',))

        self.assertEqual(summary['fetched'], 1)
        self.assertEqual(summary['skipped'], 1)
        self.assertFalse(self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-UNPAID-001'),
        ]))
        failed_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'import_order_detail'),
            ('status', '=', 'failed'),
        ], order='id desc', limit=1)
        self.assertIn('unpaid', failed_log.error_message.lower())

    def test_import_return_order_mock_skips_new_sale_order_creation(self):
        self._authorize()
        self._create_mapping()

        summary = self.account._get_order_service().import_orders(statuses=('TO_RETURN',))

        self.assertEqual(summary['fetched'], 1)
        self.assertEqual(summary['skipped'], 1)
        self.assertFalse(self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-TO-RETURN-001'),
        ]))
        failed_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'import_order_detail'),
            ('status', '=', 'failed'),
        ], order='id desc', limit=1)
        self.assertIn('return', failed_log.error_message.lower())

    def test_existing_draft_sale_order_is_confirmed_on_paid_status_update(self):
        self._authorize()
        product = self._create_product()
        self._create_mapping(product=product)
        partner = self.env['res.partner'].sudo().create({'name': 'Existing Shopee Buyer'})
        line_vals = {
            'product_id': product.id,
            'name': product.display_name,
            'product_uom_qty': 1.0,
            'price_unit': 100000.0,
        }
        if 'product_uom_id' in self.env['sale.order.line']._fields:
            line_vals['product_uom_id'] = product.uom_id.id
        elif 'product_uom' in self.env['sale.order.line']._fields:
            line_vals['product_uom'] = product.uom_id.id
        sale_order = self.env['sale.order'].sudo().create({
            'partner_id': partner.id,
            'client_order_ref': 'MOCK-READY-001',
            'order_line': [
                (0, 0, line_vals),
            ],
        })
        self.ShopeeOrder.create({
            'account_id': self.account.id,
            'order_sn': 'MOCK-READY-001',
            'order_status': 'UNPAID',
            'sale_order_id': sale_order.id,
        })

        summary = self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))

        self.assertEqual(summary['updated'], 1)
        self.assertEqual(sale_order.state, 'sale')

    def test_import_order_mock_missing_product_mapping(self):
        self._authorize()

        def missing_product_detail(client, order_sn_list, response_optional_fields=None):
            return {
                'order_list': [
                    {
                        'order_sn': 'MOCK-READY-001',
                        'order_status': 'READY_TO_SHIP',
                        'create_time': 1717200000,
                        'buyer_username': 'missing_mapping_buyer',
                        'recipient_address': {'name': 'Missing Mapping Buyer'},
                        'item_list': [
                            {
                                'item_id': 988888001,
                                'model_id': 0,
                                'item_name': 'Missing Mapping Product',
                                'model_sku': 'MOCK-SKU-NOT-MAPPED-PHASE8',
                                'model_quantity_purchased': 1,
                                'model_discounted_price': 100000,
                            },
                        ],
                    },
                ],
            }

        with patch.object(ShopeeMockClient, 'get_order_detail', missing_product_detail):
            summary = self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))

        self.assertEqual(summary['skipped'], 1)
        self.assertFalse(self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ]))
        failed_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'resolve_order_product'),
            ('status', '=', 'failed'),
        ], limit=1)
        self.assertIn('Cannot find Odoo product', failed_log.error_message)

    def test_token_expired_can_be_refreshed_with_mock_token(self):
        self._authorize()
        self.account.write({
            'token_expire_at': fields.Datetime.now() - timedelta(minutes=5),
        })
        self.assertTrue(self.account.is_token_expired)

        self.account.refresh_access_token()

        self.assertFalse(self.account.is_token_expired)
        self.assertIn('mock_refreshed_access_token', self.account.access_token)

    def test_refresh_token_fail_is_logged(self):
        self._authorize()

        def refresh_fail(client):
            raise ShopeeClientError(
                'mock refresh token failed',
                request_payload={'shop_id': client.account.shop_id},
                response_payload={'error': 'invalid_refresh_token'},
            )

        with patch.object(ShopeeMockClient, 'refresh_access_token', refresh_fail):
            self.account.refresh_access_token()

        failed_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'refresh_access_token'),
            ('status', '=', 'failed'),
        ], order='id desc', limit=1)
        self.assertEqual(failed_log.error_message, 'mock refresh token failed')

    def test_api_error_on_order_list_raises_user_error_and_logs(self):
        self._authorize()

        def send_request_fail(client, method, path, url, params, body, timeout):
            return {
                'error': 'mock_api_error',
                'message': 'forced order list failure',
                'request_id': 'mock-forced-error',
            }

        with patch.object(ShopeeMockClient, '_send_request', send_request_fail):
            with self.assertRaises(UserError):
                self.account.action_import_orders()

        self.assertFalse(self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
        ]))

    def test_logistics_mock_updates_tracking(self):
        self._authorize()
        self._create_mapping()
        self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))
        order = self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ], limit=1)

        result = order._get_logistics_service().update_logistics()

        self.assertEqual(result['shipping_carrier'], 'Shopee Xpress')
        self.assertEqual(order.tracking_number, 'SPXVNREADY001')

    def test_ship_order_mock_submits_and_refreshes_tracking(self):
        self._authorize()
        self._create_mapping()
        self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))
        order = self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ], limit=1)

        result = order._get_logistics_service().ship_order()

        self.assertEqual(result['status'], 'submitted')
        self.assertEqual(order.tracking_number, 'SPXVNREADY001')
        success_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'ship_order'),
            ('status', '=', 'success'),
        ], order='id desc', limit=1)
        self.assertTrue(success_log)

    def test_ship_order_button_opens_wizard(self):
        self._authorize()
        self._create_mapping()
        self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))
        order = self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ], limit=1)

        action = order.action_ship_order()

        self.assertEqual(action['res_model'], 'shopee.ship.order.wizard')
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['context']['default_order_id'], order.id)

    def test_ship_order_wizard_auto_submits_order(self):
        self._authorize()
        self._create_mapping()
        self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))
        order = self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ], limit=1)
        wizard = self.ShipOrderWizard.create({
            'order_id': order.id,
            'package_number': order.package_number,
            'shipping_method': 'auto',
        })

        action = wizard.action_confirm_ship_order()

        self.assertEqual(action['tag'], 'display_notification')
        self.assertIn('submitted', action['params']['message'])

    def test_ship_order_wizard_pickup_uses_parameter_options(self):
        self._authorize()
        self._create_mapping()
        self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))
        order = self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ], limit=1)
        wizard = self.ShipOrderWizard.create({
            'order_id': order.id,
            'package_number': order.package_number,
            'shipping_method': 'pickup',
        })
        wizard.action_get_shipping_parameters()
        pickup_address = wizard.option_ids.filtered(lambda option: option.option_type == 'pickup_address')[:1]
        pickup_time = wizard.option_ids.filtered(lambda option: option.option_type == 'pickup_time')[:1]
        self.assertIn('Pickup addresses: 1', wizard.parameter_summary)
        wizard.write({
            'pickup_address_option_id': pickup_address.id,
            'pickup_time_option_id': pickup_time.id,
        })

        def ship_order_check(client, order_sn, package_number=None, pickup=None, dropoff=None, non_integrated=None):
            self.assertEqual(order_sn, order.order_sn)
            self.assertEqual(pickup, {
                'address_id': 100001,
                'pickup_time_id': 'MOCK-PICKUP-TIME-1',
            })
            self.assertFalse(dropoff)
            self.assertFalse(non_integrated)
            return {
                'status': 'submitted',
                'message': 'Mock Ship Order submitted successfully.',
                'order_sn': order_sn,
                'package_number': package_number,
            }

        with patch.object(ShopeeMockClient, 'ship_order', ship_order_check):
            action = wizard.action_confirm_ship_order()

        self.assertEqual(action['tag'], 'display_notification')
        self.assertIn('submitted', action['params']['message'])

    def test_ship_order_wizard_raw_parameters_toggle(self):
        self._authorize()
        order = self.ShopeeOrder.create({
            'account_id': self.account.id,
            'order_sn': 'MOCK-READY-MANUAL',
            'order_status': 'READY_TO_SHIP',
        })
        wizard = self.ShipOrderWizard.create({
            'order_id': order.id,
        })

        action = wizard.action_toggle_raw_parameters()

        self.assertTrue(wizard.show_raw_parameters)
        self.assertEqual(action['res_model'], 'shopee.ship.order.wizard')

    def test_ship_order_wizard_pickup_requires_parameter_options(self):
        self._authorize()
        order = self.ShopeeOrder.create({
            'account_id': self.account.id,
            'order_sn': 'MOCK-READY-MANUAL',
            'order_status': 'READY_TO_SHIP',
        })
        wizard = self.ShipOrderWizard.create({
            'order_id': order.id,
            'shipping_method': 'pickup',
        })

        with self.assertRaises(UserError):
            wizard.action_confirm_ship_order()

    def test_ship_order_wizard_rejects_invalid_non_integrated_json(self):
        self._authorize()
        order = self.ShopeeOrder.create({
            'account_id': self.account.id,
            'order_sn': 'MOCK-READY-MANUAL',
            'order_status': 'READY_TO_SHIP',
        })
        wizard = self.ShipOrderWizard.create({
            'order_id': order.id,
            'shipping_method': 'non_integrated',
            'non_integrated_payload': '{not json}',
        })

        with self.assertRaises(UserError):
            wizard.action_confirm_ship_order()

    def test_ship_order_rejects_unpaid_order(self):
        self._authorize()
        self._create_mapping()
        self.account._get_order_service().import_orders(statuses=('UNPAID',))
        order = self.ShopeeOrder.create({
            'account_id': self.account.id,
            'order_sn': 'MOCK-UNPAID-MANUAL',
            'order_status': 'UNPAID',
        })

        with self.assertRaises(ValueError):
            order._get_logistics_service().ship_order()

    def test_import_ready_order_updates_delivery_tracking_only(self):
        self._authorize()
        product = self._create_product()
        self._add_stock(product)
        self._create_mapping(product=product)

        self.account._get_order_service().import_orders(statuses=('READY_TO_SHIP',))

        order = self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-READY-001'),
        ], limit=1)
        self.assertEqual(order.sale_order_id.state, 'sale')
        self.assertEqual(order.tracking_number, 'SPXVNREADY001')
        if 'picking_ids' in order.sale_order_id._fields and order.sale_order_id.picking_ids:
            picking = order.sale_order_id.picking_ids[:1]
            self.assertNotEqual(picking.state, 'done')
            if 'carrier_tracking_ref' in picking._fields:
                self.assertEqual(picking.carrier_tracking_ref, 'SPXVNREADY001')

    def test_import_shipped_order_auto_validates_delivery_when_policy_enabled(self):
        self.account.delivery_sync_policy = 'auto_validate_on_shipped'
        self._authorize()
        product = self._create_product()
        self._add_stock(product)
        self._create_mapping(product=product)

        self.account._get_order_service().import_orders(statuses=('SHIPPED',))

        order = self.ShopeeOrder.search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', 'MOCK-SHIPPED-001'),
        ], limit=1)
        self.assertEqual(order.sale_order_id.state, 'sale')
        if 'picking_ids' in order.sale_order_id._fields and order.sale_order_id.picking_ids:
            self.assertTrue(any(picking.state == 'done' for picking in order.sale_order_id.picking_ids))
        delivery_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'sync_delivery'),
        ], order='id desc', limit=1)
        self.assertTrue(delivery_log)

    def test_sync_stock_mock_success(self):
        product = self._create_product()
        self._create_mapping(product=product)

        summary = self.account._get_stock_service().sync_stock()

        self.assertEqual(summary['synced'], 1)
        success_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'sync_stock_product'),
            ('status', '=', 'success'),
        ], limit=1)
        self.assertTrue(success_log)
        self.assertIn('success_list', success_log.response_payload)

    def test_sync_stock_mock_failure(self):
        product = self._create_product()
        self._create_mapping(product=product)

        def update_stock_fail(client, *args, **kwargs):
            raise ShopeeClientError(
                'mock stock update failed',
                request_payload=kwargs,
                response_payload={'error': 'stock_update_failed'},
            )

        with patch.object(ShopeeMockClient, 'update_stock', update_stock_fail):
            summary = self.account._get_stock_service().sync_stock()

        self.assertEqual(summary['failed'], 1)
        failed_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'sync_stock_product'),
            ('status', '=', 'failed'),
        ], order='id desc', limit=1)
        self.assertEqual(failed_log.error_message, 'mock stock update failed')

    def test_sync_stock_failure_list_marks_mapping_failed(self):
        product = self._create_product()
        self._create_mapping(product=product, model_id='910000002')

        def update_stock_failure_list(client, item_id, model_id=False, stock=0):
            return {
                'failure_list': [
                    {
                        'item_id': int(item_id),
                        'model_id': int(model_id),
                        'failed_reason': 'model stock is locked',
                    },
                ],
                'success_list': [],
            }

        with patch.object(ShopeeMockClient, 'update_stock', update_stock_failure_list):
            summary = self.account._get_stock_service().sync_stock()

        self.assertEqual(summary['failed'], 1)
        failed_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'sync_stock_product'),
            ('status', '=', 'failed'),
        ], order='id desc', limit=1)
        self.assertIn('model stock is locked', failed_log.error_message)
        self.assertIn('matched_failure', failed_log.response_payload)

    def test_sync_stock_ambiguous_response_marks_mapping_failed(self):
        product = self._create_product()
        self._create_mapping(product=product)

        with patch.object(ShopeeMockClient, 'update_stock', return_value={'item_id': 900000001}):
            summary = self.account._get_stock_service().sync_stock()

        self.assertEqual(summary['failed'], 1)
        failed_log = self.SyncLog.search([
            ('account_id', '=', self.account.id),
            ('operation', '=', 'sync_stock_product'),
            ('status', '=', 'failed'),
        ], order='id desc', limit=1)
        self.assertIn('did not include success_list or failure_list', failed_log.error_message)
