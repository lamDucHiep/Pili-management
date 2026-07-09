# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    care_points_base_mode = fields.Selection(
        [
            ("revenue", "Revenue"),
            ("margin", "Gross Margin"),
        ],
        string="Point base mode",
        config_parameter="care_customer_dashboard.points_base_mode",
        default="revenue",
    )

    care_points_per_currency = fields.Float(
        string="Points per currency",
        config_parameter="care_customer_dashboard.points_per_currency",
        default=0.001,
    )
    care_point_redeem_rate = fields.Float(
        string="Currency per point",
        config_parameter="care_customer_dashboard.point_redeem_rate",
        default=100.0,
    )
    care_coin_redeem_rate = fields.Float(
        string="Currency per coin",
        config_parameter="care_customer_dashboard.coin_redeem_rate",
        default=100.0,
    )
    care_coin_earn_rate = fields.Float(
        string="Currency per coin earned",
        config_parameter="care_customer_dashboard.coin_earn_rate",
        default=1000.0,
    )
    care_coin_max_percent = fields.Float(
        string="Max coin discount (%)",
        config_parameter="care_customer_dashboard.coin_max_percent",
        default=10.0,
    )
    care_inactive_days = fields.Integer(
        string="Inactive customer days",
        config_parameter="care_customer_dashboard.inactive_days",
        default=90,
    )
    care_post_purchase_days = fields.Integer(
        string="Post-purchase follow-up days",
        config_parameter="care_customer_dashboard.post_purchase_days",
        default=3,
    )
    care_first_purchase_followup_days = fields.Integer(
        string="First purchase follow-up window (days)",
        config_parameter="care_customer_dashboard.first_purchase_followup_days",
        default=2,
    )
    care_winback_days = fields.Integer(
        string="Win-back inactivity days",
        config_parameter="care_customer_dashboard.winback_days",
        default=30,
    )
    care_return_followup_days = fields.Integer(
        string="Return follow-up lookback (days)",
        config_parameter="care_customer_dashboard.return_followup_days",
        default=7,
    )
    care_birthday_reward_points = fields.Integer(
        string="Birthday reward points",
        config_parameter="care_customer_dashboard.birthday_reward_points",
        default=200,
    )
