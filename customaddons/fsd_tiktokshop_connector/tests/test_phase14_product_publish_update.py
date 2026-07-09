# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase14PublishUpdate(TransactionCase):
    PNG_1X1 = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
        "/w8AAusB9Y9l9mQAAAAASUVORK5CYII="
    )

    def setUp(self):
        super().setUp()
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Publish Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "publish-key",
                "app_secret": "publish-secret",
                "callback_base_url": "http://localhost:9069",
            }
        )
        self.shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Publish Shop",
                "config_id": self.config.id,
                "shop_id": "7401",
                "shop_cipher": "publish-shop-cipher",
                "access_token": "publish-token",
                "refresh_token": "publish-refresh-token",
                "state": "authorized",
            }
        )
        self.service = TikTokService(self.env, self.config, shop=self.shop)
        self.service.sync_category_tree(self.shop)
        self.category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "110")],
            limit=1,
        )
        self.service.sync_attributes_for_category(self.shop, self.category)
        self.service.sync_category_rules_for_category(self.shop, self.category)
        self.service.sync_warehouses(self.shop)
        self.default_warehouse = self.env["tiktok.warehouse"].search([("shop_id", "=", self.shop.id)], limit=1)
        self.odoo_warehouse = self.env["stock.warehouse"].search([], limit=1)
        if self.odoo_warehouse:
            self.default_warehouse.odoo_warehouse_id = self.odoo_warehouse.id
        self.product_category = self.env["product.category"].create({"name": "TikTok Publish Category"})

    def _create_variant_attribute(self, name, values):
        return self.env["product.attribute"].create(
            {
                "name": name,
                "value_ids": [Command.create({"name": value_name}) for value_name in values],
            }
        )

    def _create_product(self, name="Publish Product Default Title", attribute=None, default_codes=None, with_image=False):
        values = {
            "name": name,
            "type": "consu",
            "categ_id": self.product_category.id,
            "list_price": 199000,
            "description_sale": "%s sale description" % name,
            "description": "%s internal description" % name,
        }
        if attribute:
            values["attribute_line_ids"] = [
                Command.create(
                    {
                        "attribute_id": attribute.id,
                        "value_ids": [Command.set(attribute.value_ids.ids)],
                    }
                )
            ]
        if with_image:
            values["image_1920"] = self.PNG_1X1
        product = self.env["product.template"].create(values)
        if default_codes:
            for variant, code in zip(product.product_variant_ids.sorted("id"), default_codes):
                variant.default_code = code
        elif len(product.product_variant_ids) == 1:
            product.product_variant_id.default_code = "%s-SKU" % product.id
        return product

    def _create_binding(self, product):
        return self.env["tiktok.product.binding"].create(
            {
                "shop_id": self.shop.id,
                "product_tmpl_id": product.id,
                "tiktok_category_id": self.category.id,
                "default_tiktok_warehouse_id": self.default_warehouse.id,
            }
        )

    def _prepare_ready_binding(self, with_variants=True):
        color = self._create_variant_attribute("Color", ["Red", "Blue"]) if with_variants else None
        size = self._create_variant_attribute("Size", ["S"]) if with_variants else None
        default_codes = ["PUB-RED", "PUB-BLUE"] if with_variants else None
        product = self._create_product(attribute=None, default_codes=default_codes, with_image=True)
        if with_variants:
            product.write(
                {
                    "attribute_line_ids": [
                        Command.create(
                            {
                                "attribute_id": color.id,
                                "value_ids": [Command.set(color.value_ids.ids)],
                            }
                        ),
                        Command.create(
                            {
                                "attribute_id": size.id,
                                "value_ids": [Command.set(size.value_ids.ids)],
                            }
                        ),
                    ]
                }
            )
            for variant, code in zip(product.product_variant_ids.sorted("id"), default_codes):
                variant.default_code = code
        binding = self._create_binding(product)
        brand_line = binding.attribute_line_ids.filtered(lambda line: line.attribute_id.tiktok_attribute_id == "A100")[:1]
        brand_line.write({"mapping_type": "manual", "manual_value": "Pili Brand"})
        if with_variants:
            color_mapping = binding.sales_attribute_mapping_ids.filtered(
                lambda line: line.tiktok_attribute_id.tiktok_attribute_id == "A110"
            )[:1]
            color_mapping.write({"odoo_attribute_id": color.id})
            size_mapping = binding.sales_attribute_mapping_ids.filtered(
                lambda line: line.tiktok_attribute_id.tiktok_attribute_id == "A120"
            )[:1]
            size_mapping.write({"odoo_attribute_id": size.id})
        binding.action_generate_sku_bindings()
        binding.package_weight = 1.5
        for sku_binding in binding.sku_binding_ids:
            sku_binding.write(
                {
                    "tiktok_warehouse_id": self.default_warehouse.id,
                    "initial_quantity": 5,
                    "initial_price": 199000,
                }
            )
        return binding

    def test_publish_product_without_tiktok_id_creates_live_listing(self):
        binding = self._prepare_ready_binding(with_variants=False)

        with patch.object(TikTokService, "create_product", autospec=True) as create_product:
            create_product.return_value = {
                "data": {
                    "product_id": "prod_live_001",
                    "status": "PENDING",
                    "audit_status": "PENDING",
                    "skus": [{"seller_sku": binding.sku_binding_ids[:1].seller_sku, "sku_id": "sku_live_001"}],
                }
            }

            binding.action_publish_to_tiktok()

        create_product.assert_called_once()
        self.assertEqual(binding.tiktok_product_id, "prod_live_001")
        self.assertEqual(binding.state, "pending_review")
        self.assertEqual(binding.sync_status, "synced")
        self.assertEqual(binding.sku_binding_ids[:1].tiktok_sku_id, "sku_live_001")
        self.assertTrue(binding.last_export_at)

    def test_publish_existing_draft_activates_instead_of_creating_duplicate(self):
        binding = self._prepare_ready_binding(with_variants=False)
        binding.action_export_create_product_draft()
        original_product_id = binding.tiktok_product_id

        with patch.object(TikTokService, "activate_product", autospec=True) as activate_product:
            activate_product.return_value = {"data": {"status": "PENDING", "audit_status": "PENDING"}}
            binding.action_publish_to_tiktok()

        activate_product.assert_called_once()
        self.assertEqual(binding.tiktok_product_id, original_product_id)
        self.assertEqual(binding.state, "pending_review")

    def test_update_product_with_changed_payload_calls_partial_edit(self):
        binding = self._prepare_ready_binding(with_variants=False)
        binding.action_export_create_product_draft()
        binding.write(
            {
                "state": "active",
                "sync_status": "need_update",
                "last_payload_json": "{}",
                "tiktok_title": "Updated TikTok Title For Shop",
            }
        )

        with patch.object(TikTokService, "get_product", autospec=True) as get_product:
            with patch.object(TikTokService, "partial_edit_product", autospec=True) as partial_edit:
                get_product.side_effect = [
                    {"product": {"id": binding.tiktok_product_id, "status": "ACTIVATE", "audit_status": "APPROVED"}},
                    {"product": {"id": binding.tiktok_product_id, "status": "PENDING", "audit_status": "PENDING"}},
                ]
                partial_edit.return_value = {"data": {"status": "PENDING", "audit_status": "PENDING"}}

                binding.action_update_tiktok_product()

        partial_edit.assert_called_once()
        self.assertEqual(binding.sync_status, "synced")
        self.assertEqual(binding.state, "pending_review")
        self.assertTrue(binding.last_update_at)

    def test_update_product_without_changes_skips_api_call(self):
        binding = self._prepare_ready_binding(with_variants=False)
        binding.action_export_create_product_draft()
        payload = binding._prepare_update_product_payload()
        binding.write(
            {
                "state": "active",
                "sync_status": "need_update",
                "last_payload_json": binding._serialize_debug_payload(payload),
            }
        )

        with patch.object(TikTokService, "get_product", autospec=True) as get_product:
            with patch.object(TikTokService, "partial_edit_product", autospec=True) as partial_edit:
                get_product.return_value = {
                    "product": {"id": binding.tiktok_product_id, "status": "ACTIVATE", "audit_status": "APPROVED"}
                }

                result = binding._update_tiktok_product()

        partial_edit.assert_not_called()
        self.assertEqual(result, "skipped")
        self.assertEqual(binding.sync_status, "synced")

    def test_api_error_updates_binding_error_fields(self):
        binding = self._prepare_ready_binding(with_variants=False)
        binding.action_export_create_product_draft()
        binding.write(
            {
                "state": "active",
                "sync_status": "need_update",
                "last_payload_json": "{}",
                "tiktok_title": "Broken Update Title For Shop",
            }
        )

        with patch.object(TikTokService, "get_product", autospec=True) as get_product:
            with patch.object(TikTokService, "partial_edit_product", autospec=True) as partial_edit:
                get_product.return_value = {
                    "product": {"id": binding.tiktok_product_id, "status": "ACTIVATE", "audit_status": "APPROVED"}
                }
                partial_edit.side_effect = UserError("TikTok validation failed")

                with self.assertRaisesRegex(UserError, "TikTok validation failed"):
                    binding.action_update_tiktok_product()

        self.assertEqual(binding.sync_status, "error")
        self.assertEqual(binding.state, "sync_error")
        self.assertEqual(binding.last_error_message, "TikTok validation failed")

    def test_sync_status_maps_supported_states(self):
        binding = self._prepare_ready_binding(with_variants=False)
        binding.tiktok_product_id = "prod_status_001"
        cases = [
            ({"status": "DRAFT", "audit_status": "PENDING"}, "draft"),
            ({"status": "ACTIVATE", "audit_status": "APPROVED"}, "active"),
            ({"status": "FREEZE", "audit_status": "APPROVED"}, "platform_deactivated"),
            ({"status": "SELLER_DEACTIVATED", "audit_status": "APPROVED"}, "seller_deactivated"),
            ({"status": "DELETED", "audit_status": "APPROVED"}, "deleted"),
            ({"status": "ACTIVATE", "audit_status": "REJECTED", "reject_reason": "Bad title"}, "rejected"),
        ]

        for payload, expected_state in cases:
            with self.subTest(expected_state=expected_state):
                with patch.object(TikTokService, "get_product", autospec=True, return_value={"product": dict({"id": binding.tiktok_product_id}, **payload)}):
                    binding.action_sync_tiktok_status()
                self.assertEqual(binding.state, expected_state)

    def test_publish_validation_stops_before_api_call(self):
        product = self._create_product(with_image=False)
        binding = self._create_binding(product)

        with patch.object(TikTokService, "create_product", autospec=True) as create_product:
            with self.assertRaises(UserError):
                binding.action_publish_to_tiktok()

        create_product.assert_not_called()
