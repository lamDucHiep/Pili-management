# -*- coding: utf-8 -*-
import json

from odoo import _, fields, models

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TikTokCategory(models.Model):
    _name = "tiktok.category"
    _description = "TikTok Category"
    _order = "shop_id, parent_path, name"
    _parent_name = "parent_id"
    _parent_store = True

    _shop_category_unique = models.Constraint(
        "unique(shop_id, tiktok_category_id)",
        "TikTok category ID must be unique per shop.",
    )

    name = fields.Char(required=True)
    tiktok_category_id = fields.Char(required=True, index=True)
    parent_id = fields.Many2one("tiktok.category", ondelete="cascade")
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many("tiktok.category", "parent_id")
    is_leaf = fields.Boolean(default=False)
    is_available = fields.Boolean(default=True)
    category_status = fields.Char()
    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    raw_data = fields.Text()
    attribute_ids = fields.One2many("tiktok.attribute", "category_id")
    rule_ids = fields.One2many("tiktok.category.rule", "category_id")
    last_attribute_sync_at = fields.Datetime()
    last_rule_sync_at = fields.Datetime()

    def set_raw_data(self, payload):
        self.raw_data = json.dumps(payload, ensure_ascii=False, indent=2, default=str)

    def action_sync_attributes(self):
        self.ensure_one()
        synced_attributes = TikTokService(
            self.env,
            self.shop_id.config_id,
            shop=self.shop_id,
        ).sync_category_attributes(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok attributes synced: %s") % len(synced_attributes),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_sync_category_rules(self):
        self.ensure_one()
        synced_rule = TikTokService(
            self.env,
            self.shop_id.config_id,
            shop=self.shop_id,
        ).sync_category_rules_for_category(self.shop_id, self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok category rules synced: %s") % (1 if synced_rule else 0),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }


class TikTokCategoryMapping(models.Model):
    _name = "tiktok.category.mapping"
    _description = "TikTok Category Mapping"
    _order = "shop_id, odoo_category_id"

    _shop_odoo_category_unique = models.Constraint(
        "unique(shop_id, odoo_category_id)",
        "Each Odoo category can only map to one TikTok category per shop.",
    )
    _shop_tiktok_category_unique = models.Constraint(
        "unique(shop_id, tiktok_category_id)",
        "Each TikTok category can only be assigned once per shop.",
    )

    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    odoo_category_id = fields.Many2one("product.category", required=True, ondelete="cascade")
    tiktok_category_id = fields.Many2one(
        "tiktok.category",
        required=True,
        domain="[('shop_id', '=', shop_id), ('is_leaf', '=', True)]",
        ondelete="cascade",
    )
    note = fields.Char()

    def action_apply_to_products(self):
        for mapping in self:
            products = self.env["product.template"].search(
                [("categ_id", "=", mapping.odoo_category_id.id)]
            )
            products.write(
                {
                    "tiktok_shop_id": mapping.shop_id.id,
                    "tiktok_category_id": mapping.tiktok_category_id.id,
                }
            )
        return True
