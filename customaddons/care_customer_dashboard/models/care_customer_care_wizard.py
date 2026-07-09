# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import ValidationError


class CareCustomerCareWizard(models.TransientModel):
    _name = "care.customer.care.wizard"
    _description = "Customer Care Action Wizard"

    profile_id = fields.Many2one("care.customer.profile", required=True, ondelete="cascade")
    partner_id = fields.Many2one(related="profile_id.partner_id", readonly=True)
    tier_id = fields.Many2one(related="profile_id.tier_id", readonly=True)
    action_type = fields.Selection(
        [
            ("followup", "Follow-up"),
            ("upsell", "Upsell"),
            ("thankyou", "Thank you"),
            ("winback", "Win-back"),
        ],
        default="followup",
        required=True,
    )
    schedule_date = fields.Date()
    note = fields.Text()
    create_interaction = fields.Boolean(default=True)
    create_activity = fields.Boolean(default=True)
    award_points = fields.Boolean(default=False)
    award_points_amount = fields.Integer(default=0)

    def action_confirm(self):
        self.ensure_one()
        if self.award_points and self.award_points_amount <= 0:
            raise ValidationError("Points must be greater than zero.")

        if self.create_interaction:
            self.env["care.customer.interaction"].create({
                "partner_id": self.partner_id.id,
                "channel": "call",
                "summary": self._build_interaction_summary(),
                "note": self.note or "",
                "next_action_date": self.schedule_date,
            })

        if self.create_activity:
            activity_type = self.env["mail.activity.type"].search([], limit=1)
            if activity_type:
                self.env["mail.activity"].create({
                    "res_model_id": self.env["ir.model"]._get_id("res.partner"),
                    "res_id": self.partner_id.id,
                    "activity_type_id": activity_type.id,
                    "summary": self._build_activity_summary(),
                    "note": self.note or "",
                    "date_deadline": self.schedule_date,
                    "user_id": self.env.user.id,
                })

        if self.award_points:
            self.profile_id.apply_point_transaction(
                amount=self.award_points_amount,
                tx_type="earn",
                note=self._build_points_note(),
            )

        return {"type": "ir.actions.act_window_close"}

    def _build_interaction_summary(self):
        label = dict(self._fields["action_type"].selection).get(self.action_type)
        return f"Care action: {label}" if label else "Care action"

    def _build_activity_summary(self):
        label = dict(self._fields["action_type"].selection).get(self.action_type)
        return f"Care follow-up: {label}" if label else "Care follow-up"

    def _build_points_note(self):
        label = dict(self._fields["action_type"].selection).get(self.action_type)
        return f"Care reward points ({label})" if label else "Care reward points"
