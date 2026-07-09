# -*- coding: utf-8 -*-
from odoo import fields, models


class LoyaltyPoint(models.Model):
    _name = "loyalty.point"
    _description = "Loyalty Point Ledger"
    _order = "create_date desc, id desc"

    profile_id = fields.Many2one("care.customer.profile", required=True, ondelete="cascade")
    partner_id = fields.Many2one(related="profile_id.partner_id", store=True, readonly=True)
    order_id = fields.Many2one("sale.order", readonly=True)
    pos_order_id = fields.Many2one("pos.order", readonly=True)
    amount = fields.Integer(required=True)
    point_type = fields.Selection(
        [
            ("earn", "Earn"),
            ("redeem", "Redeem"),
            ("adjust", "Adjust"),
            ("expire", "Expire"),
        ],
        default="adjust",
        required=True,
    )
    note = fields.Char()
    balance_after = fields.Integer(readonly=True)
