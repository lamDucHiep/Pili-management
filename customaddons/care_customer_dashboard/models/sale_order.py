# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    care_profile_id = fields.Many2one(related="partner_id.care_profile_id", readonly=True)
    care_coin_balance = fields.Integer(related="care_profile_id.coin_balance", readonly=True)
    care_loyalty_points_earned = fields.Integer(copy=False)
    care_loyalty_points_redeemed = fields.Integer(copy=False)
    care_coin_earned = fields.Integer(copy=False)
    care_coin_redeemed = fields.Integer(copy=False)
    care_discount_amount = fields.Monetary(compute="_compute_care_discount_amount")

    @api.onchange("care_loyalty_points_redeemed")
    def _onchange_care_loyalty_points_redeemed(self):
        if self.care_loyalty_points_redeemed < 0:
            self.care_loyalty_points_redeemed = 0
            return
        self._apply_points_redemption()

    @api.onchange("care_coin_redeemed")
    def _onchange_care_coin_redeemed(self):
        if self.care_coin_redeemed < 0:
            self.care_coin_redeemed = 0
            return
        self._apply_coin_redemption()

    def _compute_care_discount_amount(self):
        for order in self:
            order.care_discount_amount = sum(
                line.price_subtotal for line in order.order_line if line.care_discount_line
            ) * -1

    def action_confirm(self):
        for order in self:
            order._apply_points_redemption()
            order._apply_coin_redemption()
            order._validate_coupon_program_customer_type()
        res = super().action_confirm()
        self._award_loyalty_points()
        self._consume_points_if_needed()
        self._award_coins()
        self._consume_coins_if_needed()
        return res

    def action_cancel(self):
        res = super().action_cancel()
        self._revert_care_rewards()
        return res

    def _revert_care_rewards(self):
        for order in self:
            if not order.partner_id:
                continue
            profile = order.partner_id.ensure_care_profile()
            
            # Revert earned points
            if order.care_loyalty_points_earned > 0:
                profile.apply_point_transaction(
                    amount=order.care_loyalty_points_earned,
                    tx_type="redeem",
                    note=_("Revert points earned on cancelled order %s") % order.name,
                    order=order,
                    force=True,
                )
                order.care_loyalty_points_earned = 0

            # Refund redeemed/spent points
            if order.care_loyalty_points_redeemed > 0:
                profile.apply_point_transaction(
                    amount=order.care_loyalty_points_redeemed,
                    tx_type="earn",
                    note=_("Refund points redeemed on cancelled order %s") % order.name,
                    order=order,
                )
                order.care_loyalty_points_redeemed = 0

            # Revert earned coins
            if order.care_coin_earned > 0:
                profile.apply_coin_transaction(
                    amount=order.care_coin_earned,
                    tx_type="spend",
                    note=_("Revert coins earned on cancelled order %s") % order.name,
                    force=True,
                )
                order.care_coin_earned = 0

            # Refund redeemed/spent coins
            if order.care_coin_redeemed > 0:
                profile.apply_coin_transaction(
                    amount=order.care_coin_redeemed,
                    tx_type="earn",
                    note=_("Refund coins redeemed on cancelled order %s") % order.name,
                )
                order.care_coin_redeemed = 0

    def _validate_coupon_program_customer_type(self):
        self.ensure_one()
        if not self.partner_id or "coupon_point_ids" not in self._fields:
            return True

        program_ids = self.coupon_point_ids.mapped("coupon_id.program_id")
        invalid_programs = program_ids.filtered(
            lambda program: hasattr(program, "care_is_partner_allowed")
            and not program.care_is_partner_allowed(self.partner_id)
        )
        if invalid_programs:
            customer_type = self.partner_id.get_care_customer_type_label()
            names = ", ".join(invalid_programs.mapped("display_name"))
            raise ValidationError(
                _(
                    "Customer type '%(customer_type)s' is not eligible for these loyalty programs: %(programs)s"
                )
                % {
                    "customer_type": customer_type,
                    "programs": names,
                }
            )
        return True

    def _cleanup_care_discount_lines(self):
        for order in self:
            discount_lines = order.order_line.filtered("care_discount_line")
            if discount_lines:
                discount_lines.unlink()

    def _get_care_discount_product(self):
        product = self.env.ref("care_customer_dashboard.product_care_discount", raise_if_not_found=False)
        if product:
            return product
        product = self.env["product.product"].search([
            ("default_code", "=", "CARE_DISCOUNT")
        ], limit=1)
        if not product:
            product = self.env["product.product"].create({
                "name": "Care Discount",
                "default_code": "CARE_DISCOUNT",
                "type": "service",
                "list_price": 0.0,
            })
        return product

    def _create_discount_line(self, amount, label, reward_type="points"):
        if amount <= 0:
            return False
        product = self._get_care_discount_product()
        vals = {
            "product_id": product.id,
            "name": label,
            "product_uom_qty": 1,
            "price_unit": -abs(amount),
            "care_discount_line": True,
            "care_reward_type": reward_type,
        }
        # If order is persisted (has id) create the line directly, otherwise append to one2many
        # so onchange/session can work without requiring order_id.
        self.ensure_one()
        if self.id:
            vals.update({"order_id": self.id})
            return self.env["sale.order.line"].create(vals)
        else:
            # create an in-memory sale.order.line record and append to one2many
            new_line = self.env["sale.order.line"].new(vals)
            # append to existing one2many in cache
            self.order_line = self.order_line | new_line
            return new_line

    def _get_care_base_amount(self):
        self.ensure_one()
        return sum(
            line.price_subtotal
            for line in self.order_line
            if not line.care_discount_line and (line.price_subtotal or 0.0) > 0
        )

    def _apply_points_redemption(self):
        for order in self:
            point_lines = order.order_line.filtered(
                lambda line: line.care_discount_line and line.care_reward_type == "points"
            )
            if point_lines:
                point_lines.unlink()
            points = order.care_loyalty_points_redeemed or 0
            if points <= 0:
                continue
            if not order.partner_id:
                continue
            profile = order.partner_id.ensure_care_profile()
            if profile.points < points:
                raise ValidationError(_("Not enough loyalty points."))

            rate = order._get_redeem_rate()
            amount = points * rate
            if amount <= 0:
                continue
            order._create_discount_line(
                amount=amount,
                label=_("Points redemption"),
                reward_type="points",
            )

    def _apply_coin_redemption(self):
        for order in self:
            coin_lines = order.order_line.filtered(
                lambda line: line.care_discount_line and line.care_reward_type == "coin"
            )
            if coin_lines:
                coin_lines.unlink()
            coins = order.care_coin_redeemed or 0
            if coins <= 0:
                continue
            if not order.partner_id:
                continue
            profile = order.partner_id.ensure_care_profile()
            if profile.coin_balance < coins:
                raise ValidationError(_("Not enough coin balance."))

            rate = order._get_coin_redeem_rate()
            max_percent = order._get_coin_max_percent()
            base_amount = order._get_care_base_amount()
            max_amount = base_amount * (max_percent / 100.0)
            amount = coins * rate
            if max_amount > 0 and amount > max_amount:
                max_coins = int(max_amount // rate) if rate else 0
                raise ValidationError(
                    _("Coin discount exceeds %s%% of the order. Max coins: %s")
                    % (max_percent, max_coins)
                )
            if amount <= 0:
                continue
            order._create_discount_line(
                amount=amount,
                label=_("Coin redemption"),
                reward_type="coin",
            )

    def _award_loyalty_points(self):
        points_rate = self._get_points_rate()
        base_mode = self._get_points_base_mode()
        for order in self:
            if order.state not in ["sale", "done"]:
                continue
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
                note=_("Order %s") % order.name,
                order=order,
            )
            order.care_loyalty_points_earned = points
            profile.last_purchase_date = order.date_order
        return True

    def _consume_points_if_needed(self):
        for order in self:
            if order.care_loyalty_points_redeemed:
                profile = order.partner_id.ensure_care_profile()
                profile.apply_point_transaction(
                    amount=order.care_loyalty_points_redeemed,
                    tx_type="redeem",
                    note=_("Redeem on order %s") % order.name,
                    order=order,
                )

    def _award_coins(self):
        earn_rate = self._get_coin_earn_rate()
        for order in self:
            if order.state not in ["sale", "done"]:
                continue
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
                note=_("Order %s") % order.name,
            )
            order.care_coin_earned = coins
        return True

    def _consume_coins_if_needed(self):
        for order in self:
            if order.care_coin_redeemed:
                profile = order.partner_id.ensure_care_profile()
                profile.apply_coin_transaction(
                    amount=order.care_coin_redeemed,
                    tx_type="spend",
                    note=_("Redeem on order %s") % order.name,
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
        for line in self.order_line.filtered(lambda l: not l.care_discount_line):
            qty = line.product_uom_qty or 0.0
            unit_cost = line.product_id.standard_price or 0.0
            margin += (line.price_subtotal or 0.0) - (unit_cost * qty)
        return max(margin, 0.0)

    def _get_redeem_rate(self):
        param = self.env["ir.config_parameter"].sudo().get_param(
            "care_customer_dashboard.point_redeem_rate"
        )
        try:
            rate = float(param) if param else 100.0
        except (TypeError, ValueError):
            rate = 100.0
        return rate

    def _get_coin_redeem_rate(self):
        param = self.env["ir.config_parameter"].sudo().get_param(
            "care_customer_dashboard.coin_redeem_rate"
        )
        try:
            rate = float(param) if param else 100.0
        except (TypeError, ValueError):
            rate = 100.0
        return rate

    def _get_coin_earn_rate(self):
        param = self.env["ir.config_parameter"].sudo().get_param(
            "care_customer_dashboard.coin_earn_rate"
        )
        try:
            rate = float(param) if param else 1000.0
        except (TypeError, ValueError):
            rate = 1000.0
        return rate

    def _get_coin_max_percent(self):
        param = self.env["ir.config_parameter"].sudo().get_param(
            "care_customer_dashboard.coin_max_percent"
        )
        try:
            rate = float(param) if param else 10.0
        except (TypeError, ValueError):
            rate = 10.0
        return rate
