# -*- coding: utf-8 -*-
import json

from odoo import fields, models


class ShopeeCategoryAttribute(models.Model):
    _name = 'shopee.category.attribute'
    _description = 'Shopee Category Attribute'
    _order = 'mandatory desc, sequence, name'

    category_id = fields.Many2one('shopee.category', required=True, index=True, ondelete='cascade')
    shopee_attribute_id = fields.Char(string='Shopee Attribute ID', required=True, index=True)
    dependency_path = fields.Char(default='', index=True)
    parent_value_id = fields.Many2one('shopee.category.attribute.value', index=True, ondelete='cascade')
    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    mandatory = fields.Boolean(index=True)
    input_type = fields.Integer(help='Shopee input type returned by get_attribute_tree.')
    validation_type = fields.Integer(help='Shopee input validation type returned by get_attribute_tree.')
    format_type = fields.Integer()
    max_value_count = fields.Integer(default=1)
    support_search_value = fields.Boolean()
    units_json = fields.Text(default='[]')
    value_ids = fields.One2many('shopee.category.attribute.value', 'attribute_id', readonly=True)

    _category_attribute_unique = models.Constraint(
        'unique(category_id, shopee_attribute_id, dependency_path)',
        'A Shopee attribute already exists for this category.',
    )

    def available_units(self):
        self.ensure_one()
        try:
            value = json.loads(self.units_json or '[]')
        except (TypeError, ValueError):
            return []
        return value if isinstance(value, list) else []


class ShopeeCategoryAttributeValue(models.Model):
    _name = 'shopee.category.attribute.value'
    _description = 'Shopee Category Attribute Value'
    _order = 'name, shopee_value_id'

    attribute_id = fields.Many2one('shopee.category.attribute', required=True, index=True, ondelete='cascade')
    shopee_value_id = fields.Char(string='Shopee Value ID', required=True, index=True)
    name = fields.Char(required=True)
    value_unit = fields.Char()

    _attribute_value_unique = models.Constraint(
        'unique(attribute_id, shopee_value_id)',
        'A Shopee attribute value already exists for this attribute.',
    )


class ShopeeCategoryBrand(models.Model):
    _name = 'shopee.category.brand'
    _description = 'Shopee Category Brand'
    _order = 'name, shopee_brand_id'
    _rec_name = 'name'

    category_id = fields.Many2one('shopee.category', required=True, index=True, ondelete='cascade')
    shopee_brand_id = fields.Char(string='Shopee Brand ID', required=True, index=True)
    original_name = fields.Char(required=True)
    name = fields.Char(string='Display Brand Name', required=True, default='Shopee Brand')
    active = fields.Boolean(default=True)

    _category_brand_unique = models.Constraint(
        'unique(category_id, shopee_brand_id)',
        'A Shopee brand already exists for this category.',
    )


class ShopeeCategorySizeChartTemplate(models.Model):
    _name = 'shopee.category.size.chart.template'
    _description = 'Shopee Category Size Chart Template'
    _order = 'name, shopee_size_chart_id'
    _rec_name = 'name'

    category_id = fields.Many2one('shopee.category', required=True, index=True, ondelete='cascade')
    shopee_size_chart_id = fields.Char(string='Shopee Size Chart ID', required=True, index=True)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)

    _category_size_chart_unique = models.Constraint(
        'unique(category_id, shopee_size_chart_id)',
        'A Shopee size chart template already exists for this category.',
    )


class ShopeeLogisticsChannel(models.Model):
    _name = 'shopee.logistics.channel'
    _description = 'Shopee Logistics Channel'
    _order = 'name, shopee_logistic_id'

    account_id = fields.Many2one('shopee.account', required=True, index=True, ondelete='cascade')
    shopee_logistic_id = fields.Char(string='Shopee Logistics ID', required=True, index=True)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    shop_enabled = fields.Boolean()
    force_enable = fields.Boolean()
    compulsory_channel = fields.Boolean()
    fee_type = fields.Selection([
        ('SIZE_SELECTION', 'Size Selection'),
        ('SIZE_INPUT', 'Size Input'),
        ('FIXED_DEFAULT_PRICE', 'Fixed Default Price'),
        ('CUSTOM_PRICE', 'Custom Price'),
    ])
    item_min_weight = fields.Float()
    item_max_weight = fields.Float()
    max_height = fields.Float()
    max_width = fields.Float()
    max_length = fields.Float()
    max_dimension_sum = fields.Float()
    max_volume = fields.Float()
    relation_rules_json = fields.Text(default='[]')
    size_ids = fields.One2many('shopee.logistics.channel.size', 'channel_id', readonly=True)

    _account_logistic_unique = models.Constraint(
        'unique(account_id, shopee_logistic_id)',
        'A Shopee logistics channel already exists for this account.',
    )


class ShopeeLogisticsChannelSize(models.Model):
    _name = 'shopee.logistics.channel.size'
    _description = 'Shopee Logistics Channel Size'
    _order = 'name, shopee_size_id'

    channel_id = fields.Many2one('shopee.logistics.channel', required=True, index=True, ondelete='cascade')
    shopee_size_id = fields.Char(string='Shopee Size ID', required=True, index=True)
    name = fields.Char(required=True)
    default_price = fields.Float()

    _channel_size_unique = models.Constraint(
        'unique(channel_id, shopee_size_id)',
        'A Shopee logistics size already exists for this channel.',
    )
