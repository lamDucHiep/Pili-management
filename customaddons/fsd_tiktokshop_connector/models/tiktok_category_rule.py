# -*- coding: utf-8 -*-
import json

from odoo import fields, models


class TikTokCategoryRule(models.Model):
    _name = "tiktok.category.rule"
    _description = "TikTok Category Rule"
    _order = "shop_id, category_id"

    _shop_category_rule_unique = models.Constraint(
        "unique(shop_id, category_id)",
        "TikTok category rules must be unique per shop and category.",
    )

    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    category_id = fields.Many2one("tiktok.category", required=True, ondelete="cascade")
    tiktok_category_id = fields.Char(related="category_id.tiktok_category_id", store=True, readonly=True)
    requires_brand = fields.Boolean(default=False)
    requires_package_weight = fields.Boolean(default=False)
    requires_package_dimension = fields.Boolean(default=False)
    requires_certification = fields.Boolean(default=False)
    requires_size_chart = fields.Boolean(default=False)
    raw_data = fields.Text(required=True)
    last_sync_at = fields.Datetime()
    active = fields.Boolean(default=True)

    def set_raw_data(self, payload):
        self.raw_data = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
