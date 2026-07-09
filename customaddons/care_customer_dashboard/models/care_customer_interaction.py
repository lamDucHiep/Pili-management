# -*- coding: utf-8 -*-
from odoo import fields, models


class CareCustomerInteraction(models.Model):
    _name = "care.customer.interaction"
    _description = "Customer Interaction"
    _order = "date desc, id desc"

    partner_id = fields.Many2one("res.partner", required=True, ondelete="cascade")
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    channel = fields.Selection(
        [
            ("call", "Call"),
            ("email", "Email"),
            ("chat", "Chat"),
            ("store", "In-store"),
            ("other", "Other"),
        ],
        default="call",
        required=True,
    )
    user_id = fields.Many2one("res.users", default=lambda self: self.env.user.id)
    summary = fields.Char(required=True)
    note = fields.Text()
    next_action_date = fields.Date()
    outcome = fields.Selection(
        [
            ("positive", "Positive"),
            ("neutral", "Neutral"),
            ("negative", "Negative"),
        ],
        default="neutral",
    )
