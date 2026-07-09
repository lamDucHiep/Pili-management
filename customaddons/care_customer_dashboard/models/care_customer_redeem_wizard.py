# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class CareCustomerRedeemWizard(models.TransientModel):
    _name = "care.customer.redeem.wizard"
    _description = "Redeem Customer Coins"

    order_id = fields.Many2one("sale.order", string="Order")
    profile_id = fields.Many2one("care.customer.profile", string="Profile")
    available_coins = fields.Integer(string="Available coins", readonly=True)
    coin_to_use = fields.Integer(string="Coins to use", required=True, default=0)
    coin_value_company = fields.Float(string="Value per coin (company curr)", readonly=True)
    coin_value_order = fields.Float(string="Value per coin (order curr)", readonly=True)
    max_percent = fields.Float(string="Max percent of order", readonly=True)
    max_coins = fields.Integer(string="Max coins allowed", readonly=True)
    currency_id = fields.Many2one("res.currency", string="Currency", related="order_id.currency_id", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", related="order_id.company_id", readonly=True)
    amount_discount = fields.Monetary(string="Discount amount (order curr)", readonly=True, currency_field="currency_id")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        order = self.env.context.get("active_id") and self.env["sale.order"].browse(self.env.context.get("active_id"))
        if order:
            res.update({"order_id": order.id})
            profile = order.partner_id.ensure_care_profile() if order.partner_id else False
            if profile:
                res.update({"profile_id": profile.id})
        return res

    def _compute_redeem_info(self):
        order = self.order_id
        profile = self.profile_id
        if not profile and order and order.partner_id:
            profile = order.partner_id.ensure_care_profile()
            self.profile_id = profile.id
        self.available_coins = profile.coin_balance if profile else 0

        coin_value_company = float(
            self.env["ir.config_parameter"].sudo().get_param(
                "care_customer_dashboard.coin_redeem_rate"
            ) or 100.0
        )
        self.coin_value_company = coin_value_company
        try:
            if order and order.currency_id:
                self.coin_value_order = self.env["res.currency"]._convert(
                    coin_value_company,
                    self.env.company.currency_id,
                    order.currency_id,
                    order.company_id,
                    order.date_order or fields.Date.context_today(self),
                )
            else:
                self.coin_value_order = coin_value_company
        except Exception:
            self.coin_value_order = coin_value_company

        self.max_percent = float(
            self.env["ir.config_parameter"].sudo().get_param(
                "care_customer_dashboard.coin_max_percent"
            ) or 10.0
        )
        base_amount = 0.0
        if order:
            base_amount = sum(
                line.price_subtotal
                for line in order.order_line
                if not line.care_discount_line and (line.price_subtotal or 0.0) > 0
            )
        max_amount = base_amount * (self.max_percent / 100.0) if base_amount else 0.0
        try:
            max_amount_company = self.env["res.currency"]._convert(
                max_amount,
                order.currency_id if order and order.currency_id else self.env.company.currency_id,
                self.env.company.currency_id,
                order.company_id if order else self.env.company,
                order.date_order if order else fields.Date.context_today(self),
            )
        except Exception:
            max_amount_company = max_amount
        self.max_coins = int(max_amount_company // (coin_value_company or 1)) if coin_value_company else 0
        self.amount_discount = (self.coin_to_use or 0) * (self.coin_value_order or 0)

    @api.onchange("profile_id", "order_id")
    def _onchange_profile_or_order(self):
        self._compute_redeem_info()

    @api.onchange("coin_to_use")
    def _onchange_coin_to_use(self):
        self._compute_redeem_info()

    def action_apply(self):
        self.ensure_one()
        order = self.order_id
        if not order or not order.id:
            raise ValidationError(_("Order not found."))
        profile = self.profile_id or (order.partner_id and order.partner_id.ensure_care_profile())
        if not profile:
            raise ValidationError(_("Customer profile not found."))
        if self.coin_to_use <= 0:
            raise ValidationError(_("Enter coins to use."))
        if self.coin_to_use > profile.coin_balance:
            raise ValidationError(_("Not enough coin balance."))

        # check max percent
        base_amount = sum(line.price_subtotal for line in order.order_line if not line.care_discount_line and (line.price_subtotal or 0.0) > 0)
        max_amount = base_amount * (self.max_percent / 100.0) if base_amount else 0.0
        # compute discount in order currency
        discount_amount = (self.coin_to_use or 0) * (self.coin_value_order or 0)
        if max_amount and discount_amount > max_amount:
            raise ValidationError(_("Coin discount exceeds %s%% of the order.") % (self.max_percent,))

        # set on order then apply
        order.care_coin_redeemed = self.coin_to_use
        order._apply_coin_redemption()
        return {"type": "ir.actions.act_window_close"}
