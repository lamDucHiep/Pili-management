# -*- coding: utf-8 -*-
from odoo import fields, models


class CareCustomerCoinTx(models.Model):
    _name = "care.customer.coin.tx"
    _description = "Care Customer Coin Transaction"
    _order = "create_date desc, id desc"

    profile_id = fields.Many2one("care.customer.profile", required=True, ondelete="cascade")
    partner_id = fields.Many2one(related="profile_id.partner_id", store=True, readonly=True)
    amount = fields.Integer(required=True)
    note = fields.Char()
    tx_type = fields.Selection(
        [
            ("earn", "Earn"),
            ("spend", "Spend"),
            ("adjust", "Adjust"),
        ],
        default="adjust",
        required=True,
    )
