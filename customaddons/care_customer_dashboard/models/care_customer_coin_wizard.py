# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import ValidationError


class CareCustomerCoinWizard(models.TransientModel):
    _name = "care.customer.coin.wizard"
    _description = "Care Customer Coin Wizard"

    profile_id = fields.Many2one("care.customer.profile", required=True, ondelete="cascade")
    operation = fields.Selection(
        [
            ("earn", "Add coins"),
            ("spend", "Use coins"),
            ("adjust", "Adjust"),
        ],
        default="earn",
        required=True,
    )
    amount = fields.Integer(required=True)
    note = fields.Char()

    def action_confirm(self):
        self.ensure_one()
        if self.amount <= 0:
            raise ValidationError("Amount must be greater than zero.")

        profile = self.profile_id
        if self.operation == "spend" and profile.coin_balance < self.amount:
            raise ValidationError("Not enough coin balance.")

        profile.apply_coin_transaction(
            amount=self.amount,
            tx_type=self.operation,
            note=self.note,
        )
        return {"type": "ir.actions.act_window_close"}
