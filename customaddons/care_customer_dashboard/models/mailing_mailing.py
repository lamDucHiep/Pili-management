# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class MailingMailing(models.Model):
    _inherit = "mailing.mailing"

    care_is_template = fields.Boolean(default=False, copy=False)
    care_template_category = fields.Selection(
        [
            ("event", "Event"),
            ("loyalty", "Loyalty"),
            ("promo_code", "Promo code"),
            ("product_intro", "Product intro"),
            ("apology", "Apology"),
            ("notification", "Notification"),
            ("general", "General"),
        ],
        default="general",
        copy=False,
    )

    @api.model
    def action_care_use_template(self, template_id):
        template = self.browse(template_id)
        if not template.exists() or not template.care_is_template:
            raise UserError(_("Template not found."))
        new_mailing = template.copy({
            "name": _("Copy of %s") % (template.name or "Template"),
            "state": "draft",
            "care_is_template": False,
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("Email Marketing"),
            "res_model": "mailing.mailing",
            "res_id": new_mailing.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
        }
