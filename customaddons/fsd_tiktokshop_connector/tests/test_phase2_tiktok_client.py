# -*- coding: utf-8 -*-
from unittest.mock import Mock, patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_client import TikTokAPIClient
from odoo.addons.fsd_tiktokshop_connector.services.tiktok_real_client import (
    TikTokRealClient,
)


class TestTikTokConnectorPhase2Client(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Sandbox",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "demo-key",
                "app_secret": "super-secret-value",
                "api_base_url": "https://open-api.tiktokglobalshop.com",
                "request_timeout": 9,
                "retry_count": 2,
            }
        )
        self.shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Demo Shop",
                "config_id": self.config.id,
                "shop_id": "123456",
                "shop_cipher": "cipher-demo",
                "access_token": "access-token-value",
                "refresh_token": "refresh-token-value",
                "state": "authorized",
            }
        )

    def test_mock_request_creates_masked_log_and_returns_shape(self):
        client = TikTokAPIClient.from_config(self.env, self.config, shop=self.shop)

        response = client.request("GET", "/authorization/202309/shops")

        self.assertEqual(response["code"], 0)
        self.assertIn("data", response)
        self.assertIn("shops", response["data"])

        log = self.env["tiktok.api.log"].search(
            [
                ("config_id", "=", self.config.id),
                ("endpoint", "=", "/authorization/202309/shops"),
                ("method", "=", "GET"),
            ],
            limit=1,
            order="id desc",
        )
        self.assertTrue(log)
        self.assertEqual(log.endpoint, "/authorization/202309/shops")
        self.assertEqual(log.status_code, 200)
        self.assertIn("su****ue", log.request_payload)
        self.assertIn("ac****ue", log.request_payload)
        self.assertNotIn("super-secret-value", log.request_payload)
        self.assertNotIn("access-token-value", log.request_payload)

    def test_sign_request_is_deterministic(self):
        client = TikTokAPIClient(self.env, self.config, shop=self.shop)

        first_signature = client.sign_request(
            "POST",
            "/product/202309/products/search",
            params={"page_size": 20, "shop_cipher": "cipher-demo"},
            body={"status": "ACTIVATE"},
        )
        second_signature = client.sign_request(
            "POST",
            "/product/202309/products/search",
            params={"shop_cipher": "cipher-demo", "page_size": 20},
            body={"status": "ACTIVATE"},
        )

        self.assertEqual(first_signature, second_signature)

    def test_real_client_retries_transient_network_error(self):
        self.config.client_mode = "real"
        client = TikTokRealClient(self.env, self.config, shop=self.shop)
        success_response = Mock()
        success_response.status_code = 200
        success_response.json.return_value = {"code": 0, "message": "success", "data": {}}

        with patch(
            "odoo.addons.fsd_tiktokshop_connector.services.tiktok_real_client.requests.request",
            side_effect=[
                __import__("requests").exceptions.Timeout("temporary timeout"),
                success_response,
            ],
        ) as request_mock:
            response = client.request("GET", "/authorization/202309/shops")

        self.assertEqual(response["code"], 0)
        self.assertEqual(request_mock.call_count, 2)

    def test_error_response_raises_user_error_and_logs_failure(self):
        self.config.client_mode = "real"
        client = TikTokRealClient(self.env, self.config, shop=self.shop)
        failed_response = Mock()
        failed_response.status_code = 400
        failed_response.json.return_value = {
            "code": 10001,
            "message": "invalid request",
        }

        with patch(
            "odoo.addons.fsd_tiktokshop_connector.services.tiktok_real_client.requests.request",
            return_value=failed_response,
        ):
            with self.assertRaisesRegex(UserError, "invalid request"):
                client.request("POST", "/product/202309/products/search", body={"status": "bad"})

    def test_mock_upload_product_image_logs_metadata_without_binary(self):
        client = TikTokAPIClient.from_config(self.env, self.config, shop=self.shop)

        response = client.upload_product_image(b"fake-image-binary", filename="demo.jpg", mimetype="image/jpeg")

        self.assertEqual(response["code"], 0)
        log = self.env["tiktok.api.log"].search(
            [
                ("config_id", "=", self.config.id),
                ("endpoint", "=", "/product/202309/images/upload"),
            ],
            limit=1,
            order="id desc",
        )
        self.assertTrue(log)
        self.assertIn("demo.jpg", log.request_payload)
        self.assertNotIn("fake-image-binary", log.request_payload)
