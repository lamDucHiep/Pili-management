# -*- coding: utf-8 -*-
from odoo import fields, models


class CareCustomerTier(models.Model):
    _name = "care.customer.tier"
    _description = "Care Customer Tier"
    _order = "min_points asc, sequence asc, id asc"

    name = fields.Char(required=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    min_points = fields.Integer(default=0)
    min_spend = fields.Monetary(default=0.0, currency_field="currency_id")
    default_discount_pct = fields.Float(string="Default Discount (%)", default=0.0)
    point_multiplier = fields.Float(default=1.0)
    birthday_reward_points = fields.Integer(default=0)
    active = fields.Boolean(default=True)
    currency_id = fields.Many2one(
        "res.currency",
        default=lambda self: self.env.company.currency_id.id,
        readonly=True,
    )
