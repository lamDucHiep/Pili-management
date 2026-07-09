# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase25Service(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Service Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "service-key",
                "app_secret": "service-secret",
            }
        )
        self.shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Service Shop",
                "config_id": self.config.id,
                "shop_id": "2002",
                "shop_cipher": "service-cipher",
                "access_token": "service-token",
                "state": "authorized",
            }
        )

    def test_get_authorized_shops_returns_normalized_shop_list(self):
        service = TikTokService(self.env, self.config, shop=self.shop)

        shops = service.get_authorized_shops()

        self.assertEqual(len(shops), 2)
        self.assertEqual(shops[0]["shop_cipher"], "service-cipher")

    def test_search_products_returns_normalized_payload(self):
        service = TikTokService(self.env, self.config, shop=self.shop)

        result = service.search_products(body={"status": "ACTIVATE"})

        self.assertEqual(result["products"][0]["id"], "prod_001")
        self.assertIn("raw_response", result)
        self.assertEqual(result["next_page_token"], "")

    def test_search_orders_returns_normalized_payload(self):
        service = TikTokService(self.env, self.config, shop=self.shop)

        result = service.search_orders(body={"order_status": "UNPAID"})

        self.assertEqual(result["orders"][0]["id"], "order_002")
        self.assertIn("raw_response", result)
        self.assertEqual(result["next_page_token"], "")

    def test_service_uses_client_factory(self):
        service = TikTokService(self.env, self.config, shop=self.shop)

        with patch(
            "odoo.addons.fsd_tiktokshop_connector.services.tiktok_service.TikTokAPIClient.from_config"
        ) as client_factory:
            service.get_client()

        client_factory.assert_called_once_with(
            self.env,
            self.config,
            shop=self.shop,
        )

    def test_ship_package_requires_package_id(self):
        service = TikTokService(self.env, self.config, shop=self.shop)

        with self.assertRaises(UserError):
            service.ship_package("")

    def test_update_inventory_returns_mock_success(self):
        service = TikTokService(self.env, self.config, shop=self.shop)

        result = service.update_inventory(
            self.shop,
            "draft_mock_product",
            {
                "skus": [
                    {
                        "id": "sku_1",
                        "inventory": [{"warehouse_id": "W1", "quantity": 3}],
                    }
                ]
            },
        )

        self.assertTrue(result["data"]["success"])

    def test_update_price_returns_mock_success(self):
        service = TikTokService(self.env, self.config, shop=self.shop)

        result = service.update_price(
            self.shop,
            "draft_mock_product",
            {
                "skus": [
                    {
                        "id": "sku_1",
                        "price": {"amount": "19.99", "currency": "USD"},
                    }
                ]
            },
        )

        self.assertTrue(result["data"]["success"])
