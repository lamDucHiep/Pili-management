# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase5CategoryListing(TransactionCase):
    def setUp(self):
        super().setUp()
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok Category Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "category-key",
                "app_secret": "category-secret",
                "callback_base_url": "http://localhost:9069",
            }
        )
        self.shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Category Shop",
                "config_id": self.config.id,
                "shop_id": "3001",
                "shop_cipher": "category-shop-cipher",
                "access_token": "category-token",
                "refresh_token": "category-refresh-token",
                "state": "authorized",
            }
        )
        self.product_category = self.env["product.category"].create(
            {
                "name": "TikTok Test Category",
            }
        )
        self.service = TikTokService(self.env, self.config, shop=self.shop)

    def _make_product(self, **values):
        base_values = {
            "name": "TikTok Test Product",
            "type": "consu",
            "categ_id": self.product_category.id,
        }
        base_values.update(values)
        return self.env["product.template"].new(base_values)

    def _create_variant_attribute_setup(self, name="Color", values=None):
        values = values or ["Red", "Blue"]
        odoo_attribute = self.env["product.attribute"].create(
            {
                "name": name,
                "value_ids": [
                    Command.create({"name": value_name})
                    for value_name in values
                ],
            }
        )
        return odoo_attribute

    def _add_shirt_sales_attribute_mappings(self, leaf_category, include_attribute_lines=False):
        odoo_color = self._create_variant_attribute_setup("Color", ["Red", "Blue"])
        odoo_size = self._create_variant_attribute_setup("Size", ["S"])
        tiktok_color = leaf_category.attribute_ids.filtered(
            lambda item: item.tiktok_attribute_id == "A110"
        )[:1]
        tiktok_size = leaf_category.attribute_ids.filtered(
            lambda item: item.tiktok_attribute_id == "A120"
        )[:1]
        self.env["tiktok.attribute.mapping"].create(
            {
                "shop_id": self.shop.id,
                "odoo_attribute_id": odoo_color.id,
                "tiktok_attribute_id": tiktok_color.id,
            }
        )
        self.env["tiktok.attribute.mapping"].create(
            {
                "shop_id": self.shop.id,
                "odoo_attribute_id": odoo_size.id,
                "tiktok_attribute_id": tiktok_size.id,
            }
        )
        attribute_line_commands = []
        if include_attribute_lines:
            attribute_line_commands = [
                Command.create(
                    {
                        "attribute_id": odoo_color.id,
                        "value_ids": [Command.set(odoo_color.value_ids.ids)],
                    }
                ),
                Command.create(
                    {
                        "attribute_id": odoo_size.id,
                        "value_ids": [Command.set(odoo_size.value_ids.ids)],
                    }
                ),
            ]
        return odoo_color, odoo_size, attribute_line_commands

    def test_sync_mock_category_tree_creates_records(self):
        result = self.service.sync_category_tree(self.shop)
        categories = self.env["tiktok.category"].search([("shop_id", "=", self.shop.id)])

        self.assertEqual(result["count"], 3)
        self.assertEqual(len(categories), 3)
        self.assertEqual(set(categories.mapped("tiktok_category_id")), {"100", "110", "120"})

    def test_sync_category_tree_is_idempotent(self):
        self.service.sync_category_tree(self.shop)
        second_result = self.service.sync_category_tree(self.shop)
        categories = self.env["tiktok.category"].search([("shop_id", "=", self.shop.id)])

        self.assertEqual(second_result["count"], 3)
        self.assertEqual(len(categories), 3)

    def test_product_cannot_push_without_leaf_category(self):
        self.service.sync_category_tree(self.shop)
        parent_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "100")],
            limit=1,
        )
        product = self._make_product(
            tiktok_shop_id=self.shop.id,
            tiktok_category_id=parent_category.id,
        )

        with self.assertRaisesRegex(UserError, "leaf category"):
            self.service.validate_product_listing(product)

    def test_product_cannot_push_when_required_attribute_missing(self):
        self.service.sync_category_tree(self.shop)
        leaf_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "110")],
            limit=1,
        )
        self.service.sync_category_attributes(leaf_category)
        _, _, attribute_line_commands = self._add_shirt_sales_attribute_mappings(
            leaf_category,
            include_attribute_lines=True,
        )
        product = self._make_product(
            tiktok_shop_id=self.shop.id,
            tiktok_category_id=leaf_category.id,
            attribute_line_ids=attribute_line_commands,
        )

        with self.assertRaisesRegex(UserError, "required TikTok attributes are missing"):
            self.service.validate_product_listing(product)

    def test_onchange_category_auto_populates_required_attribute_lines(self):
        self.service.sync_category_tree(self.shop)
        leaf_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "120")],
            limit=1,
        )
        product = self._make_product(
            tiktok_shop_id=self.shop.id,
            tiktok_category_id=leaf_category.id,
        )

        product._onchange_tiktok_category_setup()

        self.assertFalse(product.tiktok_attribute_line_ids)

    def test_validation_auto_syncs_attributes_before_checking_required_lines(self):
        self.service.sync_category_tree(self.shop)
        leaf_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "120")],
            limit=1,
        )
        self.assertFalse(leaf_category.attribute_ids)
        odoo_size = self._create_variant_attribute_setup(name="Size", values=["36", "37"])
        product = self._make_product(
            tiktok_shop_id=self.shop.id,
            tiktok_category_id=leaf_category.id,
            attribute_line_ids=[
                Command.create(
                    {
                        "attribute_id": odoo_size.id,
                        "value_ids": [Command.set(odoo_size.value_ids.ids)],
                    }
                ),
            ],
        )

        with self.assertRaisesRegex(UserError, "Configure Odoo attribute mappings"):
            self.service.validate_product_listing(product)

        self.assertTrue(leaf_category.attribute_ids)

    def test_validation_requires_variant_attribute_mapping_for_sales_attributes(self):
        self.service.sync_category_tree(self.shop)
        leaf_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "120")],
            limit=1,
        )
        self.service.sync_category_attributes(leaf_category)
        product = self._make_product(
            tiktok_shop_id=self.shop.id,
            tiktok_category_id=leaf_category.id,
        )

        with self.assertRaisesRegex(UserError, "Configure Odoo attribute mappings"):
            self.service.validate_product_listing(product)

    def test_validation_requires_variant_lines_for_sales_attributes(self):
        self.service.sync_category_tree(self.shop)
        leaf_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "120")],
            limit=1,
        )
        self.service.sync_category_attributes(leaf_category)
        odoo_size = self._create_variant_attribute_setup(name="Size", values=["36", "37"])
        tiktok_size = leaf_category.attribute_ids.filtered(
            lambda item: item.tiktok_attribute_id == "A200"
        )[:1]
        self.env["tiktok.attribute.mapping"].create(
            {
                "shop_id": self.shop.id,
                "odoo_attribute_id": odoo_size.id,
                "tiktok_attribute_id": tiktok_size.id,
            }
        )
        product = self._make_product(
            tiktok_shop_id=self.shop.id,
            tiktok_category_id=leaf_category.id,
        )

        with self.assertRaisesRegex(UserError, "Add Odoo variant attributes"):
            self.service.validate_product_listing(product)

    def test_mock_listing_rules_return_expected_shape(self):
        self.service.sync_category_tree(self.shop)
        leaf_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "110")],
            limit=1,
        )

        rules = self.service.check_listing_prerequisites(leaf_category)

        self.assertEqual(rules["category_id"], "110")
        self.assertTrue(rules["requires_leaf_category"])
        self.assertEqual(rules["image_min_count"], 3)
        self.assertEqual(rules["required_attribute_ids"], ["A100", "A110"])
        self.assertIn("allowed_media", rules)

    def test_check_listing_rules_button_does_not_require_full_mapping(self):
        self.service.sync_category_tree(self.shop)
        leaf_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "110")],
            limit=1,
        )
        product = self.env["product.template"].create(
            {
                "name": "Listing Rule Check Product",
                "type": "consu",
                "categ_id": self.product_category.id,
                "tiktok_shop_id": self.shop.id,
                "tiktok_category_id": leaf_category.id,
            }
        )

        action = product.action_check_tiktok_listing_rules()

        self.assertEqual(action["tag"], "display_notification")
        self.assertIn("loaded successfully", action["params"]["message"])

    def test_product_listing_validation_passes_with_required_attributes(self):
        self.service.sync_category_tree(self.shop)
        leaf_category = self.env["tiktok.category"].search(
            [("shop_id", "=", self.shop.id), ("tiktok_category_id", "=", "110")],
            limit=1,
        )
        self.service.sync_category_attributes(leaf_category)
        _, _, attribute_line_commands = self._add_shirt_sales_attribute_mappings(
            leaf_category,
            include_attribute_lines=True,
        )
        brand_attribute = leaf_category.attribute_ids.filtered(
            lambda item: item.tiktok_attribute_id == "A100"
        )[:1]
        product = self._make_product(
            tiktok_shop_id=self.shop.id,
            tiktok_category_id=leaf_category.id,
            attribute_line_ids=attribute_line_commands,
            tiktok_attribute_line_ids=[
                Command.create(
                    {
                        "attribute_id": brand_attribute.id,
                        "value_text": "Pili Brand",
                    }
                ),
            ],
        )

        self.assertTrue(self.service.validate_product_listing(product))
