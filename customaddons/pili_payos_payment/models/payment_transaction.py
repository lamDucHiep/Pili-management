import calendar
import logging
import time
import unicodedata
from datetime import timedelta
from markupsafe import escape
from urllib.parse import urlencode

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    payos_order_code = fields.Char(string="PayOS Order Code", readonly=True, copy=False)
    payos_payment_link_id = fields.Char(string="PayOS Payment Link ID", readonly=True, copy=False)
    payos_checkout_url = fields.Char(string="PayOS Checkout URL", readonly=True, copy=False)
    payos_qr_code = fields.Text(string="PayOS QR Code", readonly=True, copy=False)
    payos_charge_amount = fields.Integer(
        string="PayOS Charged Amount",
        readonly=True,
        copy=False,
        help="Amount sent to PayOS. It differs from the order total only when Test Amount Divisor or the temporary Reduced PayOS Charge experiment is enabled.",
    )
    payos_charge_amount_original = fields.Integer(
        string="Original Order Total",
        readonly=True,
        copy=False,
        help="Snapshot of the sale order total captured at checkout, before "
             "any reduced-charge divisor. Kept next to ``payos_charge_amount`` "
             "so the audit trail and the red banner can show the real number "
             "the customer is committing to pay the shop.",
    )
    payos_charge_reduced = fields.Boolean(
        string="Reduced Charge Applied",
        readonly=True,
        copy=False,
        help="True when ``payos_charge_amount`` is lower than the original "
             "order total because of the temporary Reduced PayOS Charge "
             "experiment. Drives the red banner on the transaction form.",
    )
    payos_expires_at = fields.Datetime(string="PayOS Expires At", readonly=True, copy=False, index=True)
    payos_status = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("paid", "Paid"),
            ("cancelled", "Cancelled"),
            ("expired", "Expired"),
            ("error", "Error"),
        ],
        string="PayOS Status",
        readonly=True,
        copy=False,
        index=True,
    )

    _payos_order_code_uniq = models.Constraint(
        "unique(payos_order_code)",
        "The PayOS order code must be unique.",
    )

    def _get_processing_values(self):
        processing_values = super()._get_processing_values()
        if self.provider_code != "payos":
            return processing_values

        redirect_form_html = processing_values.get("redirect_form_html") or ""
        if "<form" not in redirect_form_html:
            rendering_values = self._get_specific_rendering_values(processing_values)
            checkout_url = rendering_values.get("api_url") or self.payos_checkout_url
            if not checkout_url:
                return processing_values
            checkout_url = escape(checkout_url)
            processing_values["redirect_form_html"] = (
                f'<form action="{checkout_url}" method="get" name="o_payment_redirect_form">'
                '<input type="hidden" name="redirect" value="1"/>'
                "</form>"
            )
        return processing_values

    @api.model
    def _payos_require_system_user(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only a system integration user can manage PayOS transactions."))

    @api.model
    def create_payos_checkout(self, sale_order_id, return_url, cancel_url):
        self._payos_require_system_user()
        order = self.env["sale.order"].sudo().browse(int(sale_order_id)).exists()
        if not order:
            raise UserError(_("Sale order not found."))
        if order.state not in ("draft", "sent"):
            raise UserError(_("Only a quotation can start a new PayOS payment."))
        if order.currency_id.name != "VND":
            raise ValidationError(_("PayOS checkout currently supports VND only."))
        if order.amount_total <= 0 or order.amount_total != int(order.amount_total):
            raise ValidationError(_("The PayOS amount must be a positive whole VND amount."))

        provider = self.env["payment.provider"].sudo().search([
            ("code", "=", "payos"),
            ("company_id", "=", order.company_id.id),
            ("state", "in", ("test", "enabled")),
        ], limit=1)
        if not provider:
            raise UserError(_("No active PayOS provider is configured for this company."))
        provider._payos_validate_configuration()
        if provider.state == "test":
            # A direct app callback avoids development tunnel interstitial pages.
            # Production keeps using the HTTPS gateway callbacks supplied by the caller.
            return_url = "pili://payment/result"
            cancel_url = "pili://payment/result?result=cancelled"
        payment_method = provider.payment_method_ids.filtered(lambda method: method.code == "payos")[:1]
        if not payment_method:
            raise UserError(_("The PayOS payment method is not enabled on the provider."))

        existing = self.sudo().search([
            ("provider_code", "=", "payos"),
            ("sale_order_ids", "in", order.id),
            ("state", "in", ("draft", "pending")),
            ("payos_expires_at", ">", fields.Datetime.now()),
        ], limit=1, order="id desc")
        if existing and existing.payos_checkout_url:
            return existing._payos_public_values()

        tx = self.sudo().create({
            "provider_id": provider.id,
            "payment_method_id": payment_method.id,
            "reference": self._compute_reference("payos", prefix=order.name),
            "amount": order.amount_total,
            "currency_id": order.currency_id.id,
            "partner_id": order.partner_id.id,
            "operation": "online_redirect",
            "sale_order_ids": [Command.set(order.ids)],
        })
        charge_amount = provider._payos_get_charge_amount(order.amount_total)
        charge_reduced = charge_amount != int(order.amount_total)
        order_code = int(f"{int(time.time())}{tx.id % 100000:05d}")
        expires_at = fields.Datetime.now() + timedelta(minutes=provider.payos_link_ttl_minutes)
        safe_name = unicodedata.normalize("NFKD", order.name).encode("ascii", "ignore").decode()
        description = f"PILI{safe_name}"[:25]

        # Build properly encoded callback URLs (important for signature + PayOS redirect)
        tx_return_url = f"{return_url}?{urlencode({'paymentId': tx.id})}"
        tx_cancel_url = f"{cancel_url}?{urlencode({'paymentId': tx.id})}"

        _logger.error(
            "PAYOS DEBUG - mobile create (DB=pili_mgt_dev_2):\n"
            "  returnUrl=%r\n  cancelUrl=%r\n  amount=%s orderCode=%s",
            tx_return_url, tx_cancel_url, charge_amount, order_code
        )

        signature = provider._payos_signature_for_payment_link(
            charge_amount, tx_cancel_url, description, order_code, tx_return_url
        )
        payload = {
            "amount": charge_amount,
            "cancelUrl": tx_cancel_url,
            "description": description,
            "orderCode": order_code,
            "returnUrl": tx_return_url,
            "expiredAt": calendar.timegm(expires_at.utctimetuple()),
            "signature": signature,
        }

        try:
            result = provider._payos_request("POST", "/v2/payment-requests", payload)
            tx.write({
                "payos_order_code": order_code,
                "payos_payment_link_id": result.get("paymentLinkId"),
                "payos_checkout_url": result.get("checkoutUrl"),
                "payos_qr_code": result.get("qrCode"),
                "payos_charge_amount": charge_amount,
                "payos_charge_amount_original": int(order.amount_total),
                "payos_charge_reduced": charge_reduced,
                "payos_expires_at": expires_at,
                "payos_status": "pending",
            })
            tx._set_pending()
        except Exception as error:
            tx.write({"payos_status": "error"})
            tx._set_error(str(error))
            raise

        return tx._payos_public_values()

    def _get_specific_rendering_values(self, processing_values):
        """Odoo web checkout: generate PayOS checkout URL for redirect form.

        Called by Odoo core when a transaction with operation='online_redirect'
        has a provider whose redirect_form_view_id is set.  The returned dict
        is passed to the QWeb redirect form template.
        """
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != "payos":
            return res

        # ---- Reuse existing checkout URL if still valid (fix: no duplicate API calls on F5) ----
        if (
            self.payos_checkout_url
            and self.payos_expires_at
            and self.payos_expires_at > fields.Datetime.now()
        ):
            res.update({"api_url": self.payos_checkout_url})
            return res

        # ---- Build a new PayOS payment link ----
        order = self.sale_order_ids[:1]
        if not order:
            raise ValidationError(_("Sale order not found for transaction."))

        base_url = (self.provider_id.get_base_url() or "").rstrip("/")
        _logger.error("PAYOS DEBUG - website base_url resolved to: %r (provider=%s, DB=pili_mgt_dev_2)", base_url, self.provider_id.id)
        return_url = f"{base_url}/payment/payos/return"
        cancel_url = f"{base_url}/payment/payos/cancel"

        charge_amount = self.provider_id._payos_get_charge_amount(order.amount_total)
        charge_reduced = charge_amount != int(order.amount_total)

        if not self.payos_order_code:
            order_code = int(f"{int(time.time())}{self.id % 100000:05d}")
        else:
            order_code = int(self.payos_order_code)

        expires_at = fields.Datetime.now() + timedelta(minutes=self.provider_id.payos_link_ttl_minutes)
        safe_name = unicodedata.normalize("NFKD", order.name).encode("ascii", "ignore").decode()
        description = f"PILI{safe_name}"[:25]

        # Build properly formed + encoded callback URLs.
        # Only use ?reference= (single param) to avoid embedded '&' in the URL value.
        # Embedded '&' in returnUrl/cancelUrl can break naive & -splitting on PayOS side when building verification data string.
        # Use only reference for identification (access_token check made optional in return handler).
        tx_return_url = f"{return_url}?{urlencode({'reference': self.reference})}"
        tx_cancel_url = f"{cancel_url}?{urlencode({'reference': self.reference})}"

        _logger.error(
            "PAYOS DEBUG - website create (DB=%s):\n"
            "  base_url=%r\n"
            "  returnUrl=%r\n"
            "  cancelUrl=%r\n"
            "  amount=%s orderCode=%s desc=%r",
            "pili_mgt_dev_2",
            base_url,
            tx_return_url,
            tx_cancel_url,
            charge_amount,
            order_code,
            description,
        )

        signature = self.provider_id._payos_signature_for_payment_link(
            charge_amount, tx_cancel_url, description, order_code, tx_return_url
        )
        payload = {
            "amount": charge_amount,
            "cancelUrl": tx_cancel_url,
            "description": description,
            "orderCode": order_code,
            "returnUrl": tx_return_url,
            "expiredAt": calendar.timegm(expires_at.utctimetuple()),
            "signature": signature,
        }

        try:
            result = self.provider_id._payos_request("POST", "/v2/payment-requests", payload)
            self.write({
                "payos_order_code": str(order_code),
                "payos_payment_link_id": result.get("paymentLinkId"),
                "payos_checkout_url": result.get("checkoutUrl"),
                "payos_qr_code": result.get("qrCode"),
                "payos_charge_amount": charge_amount,
                "payos_charge_amount_original": int(order.amount_total),
                "payos_charge_reduced": charge_reduced,
                "payos_expires_at": expires_at,
                "payos_status": "pending",
            })
            self._set_pending()
        except Exception as error:
            self.write({"payos_status": "error"})
            self._set_error(str(error))
            raise ValidationError(str(error))

        res.update({"api_url": self.payos_checkout_url})
        return res

    @api.model
    def get_payos_status(self, transaction_id, partner_id=None):
        self._payos_require_system_user()
        tx = self.sudo().browse(int(transaction_id)).exists()
        tx._payos_check_access(partner_id)
        tx._payos_reconcile_status()
        return tx._payos_public_values()

    def _payos_reconcile_status(self):
        """Recover a paid transaction when the PayOS webhook was not delivered."""
        self.ensure_one()
        if self.state == "done" or self.provider_code != "payos":
            return

        identifier = self.payos_payment_link_id or self.payos_order_code
        if not identifier or self.state not in ("draft", "pending"):
            return

        try:
            payment = self.provider_id._payos_request(
                "GET", f"/v2/payment-requests/{identifier}"
            )
        except UserError as error:
            _logger.warning(
                "Could not reconcile PayOS transaction %s: %s", self.id, error
            )
            return

        if str(payment.get("status") or "").upper() != "PAID":
            return

        expected_order_code = str(self.payos_order_code or "")
        received_order_code = str(payment.get("orderCode") or "")
        if received_order_code != expected_order_code:
            raise ValidationError(_("The PayOS payment order code does not match the transaction."))

        expected_amount = self.payos_charge_amount or int(self.amount)
        received_amount = int(payment.get("amount") or 0)
        paid_amount = int(payment.get("amountPaid") or received_amount)
        if received_amount != expected_amount or paid_amount < expected_amount:
            raise ValidationError(_("The PayOS payment amount does not match the transaction."))

        transactions = payment.get("transactions") or []
        reference = next(
            (
                item.get("reference")
                for item in reversed(transactions)
                if isinstance(item, dict) and item.get("reference")
            ),
            None,
        )
        self.write({
            "provider_reference": reference or self.payos_payment_link_id,
            "payos_status": "paid",
        })
        self._set_done()
        self._post_process()

    @api.model
    def cancel_payos_checkout(self, transaction_id, partner_id=None):
        self._payos_require_system_user()
        tx = self.sudo().browse(int(transaction_id)).exists()
        tx._payos_check_access(partner_id)
        if tx.state == "done":
            raise UserError(_("A paid PayOS transaction cannot be cancelled."))
        if tx.state not in ("cancel", "error"):
            tx._payos_cancel("cancelled")
        return tx._payos_public_values()

    @api.model
    def process_payos_webhook(self, payload):
        """Mobile API gateway entry point — requires system user."""
        self._payos_require_system_user()
        return self._process_payos_webhook_internal(payload)

    @api.model
    def _process_payos_webhook_internal(self, payload):
        """Shared webhook processing logic.

        Separated from ``process_payos_webhook`` so that the HTTP webhook
        controller can call it without the ``group_system`` gate (the
        controller authenticates via PayOS signature instead).
        """
        if not isinstance(payload, dict):
            raise ValidationError(_("Invalid PayOS webhook payload."))
        data = payload.get("data") or {}
        order_code = data.get("orderCode")
        tx = self.sudo().search([
            ("provider_code", "=", "payos"),
            ("payos_order_code", "=", str(int(order_code or 0))),
        ], limit=1)
        if not tx:
            providers = self.env["payment.provider"].sudo().search([
                ("code", "=", "payos"),
                ("state", "in", ("test", "enabled")),
            ])
            if any(provider._payos_verify_signature(data, payload.get("signature")) for provider in providers):
                return {"status": "verified"}
            raise UserError(_("PayOS transaction not found."))
        if not tx.provider_id._payos_verify_signature(data, payload.get("signature")):
            raise AccessError(_("Invalid PayOS webhook signature."))
        expected_amount = tx.payos_charge_amount or int(tx.amount)
        if int(data.get("amount") or 0) != expected_amount:
            raise ValidationError(_("The PayOS webhook amount does not match the transaction."))
        if tx.state == "done":
            return tx._payos_public_values()
        if payload.get("code") != "00" or payload.get("success") is False:
            raise ValidationError(payload.get("desc") or _("PayOS reported an unsuccessful payment."))

        tx.write({
            "provider_reference": data.get("reference") or tx.payos_payment_link_id,
            "payos_status": "paid",
        })
        tx._set_done()
        tx._post_process()
        return tx._payos_public_values()

    def _payos_check_access(self, partner_id=None):
        self.ensure_one()
        if self.provider_code != "payos":
            raise UserError(_("PayOS transaction not found."))
        if partner_id and self.partner_id.commercial_partner_id.id != int(partner_id):
            raise AccessError(_("You cannot access this PayOS transaction."))

    def _payos_public_values(self):
        self.ensure_one()
        order = self.sale_order_ids[:1]
        return {
            "id": self.id,
            "reference": self.reference,
            "order_id": order.id or None,
            "order_name": order.name or None,
            "amount": self.amount,
            "currency": self.currency_id.name,
            "state": self.state,
            "status": self.payos_status or self.state,
            "checkout_url": self.payos_checkout_url,
            "qr_code": self.payos_qr_code,
            "expires_at": fields.Datetime.to_string(self.payos_expires_at) if self.payos_expires_at else None,
        }

    def _payos_cancel(self, status="cancelled"):
        for tx in self.filtered(lambda item: item.provider_code == "payos" and item.state != "done"):
            if tx.payos_payment_link_id or tx.payos_order_code:
                identifier = tx.payos_payment_link_id or tx.payos_order_code
                try:
                    tx.provider_id._payos_request(
                        "POST", f"/v2/payment-requests/{identifier}/cancel", {"cancellationReason": status}
                    )
                except UserError:
                    _logger.warning("Could not cancel PayOS link %s; cancelling locally", identifier)
            tx.write({"payos_status": status})
            tx._set_canceled()
            orders = tx.sale_order_ids.filtered(lambda order: order.state not in ("cancel", "sale", "done"))
            if orders:
                # Don't destroy the cart — revert to draft so the customer
                # sees the same order back in their cart and can try again.
                for order in orders:
                    order.write({
                        'pili_payment_state': False,
                        'pili_payment_transaction_id': False,
                    })
                    if order.state != 'draft':
                        order.action_draft()

    @api.model
    def _cron_expire_payos_transactions(self):
        expired = self.sudo().search([
            ("provider_code", "=", "payos"),
            ("state", "in", ("draft", "pending")),
            ("payos_expires_at", "!=", False),
            ("payos_expires_at", "<=", fields.Datetime.now()),
        ])
        expired._payos_cancel("expired")
