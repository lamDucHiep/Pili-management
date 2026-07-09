"""Shared base for all mobile API models."""

from odoo import api, models
from odoo.http import request


class MobileBaseAPI(models.AbstractModel):
    _name = "mobile.base.api"
    _description = "Mobile Base API"

    @api.model
    def _current_user(self):
        uid = self.env.context.get("jwt_uid")
        if not uid and request:
            uid = request.httprequest.headers.get("X-Pili-Uid")

        if not uid:
            return self.env["res.users"]
        try:
            user = self.env["res.users"].sudo().browse(int(uid))
        except (ValueError, TypeError):
            return self.env["res.users"]
        return user if user.exists() else self.env["res.users"]

    @api.model
    def _current_partner(self):
        user = self._current_user()
        if not user:
            return self.env["res.partner"]
        partner = user.partner_id
        return partner if partner.exists() else self.env["res.partner"]
