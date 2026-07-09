import hashlib
import hmac
import json
import logging
import time
from datetime import datetime, timedelta

import requests

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.sql import column_exists, create_column


_logger = logging.getLogger(__name__)
PAYOS_API_BASE_URL = "https://api-merchant.payos.vn"
PAYOS_REQUEST_TIMEOUT = 20

REDUCED_CHARGE_AUDIT_MAX_ENTRIES = 25


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    def _auto_init(self):
        """Create reduced-charge columns early for zero-downtime upgrades.

        Production can run the new Python code before the module upgrade has
        added these columns. In that intermediate state, any fetch of
        ``payment.provider`` crashes with ``UndefinedColumn`` before the user
        can even press Upgrade from the Apps UI. Creating the columns here
        follows the standard Odoo pattern used by core addons for upgrade-safe
        stored fields.
        """
        if not column_exists(self.env.cr, "payment_provider", "payos_reduced_charge_enabled"):
            create_column(self.env.cr, "payment_provider", "payos_reduced_charge_enabled", "boolean")
            self.env.cr.execute("""
                UPDATE payment_provider
                   SET payos_reduced_charge_enabled = false
                 WHERE payos_reduced_charge_enabled IS NULL
            """)

        if not column_exists(self.env.cr, "payment_provider", "payos_reduced_charge_divisor"):
            create_column(self.env.cr, "payment_provider", "payos_reduced_charge_divisor", "integer")
            self.env.cr.execute("""
                UPDATE payment_provider
                   SET payos_reduced_charge_divisor = 100
                 WHERE payos_reduced_charge_divisor IS NULL
            """)

        if not column_exists(self.env.cr, "payment_provider", "payos_reduced_charge_expires_at"):
            create_column(
                self.env.cr,
                "payment_provider",
                "payos_reduced_charge_expires_at",
                "timestamp",
            )

        if not column_exists(self.env.cr, "payment_provider", "payos_reduced_charge_audit_log"):
            create_column(self.env.cr, "payment_provider", "payos_reduced_charge_audit_log", "text")

        return super()._auto_init()

    code = fields.Selection(
        selection_add=[("payos", "PayOS")],
        ondelete={"payos": "set default"},
    )
    payos_client_id = fields.Char(
        string="PayOS Client ID",
        groups="base.group_system",
        copy=False,
    )
    payos_api_key = fields.Char(
        string="PayOS API Key",
        groups="base.group_system",
        copy=False,
    )
    payos_checksum_key = fields.Char(
        string="PayOS Checksum Key",
        groups="base.group_system",
        copy=False,
    )
    payos_link_ttl_minutes = fields.Integer(
        string="Payment Link Lifetime (minutes)",
        default=15,
        required=True,
        groups="base.group_system",
    )
    payos_test_amount_divisor = fields.Integer(
        string="Test Amount Divisor",
        default=1,
        required=True,
        groups="base.group_system",
        help="Only in Test mode: divide the real order total by this value before sending it to PayOS. Use 100 to charge 1,000 VND for a 100,000 VND order.",
    )

    # --- Production reduced-charge experiment (1/100 by default) ---------
    # This is a temporary, system-admin-only override that scales down the
    # amount sent to PayOS so the same product can be sold for a small fee
    # during a launch experiment. The order total, accounting amount and
    # COD workflow are NOT touched — the customer still pays the small
    # amount, but the bookkeeping side sees the real total.
    payos_reduced_charge_enabled = fields.Boolean(
        string="Enable Reduced PayOS Charge",
        default=False,
        groups="base.group_system",
        help="When enabled, the amount sent to PayOS is divided by the "
             "configured divisor. The sale order total, accounting amount "
             "and COD total are unchanged. Intended as a temporary "
             "experiment — always set an expiry.",
    )
    payos_reduced_charge_divisor = fields.Integer(
        string="Reduced Charge Divisor",
        default=100,
        required=True,
        groups="base.group_system",
        help="The amount sent to PayOS is ``order_total / divisor``. "
             "Use 100 to charge 4,000 VND for a 400,000 VND order.",
    )
    payos_reduced_charge_expires_at = fields.Datetime(
        string="Reduced Charge Expires At",
        groups="base.group_system",
        help="Once the wall-clock passes this value the divisor stops "
             "applying and PayOS is asked for the full order total. "
             "Leaving this empty is allowed for short-lived tests but is "
             "discouraged for production.",
    )
    payos_reduced_charge_audit_log = fields.Text(
        string="Reduced Charge Audit Log",
        groups="base.group_system",
        readonly=True,
        help="Append-only JSON log of every state change to the reduced "
             "charge experiment: who enabled/disabled it, when and the new "
             "expiry. The most recent entry is at the top.",
    )

    def _get_default_payment_method_codes(self):
        self.ensure_one()
        if self.code != "payos":
            return super()._get_default_payment_method_codes()
        return ["payos"]

    def _payos_validate_configuration(self):
        self.ensure_one()
        if self.code != "payos":
            return
        if self.state not in ("test", "enabled"):
            raise UserError(_("The PayOS provider is disabled."))
        if not (self.payos_client_id or "").strip() or not (self.payos_api_key or "").strip() or not (self.payos_checksum_key or "").strip():
            raise UserError(_("Configure the PayOS Client ID, API Key, and Checksum Key first."))
        if self.payos_link_ttl_minutes < 1 or self.payos_link_ttl_minutes > 1440:
            raise ValidationError(_("The PayOS payment link lifetime must be between 1 and 1440 minutes."))
        if self.payos_test_amount_divisor < 1 or self.payos_test_amount_divisor > 100000:
            raise ValidationError(_("The PayOS test amount divisor must be between 1 and 100000."))
        if self.payos_reduced_charge_divisor < 2 or self.payos_reduced_charge_divisor > 100000:
            raise ValidationError(_("The PayOS reduced charge divisor must be between 2 and 100000."))

    def _payos_reduced_charge_active(self):
        """Return True when the temporary reduced charge override is on
        AND its expiry has not passed. The same function drives both the
        amount calculation and the red warning banner on the provider
        form, so they can never disagree."""
        self.ensure_one()
        if not self.payos_reduced_charge_enabled:
            return False
        expiry = self.payos_reduced_charge_expires_at
        if expiry and fields.Datetime.now() >= expiry:
            return False
        return True

    def _payos_reduced_charge_explanation(self):
        """Human-readable summary of the active override for the red banner
        on the provider form. Empty when the override is not active."""
        self.ensure_one()
        if not self._payos_reduced_charge_active():
            return ""
        expiry = self.payos_reduced_charge_expires_at
        expiry_label = fields.Datetime.to_string(expiry) if expiry else "no expiry"
        return _(
            "Reduced PayOS charge is ACTIVE — orders will be charged "
            "order_total / %(divisor)s (real total is unchanged). "
            "Expires at %(expiry)s."
        ) % {
            "divisor": self.payos_reduced_charge_divisor,
            "expiry": expiry_label,
        }

    def _payos_get_charge_amount(self, order_amount):
        """Return the VND amount to send to PayOS for the given order
        total. Honours both the test divisor (test mode only) and the
        temporary production reduced-charge experiment."""
        self.ensure_one()
        amount = int(order_amount)

        # Production reduced-charge override (works in both test and
        # production). The expiry short-circuit keeps us safe against
        # operators forgetting to disable the override.
        if self._payos_reduced_charge_active():
            divisor = max(2, int(self.payos_reduced_charge_divisor or 100))
            amount = max(1, amount // divisor)

        # Test-only divisor (kept for backwards-compatibility with the
        # original Test Amount Divisor feature).
        if self.state == "test" and self.payos_test_amount_divisor > 1 and not self._payos_reduced_charge_active():
            amount = max(1, amount // self.payos_test_amount_divisor)

        return amount

    def _payos_append_audit_log(self, entry):
        """Append a JSON line to ``payos_reduced_charge_audit_log``.

        ``entry`` is a dict; ``who`` and ``at`` are filled in for the
        caller. The log is trimmed to the most recent
        ``REDUCED_CHARGE_AUDIT_MAX_ENTRIES`` so it cannot grow without
        bound.
        """
        self.ensure_one()
        if not isinstance(entry, dict):
            return
        entry.setdefault("at", fields.Datetime.to_string(fields.Datetime.now()))
        entry.setdefault("who", self.env.user.display_name or "system")
        raw = self.payos_reduced_charge_audit_log or ""
        lines = [line for line in raw.splitlines() if line.strip()]
        lines.insert(0, json.dumps(entry, ensure_ascii=False, sort_keys=True))
        if len(lines) > REDUCED_CHARGE_AUDIT_MAX_ENTRIES:
            lines = lines[:REDUCED_CHARGE_AUDIT_MAX_ENTRIES]
        self.payos_reduced_charge_audit_log = "\n".join(lines)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record, vals in zip(records, vals_list):
            if record.code == "payos" and vals.get("payos_reduced_charge_enabled"):
                record._payos_append_audit_log({
                    "event": "enabled_on_create",
                    "divisor": record.payos_reduced_charge_divisor,
                    "expires_at": fields.Datetime.to_string(
                        record.payos_reduced_charge_expires_at
                    ) if record.payos_reduced_charge_expires_at else None,
                })
        return records

    def write(self, vals):
        track = {"payos_reduced_charge_enabled", "payos_reduced_charge_divisor",
                 "payos_reduced_charge_expires_at"}
        if not (track & set(vals.keys())):
            return super().write(vals)
        previous = {
            rec.id: {
                "enabled": rec.payos_reduced_charge_enabled,
                "divisor": rec.payos_reduced_charge_divisor,
                "expires_at": rec.payos_reduced_charge_expires_at,
            }
            for rec in self
        }
        result = super().write(vals)
        for rec in self:
            if rec.code != "payos":
                continue
            before = previous.get(rec.id, {})
            new_enabled = rec.payos_reduced_charge_enabled
            new_divisor = rec.payos_reduced_charge_divisor
            new_expiry = rec.payos_reduced_charge_expires_at
            if (
                new_enabled != before.get("enabled")
                or new_divisor != before.get("divisor")
                or new_expiry != before.get("expires_at")
            ):
                rec._payos_append_audit_log({
                    "event": (
                        "enabled" if new_enabled and not before.get("enabled")
                        else "disabled" if not new_enabled and before.get("enabled")
                        else "settings_changed"
                    ),
                    "divisor": new_divisor,
                    "expires_at": fields.Datetime.to_string(new_expiry) if new_expiry else None,
                    "previous": {
                        "enabled": before.get("enabled"),
                        "divisor": before.get("divisor"),
                        "expires_at": (
                            fields.Datetime.to_string(before.get("expires_at"))
                            if before.get("expires_at") else None
                        ),
                    },
                })
        return result

    def _payos_signature(self, values):
        """Generic signature for variable-key data (e.g. webhook 'data' object).

        Keys are sorted alphabetically and values are normalized.
        Used for incoming webhook / status verification.
        """
        self.ensure_one()
        parts = []
        for key, value in sorted(values.items()):
            if value is None or value in ("null", "undefined"):
                normalized = ""
            elif isinstance(value, bool):
                normalized = str(value).lower()
            elif isinstance(value, list):
                normalized = json.dumps(
                    [dict(sorted(item.items())) if isinstance(item, dict) else item for item in value],
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            else:
                normalized = str(value)
            parts.append(f"{key}={normalized}")
        message = "&".join(parts)
        key = (self.payos_checksum_key or "").strip()
        return hmac.new(
            key.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _payos_signature_for_payment_link(
        self, amount, cancel_url, description, order_code, return_url
    ):
        """Compute signature **exactly** per PayOS official docs for POST /v2/payment-requests.

        Quote from https://payos.vn/docs/api/ :
        "Bạn cần dùng checksum key từ Kênh thanh toán và HMAC_SHA256 để tạo signature
        và data theo định dạng được sort theo alphabet:
        amount=$amount&cancelUrl=$cancelUrl&description=$description&orderCode=$orderCode&returnUrl=$returnUrl"

        Only these 5 fields. Keys sorted alphabetically. Values stringified (ints as digits, no .0).
        returnUrl/cancelUrl include their query params as part of the URI value.
        """
        self.ensure_one()
        values = {
            "amount": int(amount),
            "cancelUrl": cancel_url,
            "description": description,
            "orderCode": int(order_code),
            "returnUrl": return_url,
        }
        # Delegate to the sorter (which does exactly "sort theo alphabet" + normalization)
        # This guarantees identical logic to the documented method.
        signature = self._payos_signature(values)

        # Rebuild the exact data string for logging (same as _payos_signature does internally)
        parts = []
        for key, value in sorted(values.items()):
            if value is None or str(value).lower() in ("null", "undefined"):
                normalized = ""
            elif isinstance(value, bool):
                normalized = str(value).lower()
            else:
                normalized = str(value)
            parts.append(f"{key}={normalized}")
        data_str = "&".join(parts)

        _logger.error(
            "PAYOS DEBUG (per official docs) - data string for signature:\n%s\nprovider=%s amount=%s orderCode=%s",
            data_str, self.id, values["amount"], values["orderCode"]
        )
        return signature

    def _payos_verify_signature(self, values, signature):
        self.ensure_one()
        if not isinstance(values, dict) or not signature:
            return False
        expected = self._payos_signature(values)
        return hmac.compare_digest(expected, str(signature))

    def _payos_request(self, method, endpoint, payload=None):
        self.ensure_one()
        self._payos_validate_configuration()
        headers = {
            "Content-Type": "application/json",
            "x-client-id": (self.payos_client_id or "").strip(),
            "x-api-key": (self.payos_api_key or "").strip(),
        }
        try:
            response = requests.request(
                method,
                f"{PAYOS_API_BASE_URL}{endpoint}",
                json=payload,
                headers=headers,
                timeout=PAYOS_REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            result = response.json()
        except (requests.RequestException, ValueError) as error:
            _logger.exception("PayOS request failed for %s", endpoint)
            raise UserError(_("PayOS is temporarily unavailable. Please try again.")) from error

        if result.get("code") != "00":
            desc = result.get("desc") or "PayOS rejected the request."
            if "signature" in (desc or "").lower() or "mã kiểm tra" in (desc or "").lower():
                _logger.error(
                    "PayOS signature INVALID for %s.\n"
                    "Per official docs, data must be exactly sorted alpha: amount=...&cancelUrl=... etc.\n"
                    "Common causes after correct keys:\n"
                    "  - web.base.url wrong (wrong port, trailing /, docker internal hostname vs localhost)\n"
                    "  - returnUrl/cancelUrl value (with query params) differs in exact string\n"
                    "  - amount or orderCode not integer\n"
                    "Endpoint: %s | ClientID: %s\n"
                    "Payload sent (sanitized): %s",
                    endpoint,
                    endpoint,
                    self.payos_client_id,
                    {k: v for k, v in (payload or {}).items() if k != "signature"},
                )
            raise UserError(desc)
        return result.get("data") or {}
