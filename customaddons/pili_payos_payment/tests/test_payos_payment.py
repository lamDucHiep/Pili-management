from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPayOSPayment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls.env.ref("pili_payos_payment.payment_provider_payos")
        cls.provider.write({
            "state": "test",
            "payos_client_id": "client-id",
            "payos_api_key": "api-key",
            "payos_checksum_key": "checksum-key",
        })
        cls.payment_method = cls.env.ref("pili_payos_payment.payment_method_payos")
        cls.partner = cls.env["res.partner"].create({"name": "PayOS Customer"})
        cls.currency = cls.env.ref("base.VND")
        cls.currency.active = True
        cls.internal_user = cls.env["res.users"].create({
            "name": "PayOS Internal User",
            "login": "payos-internal-user",
            "group_ids": [Command.set([cls.env.ref("base.group_user").id])],
        })

    def _create_pending_transaction(self):
        tx = self.env["payment.transaction"].create({
            "provider_id": self.provider.id,
            "payment_method_id": self.payment_method.id,
            "reference": "PAYOS-TEST",
            "amount": 2000,
            "currency_id": self.currency.id,
            "partner_id": self.partner.id,
            "operation": "online_redirect",
            "payos_order_code": 123456789,
            "payos_payment_link_id": "link-id",
            "payos_charge_amount": 2000,
            "payos_status": "pending",
            "payos_expires_at": fields.Datetime.add(fields.Datetime.now(), minutes=15),
        })
        tx._set_pending()
        return tx

    def test_webhook_is_signed_and_idempotent(self):
        tx = self._create_pending_transaction()
        data = {"orderCode": int(tx.payos_order_code), "amount": 2000, "reference": "bank-ref"}
        payload = {
            "code": "00",
            "success": True,
            "data": data,
            "signature": self.provider._payos_signature(data),
        }

        first = self.env["payment.transaction"].process_payos_webhook(payload)
        second = self.env["payment.transaction"].process_payos_webhook(payload)

        self.assertEqual(first["status"], "paid")
        self.assertEqual(second["status"], "paid")
        self.assertEqual(tx.state, "done")

    def test_status_poll_recovers_missed_paid_webhook(self):
        tx = self._create_pending_transaction()
        payos_response = {
            "orderCode": int(tx.payos_order_code),
            "amount": 2000,
            "amountPaid": 2000,
            "status": "PAID",
            "transactions": [{"reference": "bank-ref"}],
        }

        with patch.object(type(self.provider), "_payos_request", return_value=payos_response):
            result = self.env["payment.transaction"].get_payos_status(tx.id)

        self.assertEqual(result["status"], "paid")
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.provider_reference, "bank-ref")

    def test_status_poll_rejects_paid_amount_mismatch(self):
        tx = self._create_pending_transaction()
        payos_response = {
            "orderCode": int(tx.payos_order_code),
            "amount": 1999,
            "amountPaid": 1999,
            "status": "PAID",
        }

        with patch.object(type(self.provider), "_payos_request", return_value=payos_response):
            with self.assertRaises(ValidationError):
                self.env["payment.transaction"].get_payos_status(tx.id)

    def test_webhook_rejects_amount_mismatch(self):
        tx = self._create_pending_transaction()
        data = {"orderCode": int(tx.payos_order_code), "amount": 1999}
        payload = {
            "code": "00",
            "success": True,
            "data": data,
            "signature": self.provider._payos_signature(data),
        }

        with self.assertRaises(ValidationError):
            self.env["payment.transaction"].process_payos_webhook(payload)

    def test_test_mode_amount_divisor_does_not_change_transaction_total(self):
        self.provider.write({"state": "test", "payos_test_amount_divisor": 100})

        self.assertEqual(self.provider._payos_get_charge_amount(100000), 1000)

        self.provider.state = "enabled"
        self.assertEqual(self.provider._payos_get_charge_amount(100000), 100000)

    def test_credentials_are_hidden_from_non_system_users(self):
        with self.assertRaises(AccessError):
            self.provider.with_user(self.internal_user).read(["payos_api_key"])

        with self.assertRaises(AccessError):
            self.env["payment.transaction"].with_user(self.internal_user).process_payos_webhook({})

    def test_webhook_rejects_invalid_signature(self):
        tx = self._create_pending_transaction()
        payload = {
            "code": "00",
            "success": True,
            "data": {"orderCode": int(tx.payos_order_code), "amount": 2000},
            "signature": "invalid",
        }

        with self.assertRaises(AccessError):
            self.env["payment.transaction"].process_payos_webhook(payload)

    def test_webhook_accepts_signed_verification_payload(self):
        data = {"orderCode": 123, "amount": 3000, "description": "VQRIO123"}
        payload = {
            "code": "00",
            "success": True,
            "data": data,
            "signature": self.provider._payos_signature(data),
        }

        result = self.env["payment.transaction"].process_payos_webhook(payload)

        self.assertEqual(result["status"], "verified")

    def test_signature_matches_payos_official_vector(self):
        self.provider.payos_checksum_key = (
            "1a54716c8f0efb2744fb28b6e38b25da7f67a925d98bc1c18bd8faaecadd7675"
        )
        data = {
            "orderCode": 123,
            "amount": 3000,
            "description": "VQRIO123",
            "accountNumber": "12345678",
            "reference": "TF230204212323",
            "transactionDateTime": "2023-02-04 18:25:00",
            "currency": "VND",
            "paymentLinkId": "124c33293c43417ab7879e14c8d9eb18",
            "code": "00",
            "desc": "Thành công",
            "counterAccountBankId": "",
            "counterAccountBankName": "",
            "counterAccountName": "",
            "counterAccountNumber": "",
            "virtualAccountName": "",
            "virtualAccountNumber": "",
        }

        self.assertEqual(
            self.provider._payos_signature(data),
            "412e915d2871504ed31be63c8f62a149a4410d34c4c42affc9006ef9917eaa03",
        )
