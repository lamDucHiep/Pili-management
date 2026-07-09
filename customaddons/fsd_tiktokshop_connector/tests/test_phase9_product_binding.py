# -*- coding: utf-8 -*-
import json

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase9ProductBinding(TransactionCase):
    PNG_1X1 = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
        "/w8AAusB9Y9l9mQAAAAASUVORK5CYII="
    )
    PNG_1X1_ALT = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADUlEQVR42mNk"
        "+M8AAwMCAO+aW3cAAAAASUVORK5CYII="
    )
    PNG_1X1_ALT_2 = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4"
        "z8DwHwAFgwJ/l7n1xQAAAABJRU5ErkJggg=="
    )
    PNG_1X1_ALT_3 = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
        "zwAAAgEBAM2XGv0AAAAASUVORK5CYII="
    )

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
        self.shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Binding Shop",
                "config_id": self.config.id,
                "shop_id": "7001",
                "shop_cipher": "binding-shop-cipher",
                "access_token": "binding-token",
                "refresh_token": "binding-refresh-token",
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
        self.service.sync_attributes_for_category(self.shop, self.category_110)
        self.service.sync_attributes_for_category(self.shop, self.category_120)
        self.service.sync_category_rules_for_category(self.shop, self.category_110)
        self.service.sync_category_rules_for_category(self.shop, self.category_120)
        self.service.sync_warehouses(self.shop)
        self.default_warehouse = self.env["tiktok.warehouse"].search([("shop_id", "=", self.shop.id)], limit=1)
        self.odoo_warehouse = self.env["stock.warehouse"].search([], limit=1)
        if self.odoo_warehouse:
            self.default_warehouse.odoo_warehouse_id = self.odoo_warehouse.id
        self.product_category = self.env["product.category"].create({"name": "TikTok Binding Category"})

    def _create_variant_attribute(self, name, values):
        return self.env["product.attribute"].create(
            {
                "name": name,
                "value_ids": [Command.create({"name": value_name}) for value_name in values],
            }
        )

    def _create_product(self, name="Binding Product Default Title", attribute=None, default_codes=None, with_image=False):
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

    def _create_variant_product_image(self, product, variant, image_suffix):
        image_variants = {
            "1": self.PNG_1X1_ALT,
            "2": self.PNG_1X1_ALT_2,
            "3": self.PNG_1X1_ALT_3,
        }
        image_value = image_variants.get(image_suffix, self.PNG_1X1_ALT)
        if "product.image" in self.env:
            ProductImage = self.env["product.image"]
            values = {
                "name": "Variant %s" % image_suffix,
                "product_tmpl_id": product.id,
                "image_1920": image_value,
            }
            if "sequence" in ProductImage._fields:
                values["sequence"] = int(image_suffix) * 10
            if "product_variant_ids" in ProductImage._fields:
                values["product_variant_ids"] = [Command.set([variant.id])]
            elif "product_variant_id" in ProductImage._fields:
                values["product_variant_id"] = variant.id
            elif "product_template_attribute_value_ids" in ProductImage._fields:
                values["product_template_attribute_value_ids"] = [
                    Command.set(variant.product_template_attribute_value_ids.ids[:1])
                ]
            return ProductImage.create(values)
        variant.image_1920 = image_value
        return variant

    def _create_binding(self, product, category=None):
        return self.env["tiktok.product.binding"].create(
            {
                "shop_id": self.shop.id,
                "product_tmpl_id": product.id,
                "tiktok_category_id": (category or self.category_110).id,
                "default_tiktok_warehouse_id": self.default_warehouse.id,
            }
        )

    def _prepare_ready_binding_for_export(self, with_variants=True):
        color = self._create_variant_attribute("Color", ["Red", "Blue"]) if with_variants else None
        size = self._create_variant_attribute("Size", ["S"]) if with_variants else None
        default_codes = ["SKU-RED", "SKU-BLUE"] if with_variants else None
        product = self._create_product(
            attribute=None,
            default_codes=default_codes,
            with_image=True,
        )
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
        binding = self._create_binding(product, category=self.category_110)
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
        binding.package_weight = 1.25
        for sku_binding in binding.sku_binding_ids:
            sku_binding.write(
                {
                    "tiktok_warehouse_id": self.default_warehouse.id,
                    "initial_quantity": 5,
                    "initial_price": 199000,
                }
            )
        return binding

    def test_create_product_binding_from_template_does_not_duplicate(self):
        product = self._create_product()
        product.write(
            {
                "tiktok_shop_id": self.shop.id,
                "tiktok_category_id": self.category_110.id,
            }
        )

        product.action_create_product_binding()
        product.action_create_product_binding()

        bindings = self.env["tiktok.product.binding"].search(
            [("shop_id", "=", self.shop.id), ("product_tmpl_id", "=", product.id)]
        )
        self.assertEqual(len(bindings), 1)

    def test_generate_sku_bindings_creates_one_binding_per_active_variant(self):
        color = self._create_variant_attribute("Color", ["Red", "Blue"])
        product = self._create_product(attribute=color, default_codes=["SKU-RED", "SKU-BLUE"])
        binding = self._create_binding(product)

        binding.action_generate_sku_bindings()

        self.assertEqual(len(binding.sku_binding_ids.filtered(lambda line: line.active)), 2)
        self.assertTrue(all(binding.sku_binding_ids.mapped("tiktok_warehouse_id")))
        self.assertEqual(
            set(binding.sku_binding_ids.mapped("tiktok_warehouse_id").ids),
            {self.default_warehouse.id},
        )

    def test_generate_sku_bindings_prefills_initial_qty_and_price_from_odoo(self):
        product_vals = {
            "name": "Stock Product",
            "default_code": "STOCK-SKU",
            "list_price": 345000,
        }
        Product = self.env["product.product"].sudo()
        if "is_storable" in Product._fields:
            product_vals["is_storable"] = True
        elif "detailed_type" in Product._fields:
            product_vals["detailed_type"] = "product"
        elif "type" in Product._fields:
            product_vals["type"] = "product"
        product_variant = Product.create(product_vals)
        product = product_variant.product_tmpl_id
        if self.odoo_warehouse:
            self.env["stock.quant"].sudo()._update_available_quantity(
                product_variant,
                self.odoo_warehouse.lot_stock_id,
                9.0,
            )
        binding = self._create_binding(product)

        binding.action_generate_sku_bindings()

        sku_binding = binding.sku_binding_ids[:1]
        self.assertEqual(sku_binding.initial_quantity, int(round(product_variant.free_qty or 0.0)))
        self.assertEqual(sku_binding.initial_price, 345000)

    def test_rerun_sku_generation_does_not_duplicate(self):
        color = self._create_variant_attribute("Color", ["Red", "Blue"])
        product = self._create_product(attribute=color, default_codes=["SKU-RED", "SKU-BLUE"])
        binding = self._create_binding(product)

        binding.action_generate_sku_bindings()
        binding.action_generate_sku_bindings()

        self.assertEqual(len(binding.sku_binding_ids.with_context(active_test=False)), 2)

    def test_generate_sku_bindings_reuses_inactive_existing_rows(self):
        color = self._create_variant_attribute("Color", ["Red", "Blue"])
        product = self._create_product(attribute=color, default_codes=["SKU-RED", "SKU-BLUE"])
        binding = self._create_binding(product)
        binding.action_generate_sku_bindings()

        first_variant = product.product_variant_ids.sorted("id")[:1]
        existing_line = binding.sku_binding_ids.filtered(lambda line: line.product_id == first_variant)[:1]
        existing_line.write({"active": False})

        binding.action_generate_sku_bindings()

        all_lines = self.env["tiktok.sku.binding"].with_context(active_test=False).search(
            [("product_binding_id", "=", binding.id), ("product_id", "=", first_variant.id)]
        )
        self.assertEqual(len(all_lines), 1)
        self.assertTrue(all_lines.active)

    def test_generate_sku_bindings_backfills_default_warehouse_when_empty(self):
        product = self._create_product()
        binding = self._create_binding(product)
        binding.action_generate_sku_bindings()
        sku_binding = binding.sku_binding_ids[:1]
        sku_binding.tiktok_warehouse_id = False

        binding.action_generate_sku_bindings()

        self.assertEqual(sku_binding.tiktok_warehouse_id, self.default_warehouse)

    def test_selecting_category_generates_required_product_attribute_lines(self):
        product = self._create_product()
        binding = self._create_binding(product, category=self.category_110)

        required_attributes = binding.attribute_line_ids.filtered(lambda line: line.is_required)
        self.assertTrue(required_attributes)
        self.assertEqual(required_attributes.mapped("attribute_id.tiktok_attribute_id"), ["A100"])

    def test_rerun_attribute_line_generation_does_not_duplicate(self):
        product = self._create_product()
        binding = self._create_binding(product, category=self.category_110)

        binding.action_generate_attribute_lines()
        binding.action_generate_attribute_lines()

        lines = binding.attribute_line_ids.with_context(active_test=False).filtered(
            lambda line: line.attribute_id.attribute_scope != "sales"
        )
        self.assertEqual(len(lines), 1)

    def test_required_attribute_without_value_fails_validation(self):
        product = self._create_product()
        binding = self._create_binding(product, category=self.category_110)

        with self.assertRaisesRegex(UserError, "Required TikTok attribute"):
            binding.action_validate_mapping()

    def test_required_attribute_with_manual_value_passes_validation(self):
        product = self._create_product()
        binding = self._create_binding(product, category=self.category_110)
        brand_line = binding.attribute_line_ids.filtered(lambda line: line.attribute_id.tiktok_attribute_id == "A100")[:1]
        brand_line.write({"mapping_type": "manual", "manual_value": "Pili Brand"})

        binding.action_validate_mapping()

        self.assertEqual(binding.sync_state, "ready")

    def test_sales_attribute_mapping_requires_odoo_attribute_on_template(self):
        color = self._create_variant_attribute("Color", ["Red", "Blue"])
        size = self._create_variant_attribute("Size", ["S"])
        material = self._create_variant_attribute("Material", ["Cotton", "Linen"])
        product = self._create_product(default_codes=["SKU-RED", "SKU-BLUE"])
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
                            "value_ids": [Command.set(size.value_ids.ids[:1])],
                        }
                    ),
                ]
            }
        )
        for variant, code in zip(product.product_variant_ids.sorted("id"), ["SKU-RED", "SKU-BLUE"]):
            variant.default_code = code
        binding = self._create_binding(product, category=self.category_110)
        brand_line = binding.attribute_line_ids.filtered(lambda line: line.attribute_id.tiktok_attribute_id == "A100")[:1]
        brand_line.write({"mapping_type": "manual", "manual_value": "Pili Brand"})
        color_mapping = binding.sales_attribute_mapping_ids.filtered(
            lambda line: line.tiktok_attribute_id.tiktok_attribute_id == "A110"
        )[:1]
        with self.assertRaises(ValidationError):
            color_mapping.write({"odoo_attribute_id": material.id})

        color_mapping.write({"odoo_attribute_id": color.id})
        binding.action_generate_sku_bindings()
        binding.action_validate_mapping()
        self.assertEqual(binding.sync_state, "ready")

    def test_duplicate_seller_sku_within_binding_fails_validation(self):
        color = self._create_variant_attribute("Color", ["Red", "Blue"])
        size = self._create_variant_attribute("Size", ["S"])
        product = self._create_product(default_codes=["SKU-DUP", "SKU-DUP"])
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
        for variant in product.product_variant_ids:
            variant.default_code = "SKU-DUP"
        binding = self._create_binding(product, category=self.category_110)
        brand_line = binding.attribute_line_ids.filtered(lambda line: line.attribute_id.tiktok_attribute_id == "A100")[:1]
        brand_line.write({"mapping_type": "manual", "manual_value": "Pili Brand"})
        color_mapping = binding.sales_attribute_mapping_ids.filtered(
            lambda line: line.tiktok_attribute_id.tiktok_attribute_id == "A110"
        )[:1]
        color_mapping.write({"odoo_attribute_id": color.id})
        binding.action_generate_sku_bindings()

        with self.assertRaisesRegex(UserError, "Seller SKU"):
            binding.action_validate_mapping()

    def test_category_change_resets_mapping_safely(self):
        product = self._create_product()
        binding = self._create_binding(product, category=self.category_110)
        brand_line = binding.attribute_line_ids.filtered(lambda line: line.attribute_id.tiktok_attribute_id == "A100")[:1]
        brand_line.write({"mapping_type": "manual", "manual_value": "Pili Brand"})

        binding.write({"tiktok_category_id": self.category_120.id})

        active_line_ids = binding.attribute_line_ids.filtered(lambda line: line.active).mapped("attribute_id.tiktok_attribute_id")
        self.assertIn("A210", active_line_ids)
        self.assertNotIn("A100", active_line_ids)
        self.assertEqual(binding.sync_state, "need_mapping")

    def test_product_with_single_variant_still_creates_one_sku_binding(self):
        product = self._create_product()
        binding = self._create_binding(product, category=self.category_110)

        binding.action_generate_sku_bindings()

        self.assertEqual(len(binding.sku_binding_ids.filtered(lambda line: line.active)), 1)

    def test_validate_for_export_requires_product_image(self):
        binding = self._prepare_ready_binding_for_export()
        binding.product_tmpl_id.image_1920 = False

        with self.assertRaisesRegex(UserError, "At least one product image"):
            binding.action_validate_for_export()
        self.assertEqual(binding.sync_state, "error")

    def test_validate_for_export_requires_description(self):
        binding = self._prepare_ready_binding_for_export()
        binding.write({"tiktok_description": False})
        binding.product_tmpl_id.write({"description_sale": False, "description": False})

        with self.assertRaisesRegex(UserError, "Product description is required"):
            binding.action_validate_for_export()
        self.assertEqual(binding.sync_state, "error")

    def test_validate_for_export_requires_title_min_length(self):
        binding = self._prepare_ready_binding_for_export()
        binding.write({"tiktok_title": "Too short title"})

        with self.assertRaisesRegex(UserError, "at least 25 characters"):
            binding.action_validate_for_export()
        self.assertEqual(binding.sync_state, "error")

    def test_validate_for_export_requires_title_max_length(self):
        binding = self._prepare_ready_binding_for_export()
        binding.write({"tiktok_title": "T" * 256})

        with self.assertRaisesRegex(UserError, "not exceed 255 characters"):
            binding.action_validate_for_export()
        self.assertEqual(binding.sync_state, "error")

    def test_prepare_product_images_collects_main_image(self):
        binding = self._prepare_ready_binding_for_export(with_variants=False)

        binding.action_prepare_product_images()

        self.assertEqual(len(binding.image_ids.filtered(lambda image: image.active)), 1)
        self.assertTrue(binding.image_ids[:1].odoo_attachment_id)

    def test_prepare_product_images_collects_variant_images(self):
        color = self._create_variant_attribute("Color", ["Red", "Blue"])
        product = self._create_product(
            attribute=color,
            default_codes=["SKU-RED", "SKU-BLUE"],
            with_image=True,
        )
        variant_lines = product.product_variant_ids.sorted("id")
        self._create_variant_product_image(product, variant_lines[0], "1")
        self._create_variant_product_image(product, variant_lines[1], "2")
        binding = self._create_binding(product, category=self.category_110)

        binding.action_prepare_product_images()

        active_images = binding.image_ids.filtered(lambda image: image.active).sorted("sequence")
        self.assertEqual(len(active_images), 3)
        self.assertEqual(len(active_images.filtered(lambda image: image.image_scope == "shared")), 1)
        variant_images = active_images.filtered(lambda image: image.image_scope == "variant")
        self.assertEqual(len(variant_images), 2)
        self.assertTrue(all(variant_images.mapped("product_variant_ids")))

    def test_preview_create_payload_uses_external_identifiers(self):
        binding = self._prepare_ready_binding_for_export()

        binding.action_prepare_product_images()
        binding.action_upload_product_images()
        binding.action_preview_create_payload()

        payload = json.loads(binding.last_create_payload)
        self.assertEqual(payload["save_mode"], "AS_DRAFT")
        self.assertEqual(payload["category_id"], "110")
        self.assertEqual(payload["skus"][0]["inventory"][0]["warehouse_id"], self.default_warehouse.tiktok_warehouse_id)
        self.assertNotIn('"product_binding_id"', binding.last_create_payload)
        self.assertNotIn('"binding_id"', binding.last_create_payload)
        self.assertNotIn('"default_tiktok_warehouse_id"', binding.last_create_payload)

    def test_preview_create_payload_maps_variant_images_to_sales_attribute(self):
        binding = self._prepare_ready_binding_for_export()
        variant_lines = binding.product_tmpl_id.product_variant_ids.sorted("id")
        self._create_variant_product_image(binding.product_tmpl_id, variant_lines[0], "1")
        self._create_variant_product_image(binding.product_tmpl_id, variant_lines[0], "3")
        self._create_variant_product_image(binding.product_tmpl_id, variant_lines[1], "2")

        binding.action_prepare_product_images()
        binding.action_upload_product_images()
        binding.action_preview_create_payload()

        payload = json.loads(binding.last_create_payload)
        sku_payloads = {item["seller_sku"]: item for item in payload["skus"]}
        red_attributes = sku_payloads["SKU-RED"]["sales_attributes"]
        blue_attributes = sku_payloads["SKU-BLUE"]["sales_attributes"]
        self.assertNotIn("sku_img", sku_payloads["SKU-RED"])
        self.assertNotIn("sku_img", sku_payloads["SKU-BLUE"])
        self.assertNotIn("supplementary_images", sku_payloads["SKU-RED"])
        self.assertNotIn("supplementary_sku_images", sku_payloads["SKU-RED"])
        red_color_attribute = next(item for item in red_attributes if item["value_name"] == "Red")
        blue_color_attribute = next(item for item in blue_attributes if item["value_name"] == "Blue")
        self.assertIn("sku_img", red_color_attribute)
        self.assertIn("sku_img", blue_color_attribute)
        self.assertTrue(red_color_attribute["sku_img"]["uri"])
        self.assertTrue(blue_color_attribute["sku_img"]["uri"])
        self.assertEqual(red_color_attribute["value_id"], "RED")
        self.assertEqual(blue_color_attribute["value_id"], "BLUE")

    def test_preview_create_payload_reuses_color_image_for_all_sizes(self):
        color = self._create_variant_attribute("Color", ["Red", "Blue"])
        size = self._create_variant_attribute("Size", ["S", "M"])
        product = self._create_product(
            default_codes=["SKU-RED-S", "SKU-RED-M", "SKU-BLUE-S", "SKU-BLUE-M"],
            with_image=True,
        )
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
        for variant, code in zip(product.product_variant_ids.sorted("id"), ["SKU-RED-S", "SKU-RED-M", "SKU-BLUE-S", "SKU-BLUE-M"]):
            variant.default_code = code
        red_variants = product.product_variant_ids.filtered(
            lambda item: any(value.name == "Red" for value in item.product_template_attribute_value_ids)
        ).sorted("id")
        blue_variants = product.product_variant_ids.filtered(
            lambda item: any(value.name == "Blue" for value in item.product_template_attribute_value_ids)
        ).sorted("id")
        for variant in red_variants:
            self._create_variant_product_image(product, variant, "1")
        for variant in blue_variants:
            self._create_variant_product_image(product, variant, "2")
        binding = self._create_binding(product, category=self.category_110)
        brand_line = binding.attribute_line_ids.filtered(lambda line: line.attribute_id.tiktok_attribute_id == "A100")[:1]
        brand_line.write({"mapping_type": "manual", "manual_value": "Pili Brand"})
        binding.sales_attribute_mapping_ids.filtered(
            lambda line: line.tiktok_attribute_id.tiktok_attribute_id == "A110"
        )[:1].write({"odoo_attribute_id": color.id})
        binding.sales_attribute_mapping_ids.filtered(
            lambda line: line.tiktok_attribute_id.tiktok_attribute_id == "A120"
        )[:1].write({"odoo_attribute_id": size.id})
        binding.action_generate_sku_bindings()
        binding.package_weight = 1.25
        for sku_binding in binding.sku_binding_ids:
            sku_binding.write(
                {
                    "tiktok_warehouse_id": self.default_warehouse.id,
                    "initial_quantity": 5,
                    "initial_price": 199000,
                }
            )

        binding.action_prepare_product_images()
        binding.action_upload_product_images()
        binding.action_preview_create_payload()

        payload = json.loads(binding.last_create_payload)
        sku_payloads = {item["seller_sku"]: item for item in payload["skus"]}
        red_uris = {
            next(attr["sku_img"]["uri"] for attr in item["sales_attributes"] if attr["value_name"] == "Red")
            for key, item in sku_payloads.items()
            if key.startswith("SKU-RED")
        }
        blue_uris = {
            next(attr["sku_img"]["uri"] for attr in item["sales_attributes"] if attr["value_name"] == "Blue")
            for key, item in sku_payloads.items()
            if key.startswith("SKU-BLUE")
        }
        self.assertEqual(len(red_uris), 1)
        self.assertEqual(len(blue_uris), 1)

    def test_export_create_product_draft_sets_product_and_sku_ids(self):
        binding = self._prepare_ready_binding_for_export()

        binding.action_export_create_product_draft()

        self.assertTrue(binding.tiktok_product_id)
        self.assertEqual(binding.sync_state, "synced")
        self.assertTrue(all(binding.sku_binding_ids.mapped("tiktok_sku_id")))
        self.assertIn("AS_DRAFT", binding.last_create_payload)
        self.assertIn(binding.tiktok_product_id, binding.last_create_response)

    def test_export_create_product_draft_blocks_duplicate_export(self):
        binding = self._prepare_ready_binding_for_export()
        binding.action_export_create_product_draft()

        with self.assertRaisesRegex(UserError, "already exported"):
            binding.action_export_create_product_draft()

    def test_sync_inventory_updates_last_synced_qty(self):
        binding = self._prepare_ready_binding_for_export(with_variants=False)
        binding.action_export_create_product_draft()
        sku_binding = binding.sku_binding_ids[:1]
        binding.write({"tiktok_status": "ACTIVATE"})
        sku_binding.write({"pending_sync_qty": 7})

        sku_binding.action_sync_inventory()

        self.assertEqual(sku_binding.last_synced_qty, 7)
        self.assertEqual(sku_binding.inventory_sync_state, "synced")
        self.assertFalse(sku_binding.last_inventory_error)

    def test_sync_inventory_missing_tiktok_sku_id_fails_before_api_call(self):
        binding = self._prepare_ready_binding_for_export(with_variants=False)
        binding.action_export_create_product_draft()
        sku_binding = binding.sku_binding_ids[:1]
        binding.write({"tiktok_status": "ACTIVATE"})
        sku_binding.write({"tiktok_sku_id": False})

        with self.assertRaisesRegex(UserError, "TikTok SKU ID"):
            sku_binding.action_sync_inventory()

        self.assertEqual(sku_binding.inventory_sync_state, "error")

    def test_sync_inventory_unchanged_skips_without_force(self):
        binding = self._prepare_ready_binding_for_export(with_variants=False)
        binding.action_export_create_product_draft()
        sku_binding = binding.sku_binding_ids[:1]
        binding.write({"tiktok_status": "ACTIVATE"})
        sku_binding.write(
            {
                "tiktok_warehouse_id": False,
                "initial_quantity": 6,
                "last_synced_qty": 6,
                "inventory_sync_state": "synced",
            }
        )

        result = sku_binding._sync_inventory()

        self.assertEqual(result, "skipped")

    def test_sync_price_updates_last_synced_price(self):
        binding = self._prepare_ready_binding_for_export(with_variants=False)
        binding.action_export_create_product_draft()
        sku_binding = binding.sku_binding_ids[:1]
        binding.write({"tiktok_status": "ACTIVATE"})
        sku_binding.write({"pending_sync_price": 299000})

        sku_binding.action_sync_price()

        self.assertEqual(sku_binding.last_synced_price, 299000)
        self.assertEqual(sku_binding.price_sync_state, "synced")
        self.assertFalse(sku_binding.last_price_error)

    def test_sync_price_zero_fails_before_api_call(self):
        binding = self._prepare_ready_binding_for_export(with_variants=False)
        binding.action_export_create_product_draft()
        sku_binding = binding.sku_binding_ids[:1]
        binding.write({"tiktok_status": "ACTIVATE"})
        sku_binding.write({"pending_sync_price": 0})

        with self.assertRaisesRegex(UserError, "greater than zero"):
            sku_binding.action_sync_price()

        self.assertEqual(sku_binding.price_sync_state, "error")

    def test_binding_sync_inventory_continues_after_one_sku_error(self):
        binding = self._prepare_ready_binding_for_export(with_variants=True)
        binding.action_export_create_product_draft()
        binding.write({"tiktok_status": "ACTIVATE"})
        sku_lines = binding.sku_binding_ids.sorted("id")
        sku_lines[0].write({"pending_sync_qty": 4})
        sku_lines[1].write({"tiktok_sku_id": False})

        result = binding._sync_inventory_for_skus(binding.sku_binding_ids)

        self.assertEqual(result["synced"], 1)
        self.assertEqual(result["errors"], 1)
