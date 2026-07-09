# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase4ShopBinding(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Binding Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "binding-key",
                "app_secret": "binding-secret",
                "callback_base_url": "http://localhost:9069",
            }
        )

    def _create_shop(self, **values):
        base_values = {
            "name": "TikTok Shop",
            "config_id": self.config.id,
            "shop_id": "shop-sync",
            "shop_cipher": "shop-sync-cipher",
            "state": "authorized",
        }
        base_values.update(values)
        return self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(base_values)

    def test_sync_authorized_shops_creates_two_records_from_mock(self):
        result = TikTokService(self.env, self.config).sync_authorized_shops()
        shops = self.env["tiktok.shop"].search([("config_id", "=", self.config.id)])

        self.assertEqual(result["created"], 2)
        self.assertEqual(len(shops), 2)
        self.assertEqual(set(shops.mapped("shop_id")), {"1001", "1002"})
        self.assertEqual(set(shops.mapped("state")), {"authorized"})

    def test_sync_authorized_shops_is_idempotent(self):
        service = TikTokService(self.env, self.config)

        service.sync_authorized_shops()
        second_result = service.sync_authorized_shops()
        shops = self.env["tiktok.shop"].search([("config_id", "=", self.config.id)])

        self.assertEqual(len(shops), 2)
        self.assertEqual(second_result["created"], 0)
        self.assertEqual(second_result["updated"], 2)
