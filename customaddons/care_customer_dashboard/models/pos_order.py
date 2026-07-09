# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PosOrder(models.Model):
    _inherit = "pos.order"

    care_loyalty_points_earned = fields.Integer(copy=False)
    care_loyalty_points_redeemed = fields.Integer(copy=False)
    care_coin_earned = fields.Integer(copy=False)
    care_coin_redeemed = fields.Integer(copy=False)

    @api.model
    def _order_fields(self, ui_order):
        res = super()._order_fields(ui_order)
        res.update({
            "care_loyalty_points_redeemed": ui_order.get("care_loyalty_points_redeemed", 0),
            "care_coin_redeemed": ui_order.get("care_coin_redeemed", 0),
        })
        return res

    @api.model
    def create_from_ui(self, orders, draft=False):
        order_refs = super().create_from_ui(orders, draft=draft)
        order_ids = [
            ref.get("id") if isinstance(ref, dict) else ref for ref in order_refs
        ]
        created = self.browse(order_ids)
        created._award_loyalty_points()
        created._consume_points_if_needed()
        created._award_coins()
        created._consume_coins_if_needed()
        return order_refs

    def _award_loyalty_points(self):
        points_rate = self._get_points_rate()
        base_mode = self._get_points_base_mode()
        for order in self:
            if order.care_loyalty_points_earned:
                continue
            if not order.partner_id:
                continue
            profile = order.partner_id.ensure_care_profile()
            multiplier = profile.tier_id.point_multiplier if profile.tier_id else 1.0
            base_amount = order._get_points_base_amount(base_mode)
            points = int(base_amount * points_rate * multiplier)
            if points <= 0:
                order.care_loyalty_points_earned = 0
                continue
            profile.apply_point_transaction(
                amount=points,
                tx_type="earn",
                note=f"POS {order.name}",
                pos_order=order,
            )
            order.care_loyalty_points_earned = points
            profile.last_purchase_date = order.date_order
        return True

    def _consume_points_if_needed(self):
        for order in self:
            if order.care_loyalty_points_redeemed and order.partner_id:
                profile = order.partner_id.ensure_care_profile()
                profile.apply_point_transaction(
                    amount=order.care_loyalty_points_redeemed,
                    tx_type="redeem",
                    note=f"POS redeem {order.name}",
                    pos_order=order,
                )

    def _award_coins(self):
        earn_rate = self._get_coin_earn_rate()
        for order in self:
            if order.care_coin_earned:
                continue
            if not order.partner_id:
                continue
            if earn_rate <= 0:
                order.care_coin_earned = 0
                continue
            profile = order.partner_id.ensure_care_profile()
            coins = int((order.amount_total or 0.0) / earn_rate)
            if coins <= 0:
                order.care_coin_earned = 0
                continue
            profile.apply_coin_transaction(
                amount=coins,
                tx_type="earn",
                note=f"POS {order.name}",
            )
            order.care_coin_earned = coins
        return True

    def _consume_coins_if_needed(self):
        for order in self:
            if order.care_coin_redeemed and order.partner_id:
                profile = order.partner_id.ensure_care_profile()
                profile.apply_coin_transaction(
                    amount=order.care_coin_redeemed,
                    tx_type="spend",
                    note=f"POS redeem {order.name}",
                )

    def _get_points_rate(self):
        param = self.env["ir.config_parameter"].sudo().get_param(
            "care_customer_dashboard.points_per_currency"
        )
        try:
            rate = float(param) if param else 0.001
        except (TypeError, ValueError):
            rate = 0.001
        return rate

    def _get_points_base_mode(self):
        mode = self.env["ir.config_parameter"].sudo().get_param(
            "care_customer_dashboard.points_base_mode"
        )
        return mode if mode in ["revenue", "margin"] else "revenue"

    def _get_points_base_amount(self, base_mode):
        self.ensure_one()
        if base_mode != "margin":
            return max(self.amount_total or 0.0, 0.0)
        margin = 0.0
        for line in self.lines:
            qty = line.qty or 0.0
            unit_cost = line.product_id.standard_price or 0.0
            margin += (line.price_subtotal or 0.0) - (unit_cost * qty)
        return max(margin, 0.0)

    def _get_coin_earn_rate(self):
        param = self.env["ir.config_parameter"].sudo().get_param(
            "care_customer_dashboard.coin_earn_rate"
        )
        try:
            rate = float(param) if param else 1000.0
        except (TypeError, ValueError):
            rate = 1000.0
        return rate
