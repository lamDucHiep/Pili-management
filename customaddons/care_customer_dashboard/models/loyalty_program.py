# -*- coding: utf-8 -*-
from odoo import fields, models


class LoyaltyProgram(models.Model):
    _inherit = "loyalty.program"

    program_type = fields.Selection(
        selection_add=[
            ("ewallet", "E-Wallet"),
            ("gift_card", "Gift Card"),
            ("loyalty", "Loyalty"),
            ("promotion", "Promotion"),
            ("promo_code", "Promo Code"),
            ("buy_x_get_y", "Buy X Get Y"),
            ("next_order_coupons", "Next Order Coupon"),
            ("coupons", "Coupons"),
        ]
    )
    care_allow_retail = fields.Boolean(string="Allow Retail", default=True)
    care_allow_member = fields.Boolean(string="Allow Member", default=True)
    care_allow_vip = fields.Boolean(string="Allow VIP", default=True)
    care_allow_agent = fields.Boolean(string="Allow Agent / Reseller", default=True)

    def care_is_partner_allowed(self, partner):
        self.ensure_one()
        if not partner:
            return True
        customer_type = partner.care_customer_type or "retail"
        mapping = {
            "retail": self.care_allow_retail,
            "member": self.care_allow_member,
            "vip": self.care_allow_vip,
            "agent": self.care_allow_agent,
        }
        return bool(mapping.get(customer_type, True))
