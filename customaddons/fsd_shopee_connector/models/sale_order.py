# -*- coding: utf-8 -*-
from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    shopee_order_ids = fields.One2many(
        'shopee.order',
        'sale_order_id',
        string='Shopee Orders',
        readonly=True,
    )
    shopee_order_count = fields.Integer(
        string='Shopee Order Count',
        compute='_compute_shopee_order_count',
    )

    def _compute_shopee_order_count(self):
        for order in self:
            order.shopee_order_count = len(order.shopee_order_ids)
