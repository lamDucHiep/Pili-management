# -*- coding: utf-8 -*-
from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    tiktok_order_binding_id = fields.Many2one(
        "tiktok.order.binding",
        string="TikTok Order Binding",
        ondelete="set null",
        copy=False,
    )
    tiktok_order_id = fields.Char(copy=False, index=True)
    tiktok_shop_id = fields.Many2one("tiktok.shop", string="TikTok Shop", ondelete="set null", copy=False)
