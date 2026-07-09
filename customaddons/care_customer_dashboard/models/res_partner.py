# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    care_customer_type = fields.Selection(
        [
            ("retail", "Retail"),
            ("member", "Member"),
            ("vip", "VIP"),
            ("agent", "Agent / Reseller"),
        ],
        default="retail",
    )
    care_behavior_tag = fields.Selection(
        [
            ("new", "New customer"),
            ("loyal", "Loyal customer"),
            ("inactive", "Inactive customer"),
        ],
        compute="_compute_care_behavior_tag",
        store=False,
    )
    care_segment = fields.Selection(
        [
            ("new", "New customer"),
            ("returning", "Returning customer"),
            ("vip", "VIP customer"),
            ("inactive", "Inactive customer"),
        ],
        compute="_compute_care_segmentation",
        store=True,
    )
    care_recent_orders_90d = fields.Integer(
        compute="_compute_care_segmentation",
        store=True,
    )
    care_high_frequency = fields.Boolean(
        compute="_compute_care_segmentation",
        store=True,
    )
    care_high_value = fields.Boolean(
        compute="_compute_care_segmentation",
        store=True,
    )
    care_churn_risk = fields.Boolean(
        compute="_compute_care_segmentation",
        store=True,
    )
    care_profile_id = fields.Many2one("care.customer.profile", copy=False)
    care_tier_id = fields.Many2one(related="care_profile_id.tier_id", readonly=True, compute_sudo=True)
    care_points = fields.Integer(related="care_profile_id.points", readonly=True, compute_sudo=True)
    care_coin_balance = fields.Integer(related="care_profile_id.coin_balance", readonly=True, compute_sudo=True)
    care_total_orders = fields.Integer(
        compute="_compute_care_purchase_stats",
        store=True,
    )
    care_total_spent = fields.Monetary(
        compute="_compute_care_purchase_stats",
        currency_field="currency_id",
        store=True,
    )
    care_last_purchase_date = fields.Datetime(
        compute="_compute_care_purchase_stats",
        store=True,
    )
    care_frequent_products = fields.Char(compute="_compute_care_frequent_products")
    care_birthdate = fields.Date()
    care_preferred_size = fields.Selection(
        [
            ("xs", "XS"),
            ("s", "S"),
            ("m", "M"),
            ("l", "L"),
            ("xl", "XL"),
            ("xxl", "XXL"),
        ],
        string="Preferred size",
    )
    care_preferred_color = fields.Char(string="Preferred colors")
    care_preferred_season = fields.Selection(
        [
            ("spring", "Spring"),
            ("summer", "Summer"),
            ("autumn", "Autumn"),
            ("winter", "Winter"),
            ("all", "All season"),
        ],
        string="Season preference",
        default="all",
    )
    care_preferred_category_ids = fields.Many2many(
        "product.category",
        "care_partner_product_category_rel",
        "partner_id",
        "category_id",
        string="Preferred categories",
    )
    interaction_ids = fields.One2many("care.customer.interaction", "partner_id")

    def ensure_care_profile(self):
        self.ensure_one()
        if self.care_profile_id:
            return self.care_profile_id
        profile_model = self.env["care.customer.profile"].sudo()
        profile = profile_model.search([("partner_id", "=", self.id)], limit=1, order="id")
        if not profile:
            profile = profile_model.create({"partner_id": self.id})
        self.sudo().care_profile_id = profile.id
        return profile

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for partner in records:
            if partner.customer_rank > 0 and not partner.care_profile_id:
                partner.sudo().ensure_care_profile()
        return records

    @api.depends("care_last_purchase_date", "care_total_orders")
    def _compute_care_behavior_tag(self):
        inactive_days = self._get_inactive_days()
        new_days = 30
        now = fields.Datetime.now()
        for partner in self:
            tag = "new"
            if partner.care_last_purchase_date:
                inactive_cutoff = now - timedelta(days=inactive_days)
                new_cutoff = now - timedelta(days=new_days)
                if partner.care_last_purchase_date <= inactive_cutoff:
                    tag = "inactive"
                elif partner.care_total_orders >= 5 and partner.care_last_purchase_date >= new_cutoff:
                    tag = "loyal"
                else:
                    tag = "new"
            partner.care_behavior_tag = tag

    @api.depends(
        "sale_order_ids.state",
        "sale_order_ids.date_order",
        "pos_order_ids.state",
        "pos_order_ids.date_order",
        "care_total_orders",
        "care_total_spent",
        "care_last_purchase_date",
        "care_customer_type",
        "care_profile_id.tier_id",
    )
    def _compute_care_segmentation(self):
        partners = self.filtered("id")
        for partner in self - partners:
            partner.care_segment = "new"
            partner.care_recent_orders_90d = 0
            partner.care_high_frequency = False
            partner.care_high_value = False
            partner.care_churn_risk = False

        if not partners:
            return

        now = fields.Datetime.now()
        inactive_days = self._get_inactive_days()
        churn_days = self._get_config_int("care_customer_dashboard.churn_risk_days", 60)
        high_freq_threshold = self._get_config_int("care_customer_dashboard.high_frequency_orders", 3)
        high_value_threshold = self._get_config_float("care_customer_dashboard.high_value_spent", 5000.0)
        vip_spent_threshold = self._get_config_float("care_customer_dashboard.vip_spent_threshold", 10000.0)
        recent_cutoff = now - timedelta(days=90)

        partner_ids = partners.ids
        sale_recent = self.env["sale.order"].read_group(
            [
                ("partner_id", "in", partner_ids),
                ("state", "in", ["sale", "done"]),
                ("date_order", ">=", recent_cutoff),
            ],
            ["partner_id", "id:count"],
            ["partner_id"],
        )
        pos_recent = self.env["pos.order"].read_group(
            [
                ("partner_id", "in", partner_ids),
                ("state", "in", ["paid", "done", "invoiced"]),
                ("date_order", ">=", recent_cutoff),
            ],
            ["partner_id", "id:count"],
            ["partner_id"],
        )

        recent_counts = {partner_id: 0 for partner_id in partner_ids}
        for item in sale_recent:
            partner = item.get("partner_id")
            if partner:
                recent_counts[partner[0]] += int(item.get("id_count", 0) or 0)
        for item in pos_recent:
            partner = item.get("partner_id")
            if partner:
                recent_counts[partner[0]] += int(item.get("id_count", 0) or 0)

        for partner in partners:
            recent_orders = recent_counts.get(partner.id, 0)
            total_orders = partner.care_total_orders or 0
            total_spent = partner.care_total_spent or 0.0
            last_purchase = partner.care_last_purchase_date
            is_vip = (
                partner.care_customer_type == "vip"
                or total_spent >= vip_spent_threshold
            )

            segment = "new"
            if is_vip:
                segment = "vip"
            elif last_purchase and last_purchase <= (now - timedelta(days=inactive_days)):
                segment = "inactive"
            elif total_orders >= 2:
                segment = "returning"

            churn_risk = bool(
                total_orders > 0
                and last_purchase
                and (now - timedelta(days=inactive_days)) < last_purchase <= (now - timedelta(days=churn_days))
            )

            partner.care_segment = segment
            partner.care_recent_orders_90d = recent_orders
            partner.care_high_frequency = recent_orders >= high_freq_threshold
            partner.care_high_value = total_spent >= high_value_threshold
            partner.care_churn_risk = churn_risk

    @api.depends(
        "sale_order_ids.state",
        "sale_order_ids.amount_total",
        "sale_order_ids.date_order",
        "pos_order_ids.state",
        "pos_order_ids.amount_total",
        "pos_order_ids.date_order",
    )
    def _compute_care_purchase_stats(self):
        partners = self.filtered("id")
        if not partners:
            return

        partner_ids = partners.ids
        sale_data = self.env["sale.order"].read_group(
            [
                ("partner_id", "in", partner_ids),
                ("state", "in", ["sale", "done"]),
            ],
            ["amount_total:sum", "date_order:max", "partner_id", "id:count"],
            ["partner_id"],
        )
        sale_by_partner = {
            item["partner_id"][0]: item for item in sale_data if item.get("partner_id")
        }

        pos_data = self.env["pos.order"].read_group(
            [
                ("partner_id", "in", partner_ids),
                ("state", "in", ["paid", "done", "invoiced"]),
            ],
            ["amount_total:sum", "date_order:max", "partner_id", "id:count"],
            ["partner_id"],
        )
        pos_by_partner = {
            item["partner_id"][0]: item for item in pos_data if item.get("partner_id")
        }

        for partner in partners:
            sale = sale_by_partner.get(partner.id, {})
            pos = pos_by_partner.get(partner.id, {})
            sale_total = sale.get("amount_total", 0.0) or 0.0
            pos_total = pos.get("amount_total", 0.0) or 0.0
            partner.care_total_spent = sale_total + pos_total
            partner.care_total_orders = int(sale.get("id_count", 0) or 0) + int(
                pos.get("id_count", 0) or 0
            )

            sale_date = sale.get("date_order")
            pos_date = pos.get("date_order")
            partner.care_last_purchase_date = max(
                [date for date in [sale_date, pos_date] if date] or [False]
            )

            if partner.care_profile_id:
                partner.care_profile_id.last_purchase_date = partner.care_last_purchase_date

    def _compute_care_frequent_products(self):
        for partner in self:
            partner.care_frequent_products = ""

        partner_ids = self.filtered("id").ids
        if not partner_ids:
            return

        totals = {}

        sale_lines = self.env["sale.order.line"].read_group(
            [
                ("order_id.partner_id", "in", partner_ids),
                ("order_id.state", "in", ["sale", "done"]),
            ],
            ["product_id", "product_uom_qty:sum", "order_id"],
            ["order_id", "product_id"],
        )
        sale_order_ids = [item["order_id"][0] for item in sale_lines if item.get("order_id")]
        sale_partner_by_order = {
            order.id: order.partner_id.id
            for order in self.env["sale.order"].browse(sale_order_ids)
            if order.partner_id
        }

        for item in sale_lines:
            order = item.get("order_id")
            product = item.get("product_id")
            if not order or not product:
                continue
            partner_id = sale_partner_by_order.get(order[0])
            if not partner_id:
                continue
            totals.setdefault(partner_id, {})
            totals[partner_id][product[0]] = totals[partner_id].get(product[0], 0.0) + (
                item.get("product_uom_qty", 0.0) or 0.0
            )

        pos_lines = self.env["pos.order.line"].read_group(
            [
                ("order_id.partner_id", "in", partner_ids),
                ("order_id.state", "in", ["paid", "done", "invoiced"]),
            ],
            ["product_id", "qty:sum", "order_id"],
            ["order_id", "product_id"],
        )
        pos_order_ids = [item["order_id"][0] for item in pos_lines if item.get("order_id")]
        pos_partner_by_order = {
            order.id: order.partner_id.id
            for order in self.env["pos.order"].browse(pos_order_ids)
            if order.partner_id
        }

        for item in pos_lines:
            order = item.get("order_id")
            product = item.get("product_id")
            if not order or not product:
                continue
            partner_id = pos_partner_by_order.get(order[0])
            if not partner_id:
                continue
            totals.setdefault(partner_id, {})
            totals[partner_id][product[0]] = totals[partner_id].get(product[0], 0.0) + (
                item.get("qty", 0.0) or 0.0
            )

        for partner in self:
            product_stats = totals.get(partner.id, {})
            if not product_stats:
                continue
            top_product_ids = sorted(
                product_stats.items(), key=lambda item: item[1], reverse=True
            )[:5]
            product_ids = [item[0] for item in top_product_ids]
            product_names = self.env["product.product"].browse(product_ids).mapped("display_name")
            partner.care_frequent_products = ", ".join(product_names)

    def _get_inactive_days(self):
        param = self.env["ir.config_parameter"].sudo().get_param(
            "care_customer_dashboard.inactive_days"
        )
        try:
            return int(param) if param else 90
        except (TypeError, ValueError):
            return 90

    def _get_config_int(self, key, default):
        value = self.env["ir.config_parameter"].sudo().get_param(key)
        try:
            return int(value) if value else default
        except (TypeError, ValueError):
            return default

    def _get_config_float(self, key, default):
        value = self.env["ir.config_parameter"].sudo().get_param(key)
        try:
            return float(value) if value else default
        except (TypeError, ValueError):
            return default

    def get_care_customer_type_label(self):
        self.ensure_one()
        labels = dict(self._fields["care_customer_type"].selection)
        return labels.get(self.care_customer_type, self.care_customer_type or "Unknown")
