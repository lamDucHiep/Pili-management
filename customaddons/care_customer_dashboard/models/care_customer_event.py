# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class CareCustomerEvent(models.Model):
    _name = "care.customer.event"
    _description = "Care Customer Event"
    _order = "event_time desc, id desc"

    name = fields.Char()
    profile_id = fields.Many2one("care.customer.profile", ondelete="cascade")
    partner_id = fields.Many2one("res.partner", ondelete="set null")
    event_time = fields.Datetime(default=fields.Datetime.now)
    event_type = fields.Char()
    event_group = fields.Selection(
        [
            ("view", "View"),
            ("click", "Click"),
            ("interest", "Interest"),
            ("intent", "Intent"),
            ("purchase", "Purchase"),
            ("other", "Other"),
        ],
        default="other",
    )
    product_id = fields.Many2one("product.product", ondelete="set null")
    url = fields.Char()
    referrer = fields.Char()
    source = fields.Char()
    session_id = fields.Char()
    interest_score = fields.Float()
    meta_json = fields.Text()
    raw_payload = fields.Text()

    @api.model
    def create_from_payload(self, payload, profile=None):
        if not isinstance(payload, dict):
            raise ValidationError("Payload must be an object.")

        partner = None
        if profile:
            partner = profile.partner_id

        email = payload.get("email")
        if email and not partner:
            partner = self.env["res.partner"].search([("email", "=", email)], limit=1)
            if partner and not profile:
                profile = partner.care_profile_id or partner.ensure_care_profile()

        product = None
        product_id = payload.get("product_id")
        if product_id:
            try:
                product = self.env["product.product"].browse(int(product_id))
                if not product.exists():
                    product = None
            except (TypeError, ValueError):
                product = None

        meta = payload.get("meta") or payload.get("properties") or {}
        meta_json = json.dumps(meta, ensure_ascii=True) if isinstance(meta, (dict, list)) else str(meta)
        event_type = payload.get("event") or payload.get("event_type") or "unknown"
        event_group = payload.get("event_group") or self._map_event_group(event_type)

        vals = {
            "name": payload.get("name") or event_type,
            "profile_id": profile.id if profile else False,
            "partner_id": partner.id if partner else False,
            "event_time": payload.get("event_time") or payload.get("ts") or fields.Datetime.now(),
            "event_type": event_type,
            "event_group": event_group,
            "product_id": product.id if product else False,
            "url": payload.get("url"),
            "referrer": payload.get("referrer"),
            "source": payload.get("source"),
            "session_id": payload.get("session_id"),
            "interest_score": payload.get("interest_score") or 0,
            "meta_json": meta_json,
            "raw_payload": json.dumps(payload, ensure_ascii=True),
        }
        return self.create(vals)

    def _map_event_group(self, event_type):
        if not event_type:
            return "other"
        normalized = str(event_type).lower()
        if "view" in normalized:
            return "view"
        if "click" in normalized:
            return "click"
        if "cart" in normalized or "intent" in normalized:
            return "intent"
        if "purchase" in normalized or "order" in normalized:
            return "purchase"
        if "interest" in normalized:
            return "interest"
        return "other"
