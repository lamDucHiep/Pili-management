# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models


class TikTokAttribute(models.Model):
    _name = "tiktok.attribute"
    _description = "TikTok Attribute"
    _order = "category_id, required desc, name"

    _category_attribute_unique = models.Constraint(
        "unique(category_id, tiktok_attribute_id)",
        "TikTok attribute ID must be unique per category.",
    )

    name = fields.Char(required=True)
    tiktok_attribute_id = fields.Char(required=True, index=True)
    category_id = fields.Many2one("tiktok.category", required=True, ondelete="cascade")
    shop_id = fields.Many2one(related="category_id.shop_id", store=True, readonly=True)
    tiktok_category_id = fields.Char(related="category_id.tiktok_category_id", store=True, readonly=True)
    description = fields.Text()
    required = fields.Boolean(default=False)
    is_sale_attribute = fields.Boolean(compute="_compute_is_sale_attribute", store=True)
    attribute_scope = fields.Selection(
        [
            ("product", "Product"),
            ("sales", "Sales"),
            ("unknown", "Unknown"),
        ],
        required=True,
        default="product",
    )
    attribute_type = fields.Selection(
        [
            ("product", "Product"),
            ("sales", "Sales"),
            ("unknown", "Unknown"),
        ],
        compute="_compute_attribute_type",
        store=True,
    )
    input_type = fields.Selection(
        [
            ("text", "Text"),
            ("enum", "Enum"),
            ("number", "Number"),
            ("image", "Image"),
            ("boolean", "Boolean"),
        ],
        default="text",
    )
    value_type = fields.Char()
    is_multiple_selection = fields.Boolean(default=False)
    allow_custom_value = fields.Boolean(default=False)
    unit_supported = fields.Boolean(default=False)
    active = fields.Boolean(default=True)
    raw_data = fields.Text()
    value_ids = fields.One2many("tiktok.attribute.value", "attribute_id")
    product_line_ids = fields.One2many("tiktok.product.attribute.line", "attribute_id")

    def set_raw_data(self, payload):
        self.raw_data = json.dumps(payload, ensure_ascii=False, indent=2, default=str)

    @api.depends("attribute_scope")
    def _compute_is_sale_attribute(self):
        for attribute in self:
            attribute.is_sale_attribute = attribute.attribute_scope == "sales"

    @api.depends("attribute_scope")
    def _compute_attribute_type(self):
        for attribute in self:
            attribute.attribute_type = attribute.attribute_scope or "unknown"


class TikTokAttributeValue(models.Model):
    _name = "tiktok.attribute.value"
    _description = "TikTok Attribute Value"
    _order = "attribute_id, sequence, name"

    _attribute_value_unique = models.Constraint(
        "unique(attribute_id, tiktok_attribute_value_id)",
        "TikTok attribute value ID must be unique per attribute.",
    )

    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    tiktok_attribute_value_id = fields.Char(index=True)
    display_name = fields.Char()
    attribute_id = fields.Many2one("tiktok.attribute", required=True, ondelete="cascade")
    active = fields.Boolean(default=True)
    raw_data = fields.Text()

    def set_raw_data(self, payload):
        self.raw_data = json.dumps(payload, ensure_ascii=False, indent=2, default=str)


class TikTokAttributeMapping(models.Model):
    _name = "tiktok.attribute.mapping"
    _description = "TikTok Attribute Mapping"
    _order = "shop_id, odoo_attribute_id"

    _shop_odoo_attribute_unique = models.Constraint(
        "unique(shop_id, odoo_attribute_id)",
        "Each Odoo attribute can only map to one TikTok attribute per shop.",
    )

    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    odoo_attribute_id = fields.Many2one("product.attribute", required=True, ondelete="cascade")
    tiktok_attribute_id = fields.Many2one(
        "tiktok.attribute",
        required=True,
        domain="[('category_id.shop_id', '=', shop_id), ('attribute_scope', '=', 'sales')]",
        ondelete="cascade",
    )
    attribute_scope = fields.Selection(
        related="tiktok_attribute_id.attribute_scope",
        store=True,
        readonly=True,
    )
    note = fields.Char()
