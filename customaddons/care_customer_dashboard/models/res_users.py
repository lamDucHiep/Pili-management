# -*- coding: utf-8 -*-
from odoo import api, models
from odoo.exceptions import UserError
from odoo.http import request


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.model
    def care_get_dashboard_language(self):
        return [self.env.user.lang or "en_US"]

    @api.model
    def care_set_dashboard_language(self, lang_code):
        supported = {"vi_VN", "en_US"}
        target = lang_code if lang_code in supported else "en_US"

        language = self.env["res.lang"].sudo().with_context(active_test=False).search([
            ("code", "=", target),
        ], limit=1)
        if not language:
            raise UserError("Language is not installed or inactive.")
        if not language.active:
            language.sudo().write({"active": True})

        self.env.user.sudo().write({"lang": target})
        if request and getattr(request, "session", None):
            request.update_context(lang=target)
            session_context = dict(request.session.context or {})
            session_context["lang"] = target
            request.session.context = session_context
            if hasattr(request.session, "lang"):
                request.session.lang = target
        return True
