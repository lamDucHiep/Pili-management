# -*- coding: utf-8 -*-
from odoo import fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    care_discount_line = fields.Boolean(default=False, copy=False)
    care_reward_type = fields.Selection(
        [
            ("points", "Points"),
            ("coin", "Coin"),
        ],
        copy=False,
    )
