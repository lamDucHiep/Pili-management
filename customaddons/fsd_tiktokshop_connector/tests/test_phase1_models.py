# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class TestTikTokConnectorPhase1Models(TransactionCase):
    def test_create_config_shop_and_log(self):
        config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Sandbox",
                "environment": "sandbox",
                "app_key": "demo-key",
                "app_secret": "demo-secret",
            }
        )
        shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Demo Shop",
                "config_id": config.id,
                "shop_id": "123456",
                "shop_cipher": "cipher-demo",
                "state": "authorized",
            }
        )
        log = self.env["tiktok.api.log"].create(
            {
                "name": "Get Authorized Shops",
                "config_id": config.id,
                "shop_id": shop.id,
                "endpoint": "/authorization/202309/shops",
                "method": "GET",
                "request_payload": "{}",
                "response_payload": "{}",
                "status_code": 200,
                "duration_ms": 120,
            }
        )

        self.assertEqual(config.environment, "sandbox")
        self.assertEqual(shop.config_id, config)
        self.assertEqual(shop.state, "authorized")
        self.assertEqual(log.shop_id, shop)
        self.assertEqual(log.config_id, config)
