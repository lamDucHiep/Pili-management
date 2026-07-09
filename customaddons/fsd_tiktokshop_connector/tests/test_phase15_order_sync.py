# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo import fields
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase15OrderSync(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Order Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "order-key",
                "app_secret": "order-secret",
            }
        )
        self.shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Order Shop",
                "config_id": self.config.id,
                "company_id": self.env.company.id,
                "shop_id": "5001",
                "shop_cipher": "order-shop-cipher",
                "access_token": "order-token",
                "refresh_token": "order-refresh-token",
                "state": "authorized",
                "order_sync_enabled": True,
                "order_sync_from_date": fields.Datetime.now(),
                "order_sync_status_filter": "AWAITING_SHIPMENT",
                "create_customer_from_tiktok_order": True,
            }
        )
        self.service = TikTokService(self.env, self.config, shop=self.shop)
        self.service.sync_category_tree(self.shop)
        self.service.sync_warehouses(self.shop)
        self.default_warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        self.shop.default_order_warehouse_id = self.default_warehouse.id
        self.category = self.env["product.category"].create({"name": "Order Import Category"})
        self.product = self.env["product.product"].create(
            {
                "name": "Mapped TikTok Variant",
                "default_code": "PKP049SKWW25NAWHL",
                "list_price": 550000,
                "categ_id": self.category.id,
            }
        )
        self.binding = self.env["tiktok.product.binding"].create(
            {
                "shop_id": self.shop.id,
                "product_tmpl_id": self.product.product_tmpl_id.id,
            }
        )
        self.sku_binding = self.binding.sku_binding_ids.filtered(lambda line: line.product_id == self.product)[:1]
        self.sku_binding.write(
            {
                "tiktok_sku_id": "sku_prod_001_navy_l",
                "seller_sku": self.product.default_code,
                "tiktok_warehouse_id": self.env["tiktok.warehouse"].search([("shop_id", "=", self.shop.id)], limit=1).id,
            }
        )

    def _mock_order_detail(self, status="AWAITING_SHIPMENT", quantity=2):
        return {
            "id": "order_001",
            "order_id": "order_001",
            "status": status,
            "buyer_email": "buyer@example.com",
            "buyer_message": "Ship quickly",
            "create_time": "2026-06-29 09:00:00",
            "update_time": "2026-06-29 10:00:00",
            "recipient_address": {
                "name": "Mock Buyer",
                "phone_number": "0909000001",
                "address_line1": "123 Nguyen Hue",
                "city": "Ho Chi Minh City",
                "district": "District 1",
                "country": "VN",
            },
            "payment": {
                "currency": "VND",
                "total": "1100000.00",
                "payment_method": "COD",
            },
            "price": {
                "currency": "VND",
                "total_amount": "1100000.00",
                "shipping_fee": "30000.00",
                "discount": "50000.00",
                "tax_amount": "0.00",
            },
            "line_items": [
                {
                    "id": "order_line_001",
                    "product_id": "prod_001",
                    "sku_id": "sku_prod_001_navy_l",
                    "seller_sku": "PKP049SKWW25NAWHL",
                    "quantity": quantity,
                    "sale_price": "550000.00",
                    "subtotal": str(550000 * quantity),
                    "discount_amount": "0.00",
                    "tax_amount": "0.00",
                }
            ],
        }

    def test_import_new_order_creates_binding_and_sale_order(self):
        summary = self.service.sync_orders_for_shop(self.shop, limit=10)

        order_binding = self.env["tiktok.order.binding"].search([("shop_id", "=", self.shop.id)], limit=1)
        self.assertEqual(summary["created"], 1)
        self.assertTrue(order_binding)
        self.assertTrue(order_binding.sale_order_id)
        self.assertEqual(order_binding.sale_order_id.tiktok_order_id, "order_001")
        self.assertEqual(order_binding.line_binding_ids[:1].product_id, self.product)

    def test_sync_existing_order_does_not_create_duplicate(self):
        self.service.sync_orders_for_shop(self.shop, limit=10)

        summary = self.service.sync_orders_for_shop(self.shop, limit=10, force_update_existing=True)

        self.assertEqual(self.env["tiktok.order.binding"].search_count([("shop_id", "=", self.shop.id)]), 1)
        self.assertEqual(self.env["sale.order"].search_count([("tiktok_shop_id", "=", self.shop.id)]), 1)
        self.assertEqual(summary["updated"], 1)

    def test_missing_sku_binding_sets_error_and_continues(self):
        self.sku_binding.unlink()

        summary = self.service.sync_orders_for_shop(self.shop, limit=10)

        self.assertEqual(summary["errors"], 1)
        order_binding = self.env["tiktok.order.binding"].search([("shop_id", "=", self.shop.id)], limit=1)
        self.assertEqual(order_binding.sync_status, "error")
        self.assertFalse(order_binding.sale_order_id)

    def test_cancelled_tiktok_order_cancels_draft_sale_order(self):
        self.service.sync_orders_for_shop(self.shop, limit=10)
        order_binding = self.env["tiktok.order.binding"].search([("shop_id", "=", self.shop.id)], limit=1)
        self.assertEqual(order_binding.sale_order_id.state, "draft")

        with patch.object(TikTokService, "get_order_detail", autospec=True) as get_order_detail:
            with patch.object(TikTokService, "search_orders", autospec=True) as search_orders:
                search_orders.return_value = {
                    "orders": [{"id": "order_001", "status": "CANCELLED"}],
                    "next_page_token": "",
                    "raw_response": {},
                }
                get_order_detail.return_value = {
                    "orders": [self._mock_order_detail(status="CANCELLED")],
                    "raw_response": {},
                }
                self.service.sync_orders_for_shop(self.shop, limit=10, force_update_existing=True)

        self.assertEqual(order_binding.sale_order_id.state, "cancel")
        self.assertEqual(order_binding.state, "cancelled")

    def test_confirmed_sale_order_keeps_existing_lines_on_resync(self):
        self.shop.auto_confirm_sale_order = True
        self.service.sync_orders_for_shop(self.shop, limit=10)
        order_binding = self.env["tiktok.order.binding"].search([("shop_id", "=", self.shop.id)], limit=1)
        sale_order = order_binding.sale_order_id
        self.assertEqual(sale_order.state, "sale")
        original_qty = sale_order.order_line[:1].product_uom_qty

        with patch.object(TikTokService, "get_order_detail", autospec=True) as get_order_detail:
            with patch.object(TikTokService, "search_orders", autospec=True) as search_orders:
                search_orders.return_value = {
                    "orders": [{"id": "order_001", "status": "AWAITING_SHIPMENT"}],
                    "next_page_token": "",
                    "raw_response": {},
                }
                get_order_detail.return_value = {
                    "orders": [self._mock_order_detail(quantity=5)],
                    "raw_response": {},
                }
                self.service.sync_orders_for_shop(self.shop, limit=10, force_update_existing=False)

        self.assertEqual(sale_order.order_line[:1].product_uom_qty, original_qty)
        self.assertTrue(order_binding.warning_message)

    def test_completed_order_auto_confirms_even_when_shop_auto_confirm_disabled(self):
        with patch.object(TikTokService, "get_order_detail", autospec=True) as get_order_detail:
            with patch.object(TikTokService, "search_orders", autospec=True) as search_orders:
                search_orders.return_value = {
                    "orders": [{"id": "order_001", "status": "COMPLETED"}],
                    "next_page_token": "",
                    "raw_response": {},
                }
                get_order_detail.return_value = {
                    "orders": [self._mock_order_detail(status="COMPLETED")],
                    "raw_response": {},
                }
                self.service.sync_orders_for_shop(self.shop, limit=10)

        order_binding = self.env["tiktok.order.binding"].search([("shop_id", "=", self.shop.id)], limit=1)
        self.assertEqual(order_binding.state, "completed")
        self.assertEqual(order_binding.sale_order_id.state, "sale")

    def test_pagination_syncs_multiple_orders(self):
        second_product = self.env["product.product"].create(
            {
                "name": "Mapped TikTok Variant 2",
                "default_code": "SELLER-SKU-2",
                "list_price": 200000,
                "categ_id": self.category.id,
            }
        )
        self.env["tiktok.sku.binding"].create(
            {
                "product_binding_id": self.binding.id,
                "product_id": second_product.id,
                "tiktok_sku_id": "sku_002",
                "seller_sku": "SELLER-SKU-2",
                "tiktok_warehouse_id": self.sku_binding.tiktok_warehouse_id.id,
            }
        )

        with patch.object(TikTokService, "search_orders", autospec=True) as search_orders:
            with patch.object(TikTokService, "get_order_detail", autospec=True) as get_order_detail:
                search_orders.side_effect = [
                    {
                        "orders": [{"id": "order_001", "status": "AWAITING_SHIPMENT"}],
                        "next_page_token": "page_2",
                        "raw_response": {},
                    },
                    {
                        "orders": [{"id": "order_002", "status": "AWAITING_SHIPMENT"}],
                        "next_page_token": "",
                        "raw_response": {},
                    },
                ]
                get_order_detail.side_effect = [
                    {"orders": [self._mock_order_detail()], "raw_response": {}},
                    {
                        "orders": [
                            dict(
                                self._mock_order_detail(),
                                id="order_002",
                                order_id="order_002",
                                line_items=[
                                    {
                                        "id": "order_line_002",
                                        "product_id": "prod_002",
                                        "sku_id": "sku_002",
                                        "seller_sku": "SELLER-SKU-2",
                                        "quantity": 1,
                                        "sale_price": "200000.00",
                                        "subtotal": "200000.00",
                                    }
                                ],
                            )
                        ],
                        "raw_response": {},
                    },
                ]

                summary = self.service.sync_orders_for_shop(self.shop, limit=10, force_update_existing=True)

        self.assertEqual(summary["created"], 2)
        self.assertEqual(self.env["tiktok.order.binding"].search_count([("shop_id", "=", self.shop.id)]), 2)
