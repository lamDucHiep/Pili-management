# -*- coding: utf-8 -*-
import json

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class TikTokWarehouse(models.Model):
    _name = "tiktok.warehouse"
    _description = "TikTok Warehouse"
    _order = "shop_id, name, tiktok_warehouse_id"

    _shop_warehouse_unique = models.Constraint(
        "unique(shop_id, tiktok_warehouse_id)",
        "TikTok warehouse ID must be unique per shop.",
    )

    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    tiktok_warehouse_id = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    warehouse_type = fields.Char()
    sub_type = fields.Char()
    region = fields.Char()
    address = fields.Text()
    raw_data = fields.Text()
    odoo_warehouse_id = fields.Many2one("stock.warehouse", ondelete="set null")
    odoo_location_id = fields.Many2one("stock.location", ondelete="set null")
    active = fields.Boolean(default=True)
    last_sync_at = fields.Datetime()

    def set_raw_data(self, payload):
        self.raw_data = json.dumps(payload, ensure_ascii=False, indent=2, default=str)

    @api.constrains("shop_id", "odoo_warehouse_id", "odoo_location_id")
    def _check_duplicate_odoo_mapping(self):
        for warehouse in self:
            if warehouse.odoo_warehouse_id:
                duplicate_warehouse = self.search(
                    [
                        ("id", "!=", warehouse.id),
                        ("shop_id", "=", warehouse.shop_id.id),
                        ("odoo_warehouse_id", "=", warehouse.odoo_warehouse_id.id),
                    ],
                    limit=1,
                )
                if duplicate_warehouse:
                    raise ValidationError(
                        _("This Odoo warehouse is already mapped to another TikTok warehouse for the same shop.")
                    )
            if warehouse.odoo_location_id:
                duplicate_location = self.search(
                    [
                        ("id", "!=", warehouse.id),
                        ("shop_id", "=", warehouse.shop_id.id),
                        ("odoo_location_id", "=", warehouse.odoo_location_id.id),
                    ],
                    limit=1,
                )
                if duplicate_location:
                    raise ValidationError(
                        _("This Odoo location is already mapped to another TikTok warehouse for the same shop.")
                    )
