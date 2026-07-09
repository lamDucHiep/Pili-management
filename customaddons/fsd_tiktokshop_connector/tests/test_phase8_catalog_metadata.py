# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_mock_client import TikTokMockClient
from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase8CatalogMetadata(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Metadata Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "metadata-key",
                "app_secret": "metadata-secret",
                "callback_base_url": "http://localhost:9069",
            }
        )
        self.shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Metadata Shop",
                "config_id": self.config.id,
                "shop_id": "9001",
                "shop_cipher": "metadata-shop-cipher",
                "access_token": "metadata-token",
                "refresh_token": "metadata-refresh-token",
                "state": "authorized",
            }
        )
        self.service = TikTokService(self.env, self.config, shop=self.shop)
        self.service.sync_category_tree(self.shop)
        self.category_110 = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "110")],
            limit=1,
        )
        self.category_120 = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "120")],
            limit=1,
        )

    def test_attribute_sync_is_idempotent(self):
        self.service.sync_attributes_for_category(self.shop, self.category_110)
        self.service.sync_attributes_for_category(self.shop, self.category_110)

        attributes = self.env["tiktok.attribute"].with_context(active_test=False).search(
            [("category_id", "=", self.category_110.id)]
        )
        values = self.env["tiktok.attribute.value"].with_context(active_test=False).search(
            [("attribute_id.category_id", "=", self.category_110.id)]
        )

        self.assertEqual(len(attributes), 3)
        self.assertEqual(len(values), 4)

    def test_missing_attribute_and_value_are_set_inactive(self):
        self.service.sync_attributes_for_category(self.shop, self.category_110)
        original_method = TikTokMockClient._mock_response_for_path

        def reduced_payload(client, path):
            payload = original_method(client, path)
            if path == "/product/202309/categories/110/attributes":
                return {
                    "code": 0,
                    "message": "success",
                    "data": {
                        "attributes": [
                            {
                                "id": "A100",
                                "name": "Brand",
                                "is_required": True,
                                "attribute_scope": "product",
                                "input_type": "text",
                                "values": [],
                            }
                        ]
                    },
                    "request_id": "mock-category-110-attributes-reduced",
                }
            return payload

        with patch.object(TikTokMockClient, "_mock_response_for_path", autospec=True, side_effect=reduced_payload):
            self.service.sync_attributes_for_category(self.shop, self.category_110)

        active_attributes = self.category_110.attribute_ids
        all_attributes = self.env["tiktok.attribute"].with_context(active_test=False).search(
            [("category_id", "=", self.category_110.id)]
        )
        color_attribute = all_attributes.filtered(lambda item: item.tiktok_attribute_id == "A110")

        self.assertEqual(len(active_attributes), 1)
        self.assertFalse(color_attribute.active)

    def test_category_rules_upsert_correctly(self):
        first_rule = self.service.sync_category_rules_for_category(self.shop, self.category_120)
        second_rule = self.service.sync_category_rules_for_category(self.shop, self.category_120)

        rules = self.env["tiktok.category.rule"].search([("category_id", "=", self.category_120.id)])

        self.assertEqual(first_rule, second_rule)
        self.assertEqual(len(rules), 1)
        self.assertTrue(first_rule.requires_package_dimension)
        self.assertTrue(first_rule.requires_size_chart)

    def test_warehouse_sync_is_idempotent_and_inactivates_missing_rows(self):
        self.service.sync_warehouses(self.shop)
        self.service.sync_warehouses(self.shop)

        warehouses = self.env["tiktok.warehouse"].with_context(active_test=False).search(
            [("shop_id", "=", self.shop.id)]
        )
        self.assertEqual(len(warehouses), 2)

        original_method = TikTokMockClient._mock_response_for_path

        def reduced_payload(client, path):
            payload = original_method(client, path)
            if path == "/logistics/202309/warehouses":
                payload["data"]["warehouses"] = payload["data"]["warehouses"][:1]
            return payload

        with patch.object(TikTokMockClient, "_mock_response_for_path", autospec=True, side_effect=reduced_payload):
            self.service.sync_warehouses(self.shop)

        all_warehouses = self.env["tiktok.warehouse"].with_context(active_test=False).search(
            [("shop_id", "=", self.shop.id)]
        )
        overflow = all_warehouses.filtered(lambda item: item.tiktok_warehouse_id == "W2")
        self.assertFalse(overflow.active)

    def test_batch_attribute_sync_continues_after_one_category_error(self):
        original_method = TikTokMockClient._mock_response_for_path

        def broken_payload(client, path):
            if path == "/product/202309/categories/120/attributes":
                return {
                    "code": 360000,
                    "message": "rate limit exceeded",
                    "data": {},
                    "request_id": "mock-rate-limit",
                }
            return original_method(client, path)

        with patch.object(TikTokMockClient, "_mock_response_for_path", autospec=True, side_effect=broken_payload):
            result = self.service.sync_attributes_for_categories(self.shop)

        self.assertEqual(result["synced_categories"], 1)
        self.assertEqual(result["error_count"], 1)
        self.assertTrue(
            self.env["tiktok.attribute"].search(
                [("category_id", "=", self.category_110.id), ("active", "=", True)]
            )
        )

    def test_duplicate_warehouse_mapping_is_blocked(self):
        self.service.sync_warehouses(self.shop)
        stock_location_1 = self.env["stock.location"].create(
            {
                "name": "TikTok Location A",
                "usage": "internal",
            }
        )
        stock_location_2 = self.env["stock.location"].create(
            {
                "name": "TikTok Location B",
                "usage": "internal",
            }
        )
        warehouses = self.env["tiktok.warehouse"].search([("shop_id", "=", self.shop.id)], order="id asc")
        warehouses[0].write({"odoo_location_id": stock_location_1.id})

        with self.assertRaises(ValidationError):
            warehouses[1].write({"odoo_location_id": stock_location_1.id})

        warehouses[1].write({"odoo_location_id": stock_location_2.id})
        self.assertEqual(warehouses[1].odoo_location_id, stock_location_2)
