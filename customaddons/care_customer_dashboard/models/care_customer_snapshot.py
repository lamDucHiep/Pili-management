# -*- coding: utf-8 -*-
from odoo import api, fields, models


class CareCustomerLoyaltySnapshot(models.Model):
    _name = "care.customer.loyalty.snapshot"
    _description = "Customer Loyalty Snapshot"
    _order = "snapshot_date desc, id desc"

    profile_id = fields.Many2one("care.customer.profile", required=True, ondelete="cascade")
    partner_id = fields.Many2one(related="profile_id.partner_id", store=True, readonly=True)
    tier_id = fields.Many2one(related="profile_id.tier_id", store=True, readonly=True)
    points = fields.Integer(related="profile_id.points", store=True, readonly=True)
    coin_balance = fields.Integer(related="profile_id.coin_balance", store=True, readonly=True)
    lifetime_spent = fields.Monetary(related="profile_id.lifetime_spent", store=True, readonly=True)
    currency_id = fields.Many2one(related="profile_id.currency_id", store=True, readonly=True)
    snapshot_date = fields.Date(default=fields.Date.context_today, required=True)

    @api.model
    def create_daily_snapshots(self):
        today = fields.Date.context_today(self)
        profiles = self.env["care.customer.profile"].search([])
        existing = self.search([("snapshot_date", "=", today)])
        existing_profile_ids = set(existing.mapped("profile_id").ids)
        to_create = []
        for profile in profiles:
            if profile.id in existing_profile_ids:
                continue
            to_create.append({
                "profile_id": profile.id,
                "snapshot_date": today,
            })
        if to_create:
            self.create(to_create)
        return True
