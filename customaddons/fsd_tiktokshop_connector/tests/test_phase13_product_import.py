# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase13ProductImport(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Import Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "import-key",
                "app_secret": "import-secret",
            }
        )
        self.shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Import Shop",
                "config_id": self.config.id,
                "shop_id": "9001",
                "shop_cipher": "import-shop-cipher",
                "access_token": "import-token",
                "state": "authorized",
            }
        )
        self.service = TikTokService(self.env, self.config, shop=self.shop)
        self.service.sync_category_tree(self.shop)
        self.service.sync_warehouses(self.shop)
        self.category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "110")],
            limit=1,
        )
        self.product_category = self.env["product.category"].create({"name": "TikTok Import Category"})

    def _create_product(self, name, default_code=None, barcode=None):
        product = self.env["product.template"].create(
            {
                "name": name,
                "type": "consu",
                "categ_id": self.product_category.id,
                "list_price": 199000,
                "barcode": barcode,
                "default_code": default_code,
            }
        )
        variant = product.product_variant_id
        if default_code:
            variant.default_code = default_code
        if barcode:
            variant.barcode = barcode
        return product, variant

    def _run_import(self, search_rows, product_details):
        def _get_detail(_service, _shop, product_id):
            detail = product_details.get(product_id)
            if isinstance(detail, Exception):
                raise detail
            return detail

        with patch.object(TikTokService, "_search_tiktok_products", autospec=True, return_value=search_rows):
            with patch.object(TikTokService, "_get_tiktok_product_detail", autospec=True, side_effect=_get_detail):
                return self.service.import_products_for_shop(self.shop)

    def test_get_product_returns_normalized_payload(self):
        result = self.service.get_product("prod_001")

        self.assertEqual(result["product"]["id"], "prod_001")
        self.assertEqual(result["product"]["status"], "ACTIVATE")
        self.assertIn("raw_response", result)

    def test_import_matches_by_seller_sku_and_creates_binding(self):
        product, variant = self._create_product("Seller SKU Product", default_code="MATCH-SKU")
        batch = self._run_import(
            [{"id": "prod_match_1"}],
            {
                "prod_match_1": {
                    "id": "prod_match_1",
                    "title": "Imported Product",
                    "status": "ACTIVATE",
                    "audit_status": "APPROVED",
                    "category_id": "110",
                    "skus": [
                        {
                            "id": "sku_match_1",
                            "seller_sku": "MATCH-SKU",
                            "sku_name": "Default",
                            "barcode": "BC-MATCH-1",
                            "price": {"amount": "199000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 8}],
                        }
                    ],
                }
            },
        )

        binding = self.env["tiktok.product.binding"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_product_id", "=", "prod_match_1")],
            limit=1,
        )
        self.assertEqual(batch.state, "done")
        self.assertEqual(batch.created_bindings, 1)
        self.assertEqual(binding.product_tmpl_id, product)
        self.assertEqual(binding.tiktok_title, "Imported Product")
        self.assertEqual(binding.import_state, "imported")
        self.assertEqual(binding.tiktok_category_id, self.category)
        self.assertIn("Imported Product", binding.last_tiktok_product_data)
        sku_binding = binding.sku_binding_ids.filtered(lambda line: line.product_id == variant)[:1]
        self.assertTrue(sku_binding)
        self.assertEqual(sku_binding.tiktok_sku_id, "sku_match_1")
        self.assertEqual(sku_binding.last_synced_qty, 8)
        self.assertEqual(sku_binding.last_synced_price, 199000.0)

    def test_import_uses_barcode_fallback_when_seller_sku_missing(self):
        product, variant = self._create_product("Barcode Product", barcode="BC-FALLBACK")
        batch = self._run_import(
            [{"id": "prod_barcode_1"}],
            {
                "prod_barcode_1": {
                    "id": "prod_barcode_1",
                    "title": "Barcode Import",
                    "status": "DRAFT",
                    "audit_status": "PENDING",
                    "category_id": "110",
                    "skus": [
                        {
                            "id": "sku_barcode_1",
                            "seller_sku": "",
                            "sku_name": "Fallback",
                            "barcode": "BC-FALLBACK",
                        }
                    ],
                }
            },
        )

        self.assertEqual(batch.created_bindings, 1)
        binding = self.env["tiktok.product.binding"].search([("tiktok_product_id", "=", "prod_barcode_1")], limit=1)
        sku_binding = binding.sku_binding_ids.filtered(lambda line: line.product_id == variant)[:1]
        self.assertTrue(sku_binding)
        self.assertEqual(sku_binding.import_state, "imported")
        line = self.env["tiktok.product.import.line"].search([("batch_id", "=", batch.id)], limit=1)
        self.assertEqual(line.match_method, "barcode")

    def test_empty_seller_sku_without_barcode_creates_need_mapping_line(self):
        batch = self._run_import(
            [{"id": "prod_need_mapping_1"}],
            {
                "prod_need_mapping_1": {
                    "id": "prod_need_mapping_1",
                    "title": "Need Mapping Product",
                    "status": "DRAFT",
                    "audit_status": "PENDING",
                    "category_id": "110",
                    "skus": [{"id": "sku_need_mapping_1", "seller_sku": "", "sku_name": "Unknown"}],
                }
            },
        )

        self.assertFalse(self.env["tiktok.product.binding"].search([("tiktok_product_id", "=", "prod_need_mapping_1")]))
        line = self.env["tiktok.product.import.line"].search([("batch_id", "=", batch.id)], limit=1)
        self.assertEqual(line.state, "need_mapping")
        self.assertEqual(line.match_method, "none")

    def test_duplicate_default_code_does_not_auto_match(self):
        self._create_product("Dup 1", default_code="DUP-SKU")
        self._create_product("Dup 2", default_code="DUP-SKU")

        batch = self._run_import(
            [{"id": "prod_dup_1"}],
            {
                "prod_dup_1": {
                    "id": "prod_dup_1",
                    "title": "Duplicate SKU Product",
                    "status": "ACTIVATE",
                    "audit_status": "APPROVED",
                    "category_id": "110",
                    "skus": [{"id": "sku_dup_1", "seller_sku": "DUP-SKU", "sku_name": "Dup"}],
                }
            },
        )

        line = self.env["tiktok.product.import.line"].search([("batch_id", "=", batch.id)], limit=1)
        self.assertEqual(line.state, "need_mapping")
        self.assertIn("multiple Odoo variants", line.error)

    def test_product_matching_multiple_templates_creates_need_mapping_lines(self):
        self._create_product("Template A", default_code="TPL-A")
        self._create_product("Template B", default_code="TPL-B")

        batch = self._run_import(
            [{"id": "prod_multi_tmpl"}],
            {
                "prod_multi_tmpl": {
                    "id": "prod_multi_tmpl",
                    "title": "Multi Template Product",
                    "status": "ACTIVATE",
                    "audit_status": "APPROVED",
                    "category_id": "110",
                    "skus": [
                        {"id": "sku_multi_a", "seller_sku": "TPL-A", "sku_name": "A"},
                        {"id": "sku_multi_b", "seller_sku": "TPL-B", "sku_name": "B"},
                    ],
                }
            },
        )

        lines = self.env["tiktok.product.import.line"].search([("batch_id", "=", batch.id)])
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(line.state == "need_mapping" for line in lines))
        self.assertTrue(all("multiple Odoo templates" in (line.error or "") for line in lines))

    def test_import_is_idempotent_for_binding_and_sku(self):
        product, variant = self._create_product("Idempotent Product", default_code="IDEMP-SKU")
        search_rows = [{"id": "prod_idempotent_1"}]
        details = {
            "prod_idempotent_1": {
                "id": "prod_idempotent_1",
                "title": "Idempotent Import",
                "status": "ACTIVATE",
                "audit_status": "APPROVED",
                "category_id": "110",
                "skus": [{"id": "sku_idempotent_1", "seller_sku": "IDEMP-SKU", "sku_name": "Only"}],
            }
        }

        first_batch = self._run_import(search_rows, details)
        second_batch = self._run_import(search_rows, details)

        bindings = self.env["tiktok.product.binding"].search(
            [("shop_id", "=", self.shop.id), ("product_tmpl_id", "=", product.id)]
        )
        sku_bindings = self.env["tiktok.sku.binding"].search(
            [("shop_id", "=", self.shop.id), ("product_id", "=", variant.id)]
        )
        self.assertEqual(first_batch.created_bindings, 1)
        self.assertEqual(second_batch.updated_bindings, 1)
        self.assertEqual(len(bindings), 1)
        self.assertEqual(len(sku_bindings), 1)

    def test_manual_mapping_creates_binding_and_sku_binding(self):
        product, variant = self._create_product("Manual Product", default_code="MANUAL-SKU")
        batch = self._run_import(
            [{"id": "prod_manual_1"}],
            {
                "prod_manual_1": {
                    "id": "prod_manual_1",
                    "title": "Manual Mapping Product",
                    "status": "DRAFT",
                    "audit_status": "PENDING",
                    "category_id": "110",
                    "skus": [{"id": "sku_manual_1", "seller_sku": "", "sku_name": "Manual"}],
                }
            },
        )

        line = self.env["tiktok.product.import.line"].search([("batch_id", "=", batch.id)], limit=1)
        line.write(
            {
                "matched_product_tmpl_id": product.id,
                "matched_product_id": variant.id,
            }
        )
        line.action_apply_mapping()

        binding = self.env["tiktok.product.binding"].search([("tiktok_product_id", "=", "prod_manual_1")], limit=1)
        sku_binding = self.env["tiktok.sku.binding"].search([("tiktok_sku_id", "=", "sku_manual_1")], limit=1)
        self.assertEqual(line.state, "imported")
        self.assertEqual(line.product_binding_id, binding)
        self.assertEqual(line.sku_binding_id, sku_binding)
        self.assertEqual(binding.product_tmpl_id, product)
        self.assertEqual(sku_binding.product_id, variant)

    def test_product_detail_error_does_not_fail_entire_batch(self):
        product, _variant = self._create_product("Good Product", default_code="GOOD-SKU")
        batch = self._run_import(
            [{"id": "prod_good_1"}, {"id": "prod_bad_1"}],
            {
                "prod_good_1": {
                    "id": "prod_good_1",
                    "title": "Good Import",
                    "status": "ACTIVATE",
                    "audit_status": "APPROVED",
                    "category_id": "110",
                    "skus": [{"id": "sku_good_1", "seller_sku": "GOOD-SKU", "sku_name": "Good"}],
                },
                "prod_bad_1": RuntimeError("boom"),
            },
        )

        binding = self.env["tiktok.product.binding"].search(
            [("shop_id", "=", self.shop.id), ("product_tmpl_id", "=", product.id)],
            limit=1,
        )
        self.assertTrue(binding)
        self.assertEqual(batch.total_products, 2)
        self.assertEqual(batch.error_count, 1)
        self.assertEqual(batch.created_bindings, 1)
        self.assertEqual(batch.state, "error")
        self.assertIn("prod_bad_1", batch.log or "")
