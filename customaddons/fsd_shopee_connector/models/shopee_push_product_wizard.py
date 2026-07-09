# -*- coding: utf-8 -*-
import json
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ShopeePushProductWizard(models.TransientModel):
    _name = 'shopee.push.product.wizard'
    _description = 'Shopee Push Product Wizard'

    account_id = fields.Many2one(
        'shopee.account',
        string='Shopee Account',
        required=True,
        domain="[('id', 'in', allowed_account_ids)]",
    )
    allowed_account_ids = fields.Many2many(
        'shopee.account',
        string='Allowed Shopee Accounts',
        compute='_compute_allowed_account_ids',
    )
    product_tmpl_id = fields.Many2one(
        'product.template',
        string='Odoo Product',
        required=True,
        readonly=True,
    )
    item_name = fields.Char(string='Shopee Product Name', required=True)
    description = fields.Text(string='Description')
    category_id = fields.Many2one(
        'shopee.category',
        string='Shopee Category',
        domain="[('account_id', '=', account_id), ('active', '=', True), ('is_leaf', '=', True)]",
    )
    weight = fields.Float(string='Weight', required=True, default=0.1)
    package_height = fields.Integer(string='Package Height (cm)')
    package_length = fields.Integer(string='Package Length (cm)')
    package_width = fields.Integer(string='Package Width (cm)')
    item_status = fields.Selection([
        ('UNLIST', 'Unlisted'),
        ('NORMAL', 'Published'),
    ], required=True, default='UNLIST')
    is_pre_order = fields.Boolean(string='Pre-order')
    days_to_ship = fields.Integer(string='Days to Ship')
    gtin_code = fields.Char(string='GTIN', help='Use 00 when the category allows declaring no GTIN.')
    size_chart_image_id = fields.Binary(string='Size Chart Image')
    size_chart_image_name = fields.Char(string='Size Chart Image Name')
    size_chart_template_id = fields.Integer(string='Size Chart Template ID')
    size_chart_template_record_id = fields.Many2one(
        'shopee.category.size.chart.template',
        string='Size Chart Template',
        domain="[('category_id', '=', category_id), ('active', '=', True)]",
    )
    brand_id = fields.Many2one(
        'shopee.category.brand',
        string='Brand',
        domain="[('category_id', '=', category_id), ('active', '=', True)]",
    )
    attribute_line_ids = fields.One2many(
        'shopee.push.product.attribute.line', 'wizard_id', string='Category Attributes',
    )
    logistic_line_ids = fields.One2many(
        'shopee.push.product.logistic.line', 'wizard_id', string='Logistics',
    )
    condition = fields.Selection(
        [
            ('NEW', 'New'),
            ('USED', 'Used'),
        ],
        string='Condition',
        required=True,
        default='NEW',
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        product_template = self.env['product.template'].browse(values.get('product_tmpl_id'))
        if product_template:
            values.setdefault('item_name', product_template.display_name)
            values.setdefault('description', self._default_description(product_template))
            values.setdefault('weight', float(getattr(product_template, 'weight', 0.0) or 0.1))
        return values

    @api.depends('product_tmpl_id')
    def _compute_allowed_account_ids(self):
        active_accounts = self.env['shopee.account'].sudo().search([('active', '=', True)])
        for wizard in self:
            if wizard.product_tmpl_id:
                wizard.allowed_account_ids = wizard.product_tmpl_id._get_unmapped_shopee_accounts()
            else:
                wizard.allowed_account_ids = active_accounts

    @api.onchange('account_id')
    def _onchange_account_id(self):
        self.category_id = False
        self.brand_id = False
        self.size_chart_template_record_id = False
        self.size_chart_template_id = False
        self.attribute_line_ids = [(5, 0, 0)]
        self.logistic_line_ids = [(5, 0, 0)]

    @api.onchange('category_id')
    def _onchange_category_id(self):
        self.brand_id = False
        self._populate_requirement_lines()

    @api.constrains('weight')
    def _check_push_values(self):
        for wizard in self:
            if wizard.weight <= 0:
                raise ValidationError(_('Shopee weight must be greater than 0.'))

    def action_sync_categories(self):
        self.ensure_one()
        if not self.account_id:
            raise UserError(_('Select a Shopee account before syncing categories.'))
        try:
            self.account_id._get_product_service().sync_categories()
        except Exception as error:
            raise UserError(_('Shopee category sync failed: %s') % error) from error
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_load_requirements(self):
        self.ensure_one()
        if not self.account_id or not self.category_id:
            raise UserError(_('Select a Shopee account and leaf category first.'))
        try:
            self.account_id._get_product_service().sync_category_metadata(self.category_id)
        except Exception as error:
            raise UserError(_('Shopee product requirement sync failed: %s') % error) from error
        self._populate_requirement_lines()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_push_product(self):
        self.ensure_one()
        if self.account_id not in self.allowed_account_ids:
            raise UserError(_('This product already has an active Shopee mapping for the selected account. Open Shopee Mappings to manage it.'))
        if self.account_id.environment != 'mock' and not self.account_id.access_token:
            raise UserError(_('Authorize the Shopee account before pushing products.'))
        payload = self._prepare_push_payload()
        try:
            result = self.account_id._get_product_service().push_product(
                product_template=self.product_tmpl_id,
                payload=payload,
            )
        except Exception as error:
            raise UserError(_('Shopee product push failed: %s') % error) from error

        return self.account_id._notification(
            _('Shopee product pushed. Item ID: %(item_id)s') % {
                'item_id': result.get('item_id') or '',
            },
            'success',
            next_action={'type': 'ir.actions.client', 'tag': 'reload'},
        )

    def _prepare_push_payload(self):
        self.ensure_one()
        if not self.category_id:
            raise UserError(_('Select a Shopee Category before pushing the product.'))
        if self.category_id.account_id != self.account_id:
            raise UserError(_('Shopee Category must belong to the selected account.'))
        if not self.category_id.is_leaf:
            raise UserError(_('Select a leaf Shopee Category.'))
        metadata_stale = (
            not self.category_id.metadata_synced_at
            or self.category_id.metadata_synced_at < fields.Datetime.now() - timedelta(hours=24)
        )
        if metadata_stale:
            self.account_id._get_product_service().sync_category_metadata(self.category_id)
            self._populate_requirement_lines()
            raise UserError(_('Shopee requirements were loaded. Review attributes, brand, package and logistics, then push again.'))
        self._validate_listing_requirements()
        payload = {
            'item_name': self.item_name,
            'description': self.description or self.item_name,
            'category_id': int(self.category_id.shopee_category_id),
            'category_name': self.category_id.complete_name,
            'image_data': self.product_tmpl_id.image_1920,
            'image_name': self.product_tmpl_id.name,
            'weight': float(self.weight),
            'condition': self.condition,
            'item_status': self.item_status,
            'logistic_info': self._prepare_logistic_info(),
            'attribute_list': self._prepare_attribute_list(),
        }
        dimension = self._prepare_dimension()
        if dimension:
            payload['dimension'] = dimension
        if self.brand_id:
            payload['brand'] = {
                'brand_id': int(self.brand_id.shopee_brand_id),
                'original_brand_name': self.brand_id.original_name,
            }
        gtin_code = (self.gtin_code or '').strip()
        if not gtin_code and self.category_id.gtin_validation_rule == 'FLEXIBLE':
            gtin_code = '00'
        if not gtin_code and self.category_id.gtin_validation_rule == 'MANDATORY':
            first_variant = self.product_tmpl_id.product_variant_ids.filtered('active')[:1]
            gtin_code = (getattr(first_variant, 'barcode', False) or '').strip()
        if gtin_code:
            payload['gtin_code'] = gtin_code
        template_id = self.size_chart_template_record_id.shopee_size_chart_id if self.size_chart_template_record_id else self.size_chart_template_id
        if self.size_chart_image_id or template_id:
            payload['size_chart_info'] = {}
            if self.size_chart_image_id:
                image_name = self.size_chart_image_name or self.item_name or self.product_tmpl_id.name
                response = self.account_id._get_product_service().upload_image(
                    image_data=self.size_chart_image_id,
                    image_name=image_name,
                )
                image_id = response.get('image_id') or response.get('image_info', {}).get('image_id')
                if not image_id:
                    raise UserError(_('Shopee image upload response did not include image_id.'))
                payload['size_chart_info']['size_chart'] = image_id
            if template_id:
                payload['size_chart_info']['size_chart_id'] = int(template_id)
        if self.is_pre_order:
            payload['pre_order'] = {'is_pre_order': True, 'days_to_ship': int(self.days_to_ship)}
        else:
            payload['pre_order'] = {'is_pre_order': False}
        payload.update(self._variant_payload())
        return payload

    def _populate_requirement_lines(self):
        for wizard in self:
            category = wizard.category_id
            attribute_commands = [(5, 0, 0)]
            if category:
                for attribute in category.attribute_ids:
                    dependency = ''
                    if attribute.parent_value_id:
                        dependency = _('Required when %(attribute)s is %(value)s') % {
                            'attribute': attribute.parent_value_id.attribute_id.name,
                            'value': attribute.parent_value_id.name,
                        }
                    attribute_commands.append((0, 0, {
                        'attribute_id': attribute.id,
                        'dependency_note': dependency,
                        'value_unit': (attribute.available_units() or [''])[0],
                    }))
            wizard.attribute_line_ids = attribute_commands

            logistic_commands = [(5, 0, 0)]
            if wizard.account_id:
                channels = wizard.account_id.logistics_channel_ids.filtered(
                    lambda channel: channel.active and channel.shop_enabled
                )
                for channel in channels:
                    logistic_commands.append((0, 0, {
                        'channel_id': channel.id,
                        'enabled': bool(channel.force_enable or channel.compulsory_channel),
                    }))
            wizard.logistic_line_ids = logistic_commands

    def _prepare_attribute_list(self):
        result_by_attribute = {}
        for line in self.attribute_line_ids:
            if not line.value_ids and not line.custom_value:
                continue
            values = [{
                'value_id': int(value.shopee_value_id),
                'original_value_name': value.name,
                **({'value_unit': line.value_unit} if line.value_unit else {}),
            } for value in line.value_ids]
            if line.custom_value:
                values.append({
                    'value_id': 0,
                    'original_value_name': line.custom_value,
                    **({'value_unit': line.value_unit} if line.value_unit else {}),
                })
            attribute_id = int(line.attribute_id.shopee_attribute_id)
            item = result_by_attribute.setdefault(attribute_id, {
                'attribute_id': attribute_id,
                'attribute_value_list': [],
            })
            item['attribute_value_list'].extend(values)
        return list(result_by_attribute.values())

    def _prepare_dimension(self):
        values = (self.package_height, self.package_length, self.package_width)
        if not any(values):
            return False
        return {
            'package_height': int(self.package_height),
            'package_length': int(self.package_length),
            'package_width': int(self.package_width),
        }

    def _prepare_logistic_info(self):
        result = []
        for line in self.logistic_line_ids.filtered('enabled'):
            channel = line.channel_id
            vals = {'logistic_id': int(channel.shopee_logistic_id), 'enabled': True}
            if channel.fee_type == 'SIZE_SELECTION':
                vals['size_id'] = int(line.size_id.shopee_size_id)
            elif channel.fee_type == 'CUSTOM_PRICE':
                vals['shipping_fee'] = float(line.shipping_fee)
            if line.is_free:
                vals['is_free'] = True
            result.append(vals)
        return result

    def _validate_listing_requirements(self):
        category = self.category_id
        selected_value_ids = self.attribute_line_ids.mapped('value_ids').ids
        for line in self.attribute_line_ids:
            attribute = line.attribute_id
            dependency_active = not attribute.parent_value_id or attribute.parent_value_id.id in selected_value_ids
            if attribute.mandatory and dependency_active and not line.value_ids and not line.custom_value:
                raise UserError(_('Mandatory Shopee attribute is missing: %s') % attribute.name)
            value_count = len(line.value_ids) + (1 if line.custom_value else 0)
            if value_count > max(1, attribute.max_value_count):
                raise UserError(_('Too many values selected for Shopee attribute: %s') % attribute.name)
            if line.custom_value and attribute.input_type in (1, 4):
                raise UserError(_('Custom values are not allowed for Shopee attribute: %s') % attribute.name)
            if line.custom_value and attribute.validation_type == 1:
                try:
                    int(line.custom_value)
                except (TypeError, ValueError) as error:
                    raise UserError(_('Shopee attribute %s requires an integer value.') % attribute.name) from error
            if line.custom_value and attribute.validation_type == 3:
                try:
                    float(line.custom_value)
                except (TypeError, ValueError) as error:
                    raise UserError(_('Shopee attribute %s requires a numeric value.') % attribute.name) from error
            units = attribute.available_units()
            if line.value_unit and units and line.value_unit not in units:
                raise UserError(_('Invalid unit for Shopee attribute: %s') % attribute.name)
            if value_count and attribute.format_type == 2 and units and not line.value_unit:
                raise UserError(_('A unit is required for Shopee attribute: %s') % attribute.name)
        if category.brand_mandatory and not self.brand_id:
            raise UserError(_('Brand is mandatory for this Shopee category.'))
        if category.size_chart_mandatory and not self.size_chart_image_id and not (self.size_chart_template_record_id or self.size_chart_template_id):
            raise UserError(_('A size chart is mandatory for this Shopee category.'))
        if self.size_chart_image_id and not category.support_image_size_chart:
            raise UserError(_('This Shopee category does not support image size charts.'))
        if (self.size_chart_template_record_id or self.size_chart_template_id) and not category.support_template_size_chart:
            raise UserError(_('This Shopee category does not support template size charts.'))
        dimension = self._prepare_dimension()
        if category.dimension_mandatory and not dimension:
            raise UserError(_('Package height, length and width are mandatory for this Shopee category.'))
        if dimension and any(value <= 0 for value in dimension.values()):
            raise UserError(_('All package dimensions must be greater than zero.'))
        gtin = (self.gtin_code or '').strip()
        has_variations = bool(self.product_tmpl_id.attribute_line_ids.filtered(lambda line: line.value_ids))
        if not has_variations and category.gtin_validation_rule == 'MANDATORY' and (not gtin or gtin == '00'):
            raise UserError(_('A valid GTIN is mandatory for this Shopee category.'))
        if not has_variations and category.gtin_validation_rule == 'FLEXIBLE' and not gtin:
            raise UserError(_('Enter a GTIN or 00 to declare that this item has no GTIN.'))
        if gtin and gtin != '00' and (not gtin.isdigit() or len(gtin) < 8 or len(gtin) > 14):
            raise UserError(_('GTIN must contain 8 to 14 digits, or use 00 when allowed.'))
        enabled_lines = self.logistic_line_ids.filtered('enabled')
        if not enabled_lines:
            raise UserError(_('Enable at least one Shopee logistics channel.'))
        compulsory = self.logistic_line_ids.filtered(lambda line: line.channel_id.compulsory_channel)
        if compulsory and not compulsory.filtered('enabled'):
            raise UserError(_('At least one compulsory Shopee logistics channel must be enabled.'))
        for line in enabled_lines:
            channel = line.channel_id
            if channel.fee_type == 'SIZE_SELECTION' and not line.size_id:
                raise UserError(_('Select a logistics size for %s.') % channel.name)
            if channel.fee_type == 'CUSTOM_PRICE' and line.shipping_fee < 0:
                raise UserError(_('Shipping fee cannot be negative for %s.') % channel.name)
            if channel.item_min_weight and self.weight < channel.item_min_weight:
                raise UserError(_('Weight is below the minimum for %s.') % channel.name)
            if channel.item_max_weight and self.weight > channel.item_max_weight:
                raise UserError(_('Weight exceeds the maximum for %s.') % channel.name)
            if dimension:
                comparisons = (
                    ('package_height', channel.max_height),
                    ('package_width', channel.max_width),
                    ('package_length', channel.max_length),
                )
                for field_name, maximum in comparisons:
                    if maximum and dimension[field_name] > maximum:
                        raise UserError(_('Package dimension exceeds the limit for %s.') % channel.name)
                if channel.max_dimension_sum and sum(dimension.values()) > channel.max_dimension_sum:
                    raise UserError(_('Package dimension sum exceeds the limit for %s.') % channel.name)
                volume = self.package_height * self.package_width * self.package_length
                if channel.max_volume and volume > channel.max_volume:
                    raise UserError(_('Package volume exceeds the limit for %s.') % channel.name)
            try:
                rules = json.loads(channel.relation_rules_json or '[]')
            except (TypeError, ValueError):
                rules = []
            enabled_channel_ids = {int(value.channel_id.shopee_logistic_id) for value in enabled_lines}
            for rule in rules:
                missing = set(rule.get('related_enabled_channels') or []) - enabled_channel_ids
                if missing:
                    raise UserError(_('Enable related logistics channels %(channels)s required by %(channel)s.') % {
                        'channels': ', '.join(str(value) for value in sorted(missing)),
                        'channel': channel.name,
                    })
        if self.is_pre_order and self.days_to_ship <= 0:
            raise UserError(_('Days to Ship must be greater than zero for pre-order items.'))
        if self.is_pre_order and category.pre_order_min_days and self.days_to_ship < category.pre_order_min_days:
            raise UserError(_('Days to Ship is below the Shopee category minimum.'))
        if self.is_pre_order and category.pre_order_max_days and self.days_to_ship > category.pre_order_max_days:
            raise UserError(_('Days to Ship exceeds the Shopee category maximum.'))

    def _variant_payload(self):
        self.ensure_one()
        product_template = self.product_tmpl_id
        variants = product_template.product_variant_ids.filtered(lambda product: product.active)
        if not variants:
            raise UserError(_('The product template has no active variants.'))

        attribute_lines = product_template.attribute_line_ids.filtered(lambda line: line.value_ids)
        if len(attribute_lines) > 2:
            raise UserError(_('Shopee supports up to two variation tiers.'))

        tier_variation = []
        attribute_index_by_id = {}
        for tier_index, line in enumerate(attribute_lines):
            attribute_index_by_id[line.attribute_id.id] = tier_index
            tier_variation.append({
                'name': line.attribute_id.name,
                'option_list': [
                    {'option': value.name}
                    for value in line.value_ids
                ],
            })

        model_list = []
        single_variant = len(variants) == 1 and not tier_variation
        for variant in variants:
            seller_sku = variant.default_code or str(variant.id)
            price = self._default_price(variant)
            stock = max(0, int(getattr(variant, 'qty_available', 0) or 0))
            if price <= 0:
                raise UserError(_('Shopee price must be greater than 0 for variant %s.') % variant.display_name)

            model = {
                'seller_sku': seller_sku,
                'original_price': float(price),
                'stock': stock,
                'odoo_product_id': variant.id,
            }
            variant_gtin = (getattr(variant, 'barcode', False) or '').strip()
            if self.category_id.gtin_validation_rule == 'MANDATORY' and not variant_gtin:
                raise UserError(_('A GTIN is mandatory for variant %s.') % variant.display_name)
            if self.category_id.gtin_validation_rule == 'FLEXIBLE' and not variant_gtin:
                variant_gtin = '00'
            if variant_gtin:
                model['gtin_code'] = variant_gtin
            if not single_variant:
                model['tier_index'] = self._variant_tier_index(variant, tier_variation, attribute_index_by_id)
            model_list.append(model)

        return {
            'tier_variation': tier_variation,
            'model_list': model_list,
        }

    def _variant_tier_index(self, variant, tier_variation, attribute_index_by_id):
        tier_index = [0] * len(tier_variation)
        value_by_attribute_id = {
            value.attribute_id.id: value
            for value in variant.product_template_attribute_value_ids.product_attribute_value_id
        }
        for attribute_id, index in attribute_index_by_id.items():
            value = value_by_attribute_id.get(attribute_id)
            if not value:
                raise UserError(_('Variant %s is missing a Shopee variation value.') % variant.display_name)
            options = tier_variation[index]['option_list']
            option_names = [option['option'] for option in options]
            tier_index[index] = option_names.index(value.name)
        return tier_index

    @api.model
    def _default_description(self, product_template):
        return (
            getattr(product_template, 'description_sale', False)
            or product_template.display_name
        )

    @api.model
    def _default_price(self, product):
        if 'lst_price' in product._fields:
            return float(product.lst_price or 0.0)
        return float(getattr(product, 'list_price', 0.0) or 0.0)


class ShopeePushProductAttributeLine(models.TransientModel):
    _name = 'shopee.push.product.attribute.line'
    _description = 'Shopee Push Product Attribute Line'

    wizard_id = fields.Many2one('shopee.push.product.wizard', required=True, ondelete='cascade')
    attribute_id = fields.Many2one('shopee.category.attribute', required=True, readonly=True)
    mandatory = fields.Boolean(related='attribute_id.mandatory', readonly=True)
    dependency_note = fields.Char(readonly=True)
    value_ids = fields.Many2many(
        'shopee.category.attribute.value',
        'shopee_push_attr_value_rel',
        'line_id',
        'value_id',
        string='Values',
        domain="[('attribute_id', '=', attribute_id)]",
    )
    custom_value = fields.Char(string='Custom Value')
    value_unit = fields.Char(string='Unit')


class ShopeePushProductLogisticLine(models.TransientModel):
    _name = 'shopee.push.product.logistic.line'
    _description = 'Shopee Push Product Logistics Line'

    wizard_id = fields.Many2one('shopee.push.product.wizard', required=True, ondelete='cascade')
    channel_id = fields.Many2one('shopee.logistics.channel', required=True, readonly=True)
    fee_type = fields.Selection(related='channel_id.fee_type', readonly=True)
    enabled = fields.Boolean()
    size_id = fields.Many2one(
        'shopee.logistics.channel.size',
        string='Size',
        domain="[('channel_id', '=', channel_id)]",
    )
    shipping_fee = fields.Float(string='Shipping Fee')
    is_free = fields.Boolean(string='Seller Covers Shipping')
