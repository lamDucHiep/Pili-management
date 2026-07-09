# -*- coding: utf-8 -*-
import json

from odoo import fields, models
from odoo.exceptions import ValidationError


class CareCustomerEventWizard(models.TransientModel):
    _name = "care.customer.event.wizard"
    _description = "Care Customer Event Wizard"

    profile_id = fields.Many2one("care.customer.profile", ondelete="cascade")
    partner_id = fields.Many2one(related="profile_id.partner_id", readonly=True)
    json_payload = fields.Text(
        string="Event JSON",
        default='{"event":"product_click","event_group":"interest","product_id":1,"url":"/product/sku-1","meta":{"utm":"demo"}}',
    )

    def action_apply_json(self):
        self.ensure_one()
        payload = self._parse_json(self.json_payload)

        if isinstance(payload, dict):
            payloads = [payload]
        elif isinstance(payload, list):
            payloads = payload
        else:
            raise ValidationError("JSON must be an object or array.")

        event_model = self.env["care.customer.event"]
        for item in payloads:
            if not isinstance(item, dict):
                raise ValidationError("Each event must be an object.")
            event_model.create_from_payload(item, profile=self.profile_id)

        return {"type": "ir.actions.act_window_close"}

    def _parse_json(self, raw_payload):
        try:
            return json.loads(raw_payload or "{}")
        except Exception as exc:
            raise ValidationError("Invalid JSON payload.") from exc
