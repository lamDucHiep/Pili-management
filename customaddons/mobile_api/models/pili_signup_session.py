
import hashlib
import hmac
import secrets

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PiliSignupSession(models.Model):
    _name = "pili.signup.session"
    _description = "Pili Signup OTP Session"
    _rec_name = "token"
    _order = "create_date desc"

    token = fields.Char(string="Session Token", required=True, index=True, copy=False)
    display_name = fields.Char(string="Name", required=True)
    email = fields.Char(string="Email", required=True, index=True)
    phone = fields.Char(string="Phone")
    password = fields.Char(string="Temp Password", help="Cleared after verify")
    otp_hash = fields.Char(string="OTP Hash", required=True)
    attempts_remaining = fields.Integer(
        string="Attempts Remaining", default=5
    )
    expires_at = fields.Datetime(string="Expires At", required=True)
    consumed = fields.Boolean(string="Consumed", default=False)

    @api.constrains("token")
    def _check_token_unique(self):
        for rec in self:
            if self.search_count([("id", "!=", rec.id), ("token", "=", rec.token)]):
                raise ValidationError(_("Session token must be unique."))

    @api.model
    def _get_secret(self):
        param = self.env["ir.config_parameter"].sudo().get_param(
            "pili_mobile.signup_secret",
        )
        if not param:
            param = secrets.token_hex(32)
            self.env["ir.config_parameter"].sudo().set_param(
                "pili_mobile.signup_secret", param,
            )
        return param

    @api.model
    def _hash_otp(self, token, otp):
        secret = self._get_secret()
        return hmac.new(
            secret.encode(), f"{token}:{otp}".encode(), hashlib.sha256,
        ).hexdigest()

    @api.model
    def _generate_otp(self):
        return f"{secrets.randbelow(1000000):06d}"

    @api.model
    def _generate_token(self):
        return secrets.token_urlsafe(32)

    @api.model
    def create_session(self, name, email, phone, password, ttl_seconds=600):
        token = self._generate_token()
        otp = self._generate_otp()
        self.create(
            {
                "token": token,
                "display_name": name,
                "email": email,
                "phone": phone or "",
                "password": password,
                "otp_hash": self._hash_otp(token, otp),
                "attempts_remaining": 5,
                "expires_at": fields.Datetime.add(
                    fields.Datetime.now(), seconds=ttl_seconds,
                ),
                "consumed": False,
            },
        )
        return token, otp

    @api.model
    def verify_otp(self, token, otp):
        session = self.search([("token", "=", token), ("consumed", "=", False)], limit=1)
        if not session:
            return {"valid": False, "error": "invalid_token"}
        if fields.Datetime.now() > session.expires_at:
            session.unlink()
            return {"valid": False, "error": "expired"}
        if session.attempts_remaining <= 0:
            session.unlink()
            return {"valid": False, "error": "max_attempts"}
        expected = self._hash_otp(token, otp)
        if not hmac.compare_digest(expected, session.otp_hash):
            session.attempts_remaining -= 1
            session.flush()
            return {
                "valid": False,
                "error": "wrong_otp",
                "attempts_remaining": session.attempts_remaining,
            }
        data = {
            "name": session.display_name,
            "email": session.email,
            "phone": session.phone,
            "password": session.password,
        }
        session.write({"consumed": True, "password": False})
        session.unlink()
        return {"valid": True, "data": data}

    @api.model
    def _cron_cleanup_expired(self):
        expired = self.search(
            [
                ("expires_at", "<", fields.Datetime.now()),
                ("consumed", "=", False),
            ],
        )
        expired.unlink()
