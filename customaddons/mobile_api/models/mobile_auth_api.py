
import contextlib
import re

from odoo import api, models
from odoo.exceptions import ValidationError

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class MobileAuthAPI(models.AbstractModel):
    _name = "mobile.auth.api"
    _description = "Mobile Auth API"
    _inherit = "mobile.base.api"

    @api.model
    def _available_partner_fields(self):
        partner = self.env["res.partner"]
        all_fields = partner.fields_get()
        wanted = [
            "id",
            "name",
            "email",
            "phone",
            "street",
            "street2",
            "state_id",
            "full_address",
            "care_points",
            "care_coin_balance",
            "care_tier_id",
        ]
        return [f for f in wanted if f in all_fields]

    @api.model
    def get_profile(self):
        user = self._current_user()
        if not user:
            return {"success": False, "error": "not_authenticated"}
        partner = user.partner_id
        result = {
            "userId": user.id,
            "name": user.name or "",
            "email": user.email or user.login or "",
            "phone": "",
            "address": "",
            "street": "",
            "ward": "",
            "district": "",
            "province": "",
            "partnerId": partner.id if partner else False,
            "points": 0,
            "coinBalance": 0,
            "tier": "",
        }
        if partner and partner.exists():
            fields_to_read = self._available_partner_fields()
            data = partner.sudo().read(fields_to_read)[0]
            result["phone"] = data.get("phone", "") or ""
            result["street"] = data.get("street", "") or ""
            state = data.get("state_id")
            if state and isinstance(state, (list, tuple)):
                address_api = self.env["mobile.address.api"]
                canonical = address_api._canonical_vn_state(state[0])
                if canonical and canonical.exists():
                    result["province"] = address_api._display_vn_state_name(canonical.name)
                    result["province_id"] = canonical.id
                else:
                    result["province"] = state[1] or ""
                    result["province_id"] = state[0]
            full_addr = data.get("full_address", "") or ""
            result["address"] = full_addr
            if full_addr:
                parts = [p.strip() for p in full_addr.split(",") if p.strip()]
                if len(parts) >= 4:
                    # street, ward, district, province
                    result["ward"] = parts[-3]
                    result["district"] = parts[-2]
                    result["province"] = parts[-1]
                elif len(parts) == 3:
                    # street, district, province (no ward)
                    result["district"] = parts[-2]
                    result["province"] = parts[-1]
                elif len(parts) == 2:
                    result["province"] = parts[-1]
            result["points"] = data.get("care_points", 0) or 0
            result["coinBalance"] = data.get("care_coin_balance", 0) or 0
            tier = data.get("care_tier_id")
            if tier and isinstance(tier, (list, tuple)):
                result["tier"] = tier[1] or ""
        return {"success": True, "data": result}

    @api.model
    def _apply_location_to_partner_vals(self, vals, kwargs, fallback_street=""):
        province_id = kwargs.get("province_id")
        if not province_id:
            if kwargs.get("full_address"):
                vals["full_address"] = kwargs["full_address"]
            return vals
        address_api = self.env["mobile.address.api"]
        try:
            state, district, ward = address_api._validate_hierarchy(
                province_id,
                kwargs.get("district_id"),
                kwargs.get("ward_id"),
            )
        except ValidationError as exc:
            raise ValidationError(str(exc)) from exc
        vals["state_id"] = state.id
        street = vals.get("street") or fallback_street or ""
        ward_name = ward.name if ward else (kwargs.get("ward") or "")
        district_name = district.name if district else (kwargs.get("district") or "")
        province_name = state.name if state else (kwargs.get("province") or "")
        full_addr = address_api._build_full_address(
            street, ward_name, district_name, province_name,
        )
        if full_addr and hasattr(self.env["res.partner"], "full_address"):
            vals["full_address"] = full_addr
        elif full_addr and street and street != full_addr:
            vals["street2"] = ", ".join(
                part for part in (ward_name, district_name, province_name) if part
            )
        return vals

    @api.model
    def update_profile(self, **kwargs):
        user = self._current_user()
        if not user:
            return {"success": False, "error": "not_authenticated"}
        partner = user.partner_id
        if not partner or not partner.exists():
            return {"success": False, "error": "partner_not_found"}
        allowed = {}
        for field_name in ("phone", "street", "street2"):
            if field_name in kwargs and kwargs[field_name] is not None:
                allowed[field_name] = kwargs[field_name]
        try:
            allowed = self._apply_location_to_partner_vals(
                allowed, kwargs, fallback_street=partner.street or "",
            )
        except ValidationError as exc:
            return {"success": False, "error": "invalid_hierarchy", "message": str(exc)}
        if not allowed:
            return {"success": False, "error": "no_fields_to_update"}
        partner.sudo().write(allowed)
        return self.get_profile()

    @api.model
    def signup_send_otp(self, name=None, email=None, password=None, phone=None):
        if not name or not email or not password:
            return {
                "success": False,
                "error": "missing_fields",
                "message": "Name, email, and password are required.",
            }
        email = email.strip().lower()
        if not EMAIL_RE.match(email):
            return {
                "success": False,
                "error": "invalid_email",
                "message": "Invalid email format.",
            }
        if len(password) < 6:
            return {
                "success": False,
                "error": "weak_password",
                "message": "Password must be at least 6 characters.",
            }
        existing = self.env["res.users"].sudo().search_count(
            ["|", ("login", "=ilike", email), ("email", "=ilike", email)],
        )
        if existing > 0:
            return {
                "success": False,
                "error": "email_taken",
                "message": "An account with this email already exists.",
            }
        session_model = self.env["pili.signup.session"]
        token, otp = session_model.create_session(
            name=name, email=email, phone=phone, password=password,
        )
        self._send_otp_email(email, name, otp)
        return {
            "success": True,
            "message": "OTP sent to your email.",
            "email": email,
            "expires_in_seconds": 600,
            "signupSessionToken": token,
        }

    @api.model
    def _send_otp_email(self, email, name, otp):
        email_from = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("mail.default.from")
            or "noreply@pili.vn"
        )
        body = (
            f"<p>Xin chào {name},</p>"
            f"<p>Mã xác thực (OTP) của bạn là: "
            f"<strong style='font-size:24px'>{otp}</strong></p>"
            f"<p>Mã có hiệu lực trong 10 phút.</p>"
        )
        mail = self.env["mail.mail"].sudo().create(
            {
                "subject": "Pili - Mã xác thực đăng ký",
                "email_from": email_from,
                "email_to": email,
                "body_html": body,
            },
        )
        mail.send()

    @api.model
    def signup_verify(self, otp=None, signupSessionToken=None):
        if not otp or not signupSessionToken:
            return {
                "success": False,
                "error": "missing_fields",
                "message": "OTP and signupSessionToken are required.",
            }
        if not re.match(r"^\d{6}$", otp):
            return {
                "success": False,
                "error": "invalid_otp_format",
                "message": "OTP must be 6 digits.",
            }
        result = self.env["pili.signup.session"].verify_otp(signupSessionToken, otp)
        if not result.get("valid"):
            error = result.get("error", "unknown")
            resp = {"success": False, "error": error}
            if "attempts_remaining" in result:
                resp["attempts_remaining"] = result["attempts_remaining"]
            messages = {
                "invalid_token": "Invalid or expired session. Please request a new OTP.",
                "expired": "OTP has expired. Please request a new one.",
                "max_attempts": "Too many wrong attempts. Please request a new OTP.",
                "wrong_otp": "Incorrect OTP.",
            }
            resp["message"] = messages.get(error, "Verification failed.")
            return resp
        data = result["data"]
        existing = self.env["res.users"].sudo().search_count(
            ["|", ("login", "=ilike", data["email"]), ("email", "=ilike", data["email"])],
        )
        if existing > 0:
            return {
                "success": False,
                "error": "email_taken",
                "message": "Email was registered during verification. Please login.",
            }
        portal_group = self.env.ref("base.group_portal", raise_if_not_found=False)
        if not portal_group:
            return {
                "success": False,
                "error": "portal_group_missing",
                "message": "Portal group not found.",
            }
        user_vals = {
            "name": data["display_name"],
            "login": data["email"],
            "email": data["email"],
            "password": data["password"],
            "groups_id": [(6, 0, [portal_group.id])],
        }
        try:
            new_user = self.env["res.users"].sudo().with_context(
                no_reset_password=True, create_user=True,
            ).create(user_vals)
        except Exception as exc:
            return {
                "success": False,
                "error": "create_failed",
                "message": str(exc),
            }
        if data.get("phone"):
            new_user.partner_id.sudo().write({"phone": data["phone"]})
        return {
            "success": True,
            "message": "Account created successfully.",
            "redirect_url": "/web/login",
        }

    @api.model
    def reset_password(self, login=None):
        if not login:
            return {
                "success": False,
                "error": "missing_login",
                "message": "Login (email) is required.",
            }
        user = self.env["res.users"].sudo().search(
            ["|", ("login", "=ilike", login), ("email", "=ilike", login)], limit=1,
        )
        if not user:
            return {
                "success": True,
                "message": "If the email exists, a reset link has been sent.",
            }
        with contextlib.suppress(Exception):
            user.action_reset_password()
        return {
            "success": True,
            "message": "Reset link sent to your email.",
        }
