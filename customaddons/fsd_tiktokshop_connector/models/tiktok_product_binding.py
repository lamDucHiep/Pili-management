# -*- coding: utf-8 -*-
import unicodedata

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TikTokProductBinding(models.Model):
    _name = "tiktok.product.binding"
    _description = "TikTok Product Binding"
    _order = "write_date desc, id desc"

    _shop_product_unique = models.Constraint(
        "unique(shop_id, product_tmpl_id)",
        "Only one TikTok product binding is allowed per shop and product template.",
    )

    name = fields.Char(compute="_compute_name", store=True)
    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    product_tmpl_id = fields.Many2one("product.template", required=True, ondelete="cascade")
    odoo_template_id = fields.Many2one(related="product_tmpl_id", store=True, readonly=True)
    company_id = fields.Many2one(related="product_tmpl_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id", store=True, readonly=True)
    tiktok_product_id = fields.Char(index=True)
    tiktok_category_id = fields.Many2one(
        "tiktok.category",
        domain="[('shop_id', '=', shop_id), ('is_leaf', '=', True)]",
        ondelete="set null",
    )
    tiktok_category_external_id = fields.Char(
        string="TikTok Category External ID",
        related="tiktok_category_id.tiktok_category_id",
        store=True,
        readonly=True,
    )
    tiktok_status = fields.Char()
    audit_status = fields.Char()
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_review", "Pending Review"),
            ("active", "Active"),
            ("seller_deactivated", "Seller Deactivated"),
            ("platform_deactivated", "Platform Deactivated"),
            ("rejected", "Rejected"),
            ("deleted", "Deleted"),
            ("sync_error", "Sync Error"),
        ],
        required=True,
        default="draft",
    )
    sync_status = fields.Selection(
        [
            ("not_synced", "Not Synced"),
            ("synced", "Synced"),
            ("need_update", "Need Update"),
            ("error", "Error"),
        ],
        required=True,
        default="not_synced",
    )
    tiktok_title = fields.Char()
    tiktok_description = fields.Text()
    tiktok_image_attribute_id = fields.Many2one(
        "product.attribute",
        string="TikTok Variant Image Attribute",
        ondelete="restrict",
        help="Attribute used for TikTok variant images, usually Color.",
    )
    default_tiktok_warehouse_id = fields.Many2one(
        "tiktok.warehouse",
        domain="[('shop_id', '=', shop_id)]",
        ondelete="set null",
    )
    package_weight = fields.Float()
    package_length = fields.Float()
    package_width = fields.Float()
    package_height = fields.Float()
    sync_state = fields.Selection(
        [
            ("draft", "Draft"),
            ("need_mapping", "Need Mapping"),
            ("ready", "Ready"),
            ("queued", "Queued"),
            ("synced", "Synced"),
            ("error", "Error"),
        ],
        required=True,
        default="draft",
    )
    last_sync_at = fields.Datetime()
    last_error = fields.Text()
    last_create_payload = fields.Text()
    last_create_response = fields.Text()
    last_export_at = fields.Datetime()
    last_update_at = fields.Datetime()
    last_status_sync_at = fields.Datetime()
    tiktok_raw_status = fields.Char()
    tiktok_audit_status = fields.Char()
    tiktok_reject_reason = fields.Text()
    last_error_message = fields.Text()
    last_error_code = fields.Char()
    last_payload_json = fields.Text()
    last_response_json = fields.Text()
    import_state = fields.Selection(
        [
            ("not_imported", "Not Imported"),
            ("matched", "Matched"),
            ("need_mapping", "Need Mapping"),
            ("imported", "Imported"),
            ("error", "Error"),
        ],
        required=True,
        default="not_imported",
    )
    last_import_at = fields.Datetime()
    last_import_error = fields.Text()
    last_tiktok_product_data = fields.Text()
    sku_binding_ids = fields.One2many("tiktok.sku.binding", "product_binding_id")
    attribute_line_ids = fields.One2many("tiktok.product.attribute.line", "binding_id")
    sales_attribute_mapping_ids = fields.One2many("tiktok.sales.attribute.mapping", "binding_id")
    image_ids = fields.One2many("tiktok.product.image", "binding_id")
    active = fields.Boolean(default=True)

    @api.depends("product_tmpl_id.display_name", "shop_id.name")
    def _compute_name(self):
        for binding in self:
            if binding.product_tmpl_id and binding.shop_id:
                binding.name = "%s - %s" % (binding.product_tmpl_id.display_name, binding.shop_id.name)
            else:
                binding.name = binding.product_tmpl_id.display_name or binding.shop_id.name or _("TikTok Binding")

    @api.constrains("tiktok_product_id", "shop_id")
    def _check_tiktok_product_id_unique(self):
        for binding in self.filtered("tiktok_product_id"):
            duplicate = self.search(
                [
                    ("id", "!=", binding.id),
                    ("shop_id", "=", binding.shop_id.id),
                    ("tiktok_product_id", "=", binding.tiktok_product_id),
                ],
                limit=1,
            )
            if duplicate:
                raise ValidationError(_("TikTok Product ID must be unique per shop."))

    @api.constrains("tiktok_category_id", "shop_id")
    def _check_category_belongs_to_shop(self):
        for binding in self:
            if binding.tiktok_category_id and binding.tiktok_category_id.shop_id != binding.shop_id:
                raise ValidationError(_("TikTok category must belong to the selected TikTok shop."))

    @api.model_create_multi
    def create(self, vals_list):
        bindings = super().create(vals_list)
        for binding in bindings:
            binding.action_generate_sku_bindings()
            if binding.tiktok_category_id:
                binding._generate_attribute_lines_from_category()
                binding._generate_sales_attribute_mapping_suggestions()
                binding._ensure_tiktok_image_attribute()
                binding.sync_state = "need_mapping"
        return bindings

    def write(self, vals):
        sync_relevant_fields = {
            "tiktok_title",
            "tiktok_description",
            "tiktok_image_attribute_id",
            "tiktok_category_id",
            "package_weight",
            "package_length",
            "package_width",
            "package_height",
            "default_tiktok_warehouse_id",
        }
        for binding in self:
            if "product_tmpl_id" in vals and vals["product_tmpl_id"] != binding.product_tmpl_id.id and binding.sku_binding_ids:
                raise UserError(_("You cannot change the product once SKU bindings already exist."))
            if "shop_id" in vals and vals["shop_id"] != binding.shop_id.id and (
                binding.attribute_line_ids or binding.sales_attribute_mapping_ids or binding.tiktok_product_id
            ):
                raise UserError(_("You cannot change the shop after category-dependent TikTok mapping data exists."))
            if "tiktok_category_id" in vals and vals["tiktok_category_id"] != binding.tiktok_category_id.id:
                if binding.tiktok_product_id:
                    raise UserError(
                        _("You cannot change the TikTok category after a TikTok product ID is already linked.")
                    )
        update_sync_status = any(field_name in vals for field_name in sync_relevant_fields)
        skip_sync_need_update = self.env.context.get("skip_tiktok_need_update")
        result = super().write(vals)
        if "tiktok_category_id" in vals:
            for binding in self:
                if binding.tiktok_category_id:
                    binding._clear_category_dependent_mapping()
                    binding._generate_attribute_lines_from_category()
                    binding._generate_sales_attribute_mapping_suggestions()
                    binding._ensure_tiktok_image_attribute()
                    binding.sync_state = "need_mapping"
                else:
                    binding._clear_category_dependent_mapping()
                    binding.sync_state = "draft"
        if update_sync_status and not skip_sync_need_update:
            for binding in self.filtered("tiktok_product_id"):
                if binding.sync_status == "synced":
                    binding.sync_status = "need_update"
        return result

    def action_generate_sku_bindings(self):
        SkuBinding = self.env["tiktok.sku.binding"].with_context(active_test=False)
        for binding in self:
            variants = binding.product_tmpl_id.product_variant_ids.filtered(lambda product: product.active)
            if not variants:
                variants = binding.product_tmpl_id.product_variant_ids[:1]
            existing_lines = SkuBinding.search(
                [("product_binding_id", "=", binding.id)]
            )
            existing_by_product = {}
            for line in existing_lines.sorted("id"):
                existing_by_product.setdefault(line.product_id.id, line)
            active_product_ids = set()
            for variant in variants:
                active_product_ids.add(variant.id)
                sku_binding = existing_by_product.get(variant.id)
                values = {
                    "product_binding_id": binding.id,
                    "product_id": variant.id,
                    "seller_sku": binding._prepare_default_seller_sku(variant),
                    "barcode": variant.barcode,
                    "tiktok_warehouse_id": binding.default_tiktok_warehouse_id.id or False,
                    "active": True,
                }
                if sku_binding and sku_binding._should_refresh_initial_quantity():
                    values["initial_quantity"] = sku_binding._get_default_initial_quantity_value()
                if sku_binding and sku_binding._should_refresh_initial_price():
                    values["initial_price"] = sku_binding._get_default_initial_price_value()
                if sku_binding and sku_binding.tiktok_warehouse_id:
                    values["tiktok_warehouse_id"] = sku_binding.tiktok_warehouse_id.id
                if sku_binding:
                    sku_binding.write(values)
                else:
                    SkuBinding.create(values)
            stale_bindings = existing_lines.filtered(
                lambda item: item.product_id.id not in active_product_ids
            )
            if stale_bindings:
                stale_bindings.write({"active": False})
        return True

    def action_generate_attribute_lines(self):
        self._generate_attribute_lines_from_category()
        self._generate_sales_attribute_mapping_suggestions()
        return True

    def _prepare_default_seller_sku(self, product):
        self.ensure_one()
        return product.default_code or False

    def action_validate_mapping(self):
        self.ensure_one()
        errors, warnings = self._check_mapping_ready()
        if errors:
            message = "\n".join(errors + warnings)
            self.write(
                {
                    "sync_state": "need_mapping",
                    "last_error": message,
                }
            )
            raise UserError(message)
        message = "\n".join(warnings)
        self.write(
            {
                "sync_state": "ready",
                "last_error": message or False,
            }
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok binding is ready for export.") if not warnings else message,
                "type": "success" if not warnings else "warning",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_validate_for_export(self):
        self.ensure_one()
        errors, warnings = self._validate_for_export()
        if errors:
            message = "\n".join(errors + warnings)
            self.write(
                {
                    "sync_state": "need_mapping" if self._is_mapping_error(errors) else "error",
                    "last_error": message,
                }
            )
            raise UserError(message)
        message = "\n".join(warnings)
        self.write(
            {
                "sync_state": "ready",
                "last_error": message or False,
            }
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok binding is ready for export.") if not warnings else message,
                "type": "success" if not warnings else "warning",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_prepare_product_images(self):
        self.ensure_one()
        self.env["tiktok.product.image"].action_prepare_product_images(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("Product images prepared successfully."),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_upload_product_images(self):
        self.ensure_one()
        self.env["tiktok.product.image"]._upload_missing_images(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("Product images uploaded successfully."),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_preview_create_payload(self):
        self.ensure_one()
        payload = self._prepare_create_product_payload(save_as_draft=True)
        self.write(
            {
                "last_create_payload": self._serialize_debug_payload(payload),
                "last_payload_json": self._serialize_debug_payload(payload),
                "last_error": False,
                "last_error_message": False,
                "last_error_code": False,
            }
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("Create Product payload prepared successfully."),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_export_create_product_draft(self):
        self.ensure_one()
        self._export_create_product_draft()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok draft product created successfully."),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_publish_to_tiktok(self):
        self.ensure_one()
        if self.tiktok_product_id:
            if self.state == "draft":
                self._activate_existing_tiktok_draft()
                message = _("TikTok draft activation submitted successfully.")
            else:
                update_result = self._update_tiktok_product()
                if update_result == "skipped":
                    message = _("No changes to sync.")
                else:
                    message = _("TikTok product update submitted successfully.")
        else:
            self._publish_new_tiktok_product()
            message = _("TikTok product publish submitted successfully.")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": message,
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_update_tiktok_product(self):
        self.ensure_one()
        update_result = self._update_tiktok_product()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("No changes to sync.") if update_result == "skipped" else _("TikTok product update finished successfully."),
                "type": "warning" if update_result == "skipped" else "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_sync_tiktok_status(self):
        self.ensure_one()
        self._sync_tiktok_status()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok product status synced successfully."),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_sync_inventory(self):
        self.ensure_one()
        sku_bindings = self._get_inventory_syncable_sku_bindings()
        if not sku_bindings:
            raise UserError(_("No active TikTok SKU bindings are available for inventory sync."))
        result = self._sync_inventory_for_skus(sku_bindings)
        return self._build_sync_notification(
            title=_("TikTok Inventory"),
            message=_(
                "Inventory sync finished. Synced: %(synced)s, Skipped: %(skipped)s, Errors: %(errors)s"
            )
            % result,
            message_type="success" if not result["errors"] else "warning",
        )

    def action_sync_price(self):
        self.ensure_one()
        sku_bindings = self._get_price_syncable_sku_bindings()
        if not sku_bindings:
            raise UserError(_("No active TikTok SKU bindings are available for price sync."))
        result = self._sync_price_for_skus(sku_bindings)
        return self._build_sync_notification(
            title=_("TikTok Price"),
            message=_(
                "Price sync finished. Synced: %(synced)s, Skipped: %(skipped)s, Errors: %(errors)s"
            )
            % result,
            message_type="success" if not result["errors"] else "warning",
        )

    def _check_mapping_ready(self):
        self.ensure_one()
        errors = []
        warnings = []
        if not self.shop_id:
            errors.append(_("Select a TikTok shop."))
        if not self.product_tmpl_id:
            errors.append(_("Select an Odoo product template."))
        if not self.tiktok_category_id:
            errors.append(_("Select a TikTok leaf category."))
        elif not self.tiktok_category_id.is_leaf:
            errors.append(_("TikTok category must be a leaf category."))
        if self.tiktok_category_id and not self.tiktok_category_id.attribute_ids:
            service = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id)
            service.sync_attributes_for_category(self.shop_id, self.tiktok_category_id)
        errors.extend(self._validate_product_attribute_lines())
        errors.extend(self._validate_sales_attribute_mappings())
        active_variants = self.product_tmpl_id.product_variant_ids.filtered(lambda product: product.active)
        sku_bindings = self.sku_binding_ids.filtered(lambda line: line.active)
        if len(sku_bindings) != len(active_variants):
            errors.append(_("Generate SKU bindings for all active Odoo variants."))
        seller_skus = []
        for sku_binding in sku_bindings:
            if not sku_binding.seller_sku:
                errors.append(_("Missing seller SKU for variant %s.") % sku_binding.variant_display_name)
            if sku_binding.tiktok_warehouse_id and not sku_binding.odoo_warehouse_id:
                warnings.append(
                    _("TikTok warehouse %s is not linked to an Odoo warehouse yet.") % sku_binding.tiktok_warehouse_id.name
                )
            seller_skus.append(sku_binding.seller_sku)
        non_empty_skus = [sku for sku in seller_skus if sku]
        if len(non_empty_skus) != len(set(non_empty_skus)):
            errors.append(_("Seller SKU must be unique within a TikTok product binding."))
        return errors, warnings

    def _validate_for_export(self):
        self.ensure_one()
        errors, warnings = self._check_mapping_ready()
        if self.tiktok_product_id:
            errors.append(_("This binding is already linked to TikTok product %s.") % self.tiktok_product_id)
        title = (self.tiktok_title or self.product_tmpl_id.name or "").strip()
        if len(title) < 25:
            errors.append(_("Product title must be at least 25 characters before exporting to TikTok."))
        elif len(title) > 255:
            errors.append(_("Product title must not exceed 255 characters before exporting to TikTok."))
        description = (
            self.tiktok_description
            or self.product_tmpl_id.description_sale
            or self.product_tmpl_id.description
            or ""
        ).strip()
        if not description:
            errors.append(_("Product description is required before exporting to TikTok."))
        images = self.image_ids.filtered(lambda image: image.active)
        if not images:
            self.env["tiktok.product.image"].action_prepare_product_images(self)
            images = self.image_ids.filtered(lambda image: image.active)
        if not images:
            errors.append(_("At least one product image is required."))
        rule = self._get_category_rule()
        if rule and rule.requires_package_weight and self._resolve_package_weight() <= 0:
            errors.append(_("Package weight is required before exporting to TikTok."))
        if rule and rule.requires_package_dimension:
            package = self._prepare_package_payload(validate_only=True)
            missing_parts = [
                key
                for key in ("length", "width", "height")
                if package.get("dimensions", {}).get(key) in (False, None, 0)
            ]
            if missing_parts:
                errors.append(
                    _("Package dimensions are required before exporting to TikTok: %s.")
                    % ", ".join(missing_parts)
                )
        sku_bindings = self.sku_binding_ids.filtered(lambda line: line.active)
        errors.extend(self._validate_unique_sku_sales_attribute_combinations(sku_bindings))
        warnings.extend(self._validate_variant_image_assignments(sku_bindings))
        for sku_binding in sku_bindings:
            if self._resolve_price_value(sku_binding) <= 0:
                errors.append(_("SKU %s must have a price greater than zero.") % sku_binding.variant_display_name)
            if self._resolve_warehouse_for_sku(sku_binding) is None:
                errors.append(
                    _("SKU %s must have a TikTok warehouse or use the binding default warehouse.")
                    % sku_binding.variant_display_name
                )
            if sku_binding.initial_quantity < 0:
                errors.append(_("SKU %s initial quantity cannot be negative.") % sku_binding.variant_display_name)
        return errors, warnings

    def _validate_unique_sku_sales_attribute_combinations(self, sku_bindings):
        self.ensure_one()
        errors = []
        seen_signatures = {}
        expected_count = len(self._get_active_sales_attribute_mappings())
        for sku_binding in sku_bindings:
            sales_attributes = self._prepare_sku_sales_attributes_payload(sku_binding)
            if expected_count and len(sales_attributes) != expected_count:
                errors.append(
                    _("SKU %s must include all mapped TikTok sales attributes.") % sku_binding.variant_display_name
                )
                continue
            signature = tuple(
                (item.get("id") or "", (item.get("value_name") or "").strip().lower())
                for item in sales_attributes
            )
            if not signature:
                continue
            duplicate_sku = seen_signatures.get(signature)
            if duplicate_sku:
                errors.append(
                    _("SKU %s duplicates the same TikTok sales attribute combination as SKU %s.")
                    % (sku_binding.variant_display_name, duplicate_sku.variant_display_name)
                )
                continue
            seen_signatures[signature] = sku_binding
        return errors

    def _validate_variant_image_assignments(self, sku_bindings):
        self.ensure_one()
        warnings = []
        image_attribute = self.tiktok_image_attribute_id or self._suggest_tiktok_image_attribute()
        if not image_attribute:
            return warnings
        mapped_values = set()
        missing_values = set()
        for sku_binding in sku_bindings:
            variant_value = self._get_sales_attribute_variant_value(sku_binding, image_attribute)
            if not variant_value:
                continue
            value_name = variant_value.name or variant_value.display_name or ""
            if not value_name:
                continue
            if value_name in mapped_values or value_name in missing_values:
                continue
            if self._get_tiktok_variant_image_uri(
                sku_binding,
                image_attribute=image_attribute,
                require_uploaded=False,
            ):
                mapped_values.add(value_name)
            else:
                missing_values.add(value_name)
        if missing_values:
            warnings.append(
                _("No TikTok variant image was found for %s values: %s.")
                % (image_attribute.name, ", ".join(sorted(missing_values)))
            )
        return warnings

    def _generate_attribute_lines_from_category(self):
        for binding in self:
            if not binding.tiktok_category_id:
                continue
            service = TikTokService(binding.env, binding.shop_id.config_id, shop=binding.shop_id)
            if not binding.tiktok_category_id.attribute_ids:
                service.sync_attributes_for_category(binding.shop_id, binding.tiktok_category_id)
            product_attributes = binding.tiktok_category_id.attribute_ids.filtered(
                lambda attr: attr.active and attr.attribute_scope != "sales"
            ).sorted(lambda attr: (not attr.required, attr.name or "", attr.id))
            existing_by_attribute = {line.attribute_id.id: line for line in binding.attribute_line_ids.with_context(active_test=False)}
            sequence = 10
            for attribute in product_attributes:
                line = existing_by_attribute.get(attribute.id)
                values = {
                    "binding_id": binding.id,
                    "product_tmpl_id": binding.product_tmpl_id.id,
                    "attribute_id": attribute.id,
                    "mapping_type": "none",
                    "sequence": sequence,
                    "active": True,
                }
                if line:
                    line.write(values)
                else:
                    self.env["tiktok.product.attribute.line"].create(values)
                sequence += 10
            stale_lines = binding.attribute_line_ids.with_context(active_test=False).filtered(
                lambda line: line.attribute_id.attribute_scope == "sales"
                or line.attribute_id.category_id != binding.tiktok_category_id
                or line.attribute_id.id not in product_attributes.ids
            )
            if stale_lines:
                stale_lines.write({"active": False})
            binding.sync_state = "need_mapping"
        return True

    def _generate_sales_attribute_mapping_suggestions(self):
        for binding in self:
            if not binding.tiktok_category_id:
                continue
            sales_attributes = binding.tiktok_category_id.attribute_ids.filtered(
                lambda attr: attr.active and attr.attribute_scope == "sales"
            ).sorted(lambda attr: (not attr.required, attr.name or "", attr.id))
            template_attributes = binding.product_tmpl_id.attribute_line_ids.mapped("attribute_id")
            existing_by_tiktok = {
                mapping.tiktok_attribute_id.id: mapping
                for mapping in binding.sales_attribute_mapping_ids.with_context(active_test=False)
            }
            for attribute in sales_attributes:
                mapping = existing_by_tiktok.get(attribute.id)
                matched_odoo_attribute = template_attributes.filtered(
                    lambda item: (item.name or "").strip().lower() == (attribute.name or "").strip().lower()
                )[:1]
                values = {
                    "binding_id": binding.id,
                    "tiktok_attribute_id": attribute.id,
                    "sequence": attribute.id,
                    "active": True,
                }
                if matched_odoo_attribute:
                    values["odoo_attribute_id"] = matched_odoo_attribute.id
                if mapping:
                    mapping.write(values)
                else:
                    self.env["tiktok.sales.attribute.mapping"].create(values)
            stale_mappings = binding.sales_attribute_mapping_ids.with_context(active_test=False).filtered(
                lambda mapping: mapping.tiktok_attribute_id.category_id != binding.tiktok_category_id
                or mapping.tiktok_attribute_id.id not in sales_attributes.ids
            )
            if stale_mappings:
                stale_mappings.write({"active": False})
            binding._ensure_tiktok_image_attribute()
            binding.sync_state = "need_mapping"
        return True

    def _clear_category_dependent_mapping(self):
        for binding in self:
            binding.attribute_line_ids.with_context(active_test=False).write({"active": False})
            binding.sales_attribute_mapping_ids.with_context(active_test=False).write({"active": False})
            binding.tiktok_image_attribute_id = False
            binding.last_error = False
        return True

    def action_reset_mapping(self):
        for binding in self:
            binding._clear_category_dependent_mapping()
            if binding.tiktok_category_id:
                binding._generate_attribute_lines_from_category()
                binding._generate_sales_attribute_mapping_suggestions()
                binding._ensure_tiktok_image_attribute()
                binding.sync_state = "need_mapping"
            else:
                binding.sync_state = "draft"
        return True

    def _ensure_tiktok_image_attribute(self):
        for binding in self:
            suggestion = binding._suggest_tiktok_image_attribute()
            if suggestion and binding.tiktok_image_attribute_id != suggestion:
                binding.with_context(skip_tiktok_need_update=True).write({"tiktok_image_attribute_id": suggestion.id})
            elif binding.tiktok_image_attribute_id and (
                binding.tiktok_image_attribute_id not in binding.product_tmpl_id.attribute_line_ids.mapped("attribute_id")
            ):
                binding.with_context(skip_tiktok_need_update=True).write({"tiktok_image_attribute_id": False})
        return True

    def _suggest_tiktok_image_attribute(self):
        self.ensure_one()
        keyword_names = {"color", "colour", "mau", "mau sac"}
        mappings = self.sales_attribute_mapping_ids.filtered(lambda item: item.active and item.odoo_attribute_id)
        mapped_attributes = mappings.mapped("odoo_attribute_id")
        for attribute in mapped_attributes:
            normalized_name = self._normalize_attribute_name(attribute.name)
            if normalized_name in keyword_names:
                return attribute
        for attribute in self.product_tmpl_id.attribute_line_ids.mapped("attribute_id"):
            normalized_name = self._normalize_attribute_name(attribute.name)
            if normalized_name in keyword_names:
                return attribute
        return False

    @api.model
    def _normalize_attribute_name(self, name):
        normalized = unicodedata.normalize("NFKD", name or "")
        normalized = normalized.encode("ascii", "ignore").decode("ascii")
        return " ".join(normalized.strip().lower().split())

    def _resolve_attribute_line_value(self, line):
        self.ensure_one()
        if line.mapping_type == "manual":
            return line.manual_value or line.value_text or line.tiktok_value_id.name
        if line.mapping_type == "fixed":
            return line.fixed_value or line.tiktok_value_id.name
        if line.mapping_type == "odoo_field":
            field_name = (line.odoo_field_name or "").strip()
            if not field_name:
                return False
            if field_name not in self.product_tmpl_id._fields:
                return False
            value = self.product_tmpl_id[field_name]
            if isinstance(value, models.BaseModel):
                if len(value) == 1:
                    return value.display_name
                return ", ".join(value.mapped("display_name"))
            return value
        if line.mapping_type == "odoo_attribute":
            if not line.odoo_attribute_id:
                return False
            attribute_line = self.product_tmpl_id.attribute_line_ids.filtered(
                lambda item: item.attribute_id == line.odoo_attribute_id
            )[:1]
            if not attribute_line:
                return False
            return ", ".join(attribute_line.value_ids.mapped("name"))
        return False

    def _validate_product_attribute_lines(self):
        self.ensure_one()
        errors = []
        product_attributes = self.tiktok_category_id.attribute_ids.filtered(
            lambda attr: attr.active and attr.attribute_scope != "sales"
        )
        line_by_attribute = {line.attribute_id.id: line for line in self.attribute_line_ids.filtered(lambda item: item.active)}
        for attribute in product_attributes:
            line = line_by_attribute.get(attribute.id)
            if not line:
                if attribute.required:
                    errors.append(_("Missing mapping line for required TikTok attribute %s.") % attribute.name)
                continue
            value = self._resolve_attribute_line_value(line)
            if attribute.required and line.mapping_type == "none":
                errors.append(_("Required TikTok attribute %s cannot use mapping type None.") % attribute.name)
            elif attribute.required and value in (False, None, "") and not line.tiktok_value_id:
                errors.append(_("Required TikTok attribute %s does not resolve to a value.") % attribute.name)
            if attribute.value_ids and not attribute.allow_custom_value and not line.tiktok_value_id:
                errors.append(
                    _("TikTok attribute %s must be mapped to a TikTok allowed value.") % attribute.name
                )
        return errors

    def _validate_sales_attribute_mappings(self):
        self.ensure_one()
        errors = []
        if len(self.product_tmpl_id.product_variant_ids.filtered(lambda product: product.active)) <= 1:
            return errors
        sales_attributes = self.tiktok_category_id.attribute_ids.filtered(
            lambda attr: attr.active and attr.attribute_scope == "sales"
        )
        mappings = self.sales_attribute_mapping_ids.filtered(lambda item: item.active)
        mapped_tiktok_ids = set(mappings.mapped("tiktok_attribute_id").ids)
        template_attribute_ids = set(self.product_tmpl_id.attribute_line_ids.mapped("attribute_id").ids)
        for attribute in sales_attributes.filtered("required"):
            if attribute.id not in mapped_tiktok_ids:
                errors.append(_("Required TikTok sales attribute %s is not mapped.") % attribute.name)
        for mapping in mappings:
            if not mapping.odoo_attribute_id:
                if mapping.tiktok_attribute_id.required:
                    errors.append(_("Select an Odoo attribute for TikTok sales attribute %s.") % mapping.attribute_name)
                continue
            if mapping.odoo_attribute_id.id not in template_attribute_ids:
                errors.append(
                    _("Odoo attribute %s is not configured on the product template.") % mapping.odoo_attribute_id.name
                )
                continue
            template_line = self.product_tmpl_id.attribute_line_ids.filtered(
                lambda item: item.attribute_id == mapping.odoo_attribute_id
            )[:1]
            if not template_line.value_ids:
                errors.append(
                    _("Odoo attribute %s has no attribute values on the product template.") % mapping.odoo_attribute_id.name
                )
        if self.tiktok_image_attribute_id and self.tiktok_image_attribute_id.id not in template_attribute_ids:
            errors.append(
                _("TikTok variant image attribute %s is not configured on the product template.")
                % self.tiktok_image_attribute_id.name
            )
        if self.tiktok_image_attribute_id and not mappings.filtered(
            lambda item: item.odoo_attribute_id == self.tiktok_image_attribute_id
        ):
            errors.append(
                _("TikTok variant image attribute %s must also be mapped as a TikTok sales attribute.")
                % self.tiktok_image_attribute_id.name
            )
        return errors

    def action_open_product(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "product.template",
            "view_mode": "form",
            "res_id": self.product_tmpl_id.id,
            "target": "current",
        }

    def _build_sync_notification(self, title, message, message_type="success"):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": message_type,
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def _get_category_rule(self):
        self.ensure_one()
        if not self.tiktok_category_id:
            return self.env["tiktok.category.rule"]
        return self.env["tiktok.category.rule"].search(
            [
                ("shop_id", "=", self.shop_id.id),
                ("category_id", "=", self.tiktok_category_id.id),
                ("active", "=", True),
            ],
            limit=1,
        )

    def _resolve_package_weight(self):
        self.ensure_one()
        return self.package_weight or self.product_tmpl_id.weight or 0.0

    def _resolve_price_value(self, sku_binding):
        self.ensure_one()
        sku_binding.ensure_one()
        if sku_binding._has_pending_price_override():
            return sku_binding.pending_sync_price
        if sku_binding.initial_price is not False and sku_binding.initial_price is not None:
            return sku_binding.initial_price
        return sku_binding.product_id.lst_price or sku_binding.product_id.product_tmpl_id.list_price or 0.0

    def _resolve_warehouse_for_sku(self, sku_binding):
        self.ensure_one()
        sku_binding.ensure_one()
        return sku_binding.tiktok_warehouse_id or self.default_tiktok_warehouse_id

    def _validate_can_sync_inventory(self):
        self.ensure_one()
        if not self.tiktok_product_id:
            raise UserError(_("Export this binding to TikTok before syncing inventory."))
        if str(self.tiktok_status or "").upper() in ("FREEZE", "DELETED", "REJECTED"):
            raise UserError(
                _("Inventory sync is blocked because TikTok product status is %s.") % (self.tiktok_status or "")
            )
        return True

    def _validate_can_sync_price(self):
        self.ensure_one()
        if not self.tiktok_product_id:
            raise UserError(_("Export this binding to TikTok before syncing price."))
        if str(self.tiktok_status or "").upper() in ("DRAFT", "FREEZE", "DELETED", "REJECTED"):
            raise UserError(
                _("Price sync is blocked because TikTok product status is %s.") % (self.tiktok_status or "")
            )
        return True

    def _get_inventory_syncable_sku_bindings(self):
        self.ensure_one()
        return self.sku_binding_ids.filtered(lambda sku: sku.active)

    def _get_price_syncable_sku_bindings(self):
        self.ensure_one()
        return self.sku_binding_ids.filtered(lambda sku: sku.active)

    def _sync_inventory_for_skus(self, sku_bindings, force=False):
        self.ensure_one()
        self._validate_can_sync_inventory()
        result = {"synced": 0, "skipped": 0, "errors": 0}
        for sku_binding in sku_bindings:
            try:
                sync_result = sku_binding._sync_inventory(force=force)
                if sync_result == "synced":
                    result["synced"] += 1
                elif sync_result == "skipped":
                    result["skipped"] += 1
                else:
                    result["errors"] += 1
            except UserError:
                result["errors"] += 1
        return result

    def _sync_price_for_skus(self, sku_bindings, force=False):
        self.ensure_one()
        self._validate_can_sync_price()
        result = {"synced": 0, "skipped": 0, "errors": 0}
        for sku_binding in sku_bindings:
            try:
                sync_result = sku_binding._sync_price(force=force)
                if sync_result == "synced":
                    result["synced"] += 1
                elif sync_result == "skipped":
                    result["skipped"] += 1
                else:
                    result["errors"] += 1
            except UserError:
                result["errors"] += 1
        return result

    def _serialize_debug_payload(self, payload):
        self.ensure_one()
        return self.env["tiktok.api.log"]._serialize_log_payload(payload)

    def _is_mapping_error(self, errors):
        mapping_markers = (
            "TikTok attribute",
            "TikTok sales attribute",
            "seller SKU",
            "SKU bindings",
            "TikTok leaf category",
            "TikTok shop",
            "Odoo product template",
        )
        return any(any(marker in error for marker in mapping_markers) for error in errors)

    def _prepare_create_product_payload(self, save_as_draft=True, allow_existing_product=False):
        self.ensure_one()
        errors, warnings = self._validate_for_export()
        if allow_existing_product:
            duplicate_message = _("This binding is already linked to TikTok product %s.") % self.tiktok_product_id
            errors = [error for error in errors if error != duplicate_message]
        if errors:
            message = "\n".join(errors + warnings)
            self._record_tiktok_error(
                message,
                state="sync_error" if not self._is_mapping_error(errors) else self.state,
                sync_status="error",
                sync_state="need_mapping" if self._is_mapping_error(errors) else "error",
            )
            raise UserError(message)
        self.env["tiktok.product.image"]._upload_missing_images(self)
        title = (self.tiktok_title or self.product_tmpl_id.name or "").strip()
        description = (
            self.tiktok_description
            or self.product_tmpl_id.description_sale
            or self.product_tmpl_id.description
            or ""
        ).strip()
        payload = {
            "title": title,
            "description": description,
            "category_id": self.tiktok_category_external_id,
            "main_images": self._prepare_images_payload(),
            "product_attributes": self._prepare_product_attributes_payload(),
            "skus": self._prepare_skus_payload(),
        }
        if save_as_draft:
            payload["save_mode"] = "AS_DRAFT"
        package_payload = self._prepare_package_payload()
        if package_payload:
            payload.update(package_payload)
        self._validate_built_sku_payload(payload.get("skus", []))
        return payload

    def _prepare_update_product_payload(self):
        self.ensure_one()
        current_seller_skus = set(
            self.sku_binding_ids.filtered(lambda item: item.active and item.seller_sku).mapped("seller_sku")
        )
        bound_seller_skus = set(
            self.sku_binding_ids.filtered(lambda item: item.active and item.tiktok_sku_id and item.seller_sku).mapped("seller_sku")
        )
        if bound_seller_skus and current_seller_skus != bound_seller_skus:
            raise UserError(
                _(
                    "Variant structure changed after TikTok binding. Seller SKU additions/removals must be handled manually before updating TikTok."
                )
            )
        payload = self._prepare_create_product_payload(save_as_draft=False, allow_existing_product=True)
        for sku_payload in payload.get("skus", []):
            sku_payload.pop("price", None)
            sku_payload.pop("inventory", None)
        return payload

    def _validate_built_sku_payload(self, sku_payloads):
        self.ensure_one()
        for sku_payload in sku_payloads:
            if "sku_img" in sku_payload:
                raise UserError(_("Variant image must not be placed at SKU root level."))
            if "supplementary_images" in sku_payload:
                raise UserError(_("Supplementary images must not be placed at SKU root level."))
            if "supplementary_sku_images" in sku_payload:
                raise UserError(_("Supplementary SKU images are not supported at SKU root level."))
        return True

    def _prepare_product_attributes_payload(self):
        self.ensure_one()
        payload = []
        for line in self.attribute_line_ids.filtered(lambda item: item.active and item.attribute_scope != "sales"):
            attribute_payload = {
                "id": line.tiktok_attribute_external_id,
            }
            if line.tiktok_value_id:
                attribute_payload["values"] = [
                    {
                        "id": line.tiktok_value_id.tiktok_attribute_value_id,
                        "name": line.tiktok_value_id.name,
                    }
                ]
            else:
                value = self._resolve_attribute_line_value(line)
                if value in (False, None, ""):
                    continue
                attribute_payload["values"] = [{"value": value}]
            payload.append(attribute_payload)
        return payload

    def _prepare_skus_payload(self):
        self.ensure_one()
        payload = []
        for sku_binding in self.sku_binding_ids.filtered(lambda item: item.active):
            sku_payload = {
                "seller_sku": sku_binding.seller_sku,
                "price": self._prepare_price_payload(sku_binding),
                "inventory": self._prepare_inventory_payload(sku_binding),
                "sales_attributes": self._prepare_sku_sales_attributes_payload(sku_binding),
            }
            payload.append(sku_payload)
        return payload

    def _prepare_sku_sales_attributes_payload(self, sku_binding):
        self.ensure_one()
        sku_binding.ensure_one()
        payload = []
        image_attribute = self.tiktok_image_attribute_id or self._suggest_tiktok_image_attribute()
        image_uri = self._get_tiktok_variant_image_uri(sku_binding, image_attribute=image_attribute)
        for mapping in self._get_active_sales_attribute_mappings():
            variant_value = self._get_sales_attribute_variant_value(sku_binding, mapping.odoo_attribute_id)
            if not variant_value:
                continue
            value_record = mapping.tiktok_attribute_id.value_ids.filtered(
                lambda value: (value.name or "").strip().lower() == (variant_value.name or "").strip().lower()
            )[:1]
            attribute_payload = {
                "id": mapping.tiktok_attribute_external_id,
                "value_name": value_record.name or variant_value.name,
            }
            if value_record and value_record.tiktok_attribute_value_id:
                attribute_payload["value_id"] = value_record.tiktok_attribute_value_id
            if image_uri and image_attribute and mapping.odoo_attribute_id == image_attribute:
                attribute_payload["sku_img"] = {"uri": image_uri}
            payload.append(attribute_payload)
        return payload

    def _get_active_sales_attribute_mappings(self):
        self.ensure_one()
        return self.sales_attribute_mapping_ids.filtered(
            lambda item: item.active and item.odoo_attribute_id
        ).sorted(lambda item: (item.sequence, item.id))

    def _get_sales_attribute_variant_value(self, sku_binding, odoo_attribute):
        self.ensure_one()
        sku_binding.ensure_one()
        if not odoo_attribute:
            return self.env["product.template.attribute.value"]
        return sku_binding.product_id.product_template_attribute_value_ids.filtered(
            lambda value: value.attribute_id == odoo_attribute
        )[:1]

    def _prepare_images_payload(self):
        self.ensure_one()
        payload = []
        images = self.image_ids.filtered(
            lambda image: image.active and image.tiktok_uri and image.image_scope == "shared"
        ).sorted(
            key=lambda image: (not image.is_main, image.sequence, image.id)
        )
        if not images:
            images = self.image_ids.filtered(lambda image: image.active and image.tiktok_uri).sorted(
                key=lambda image: (not image.is_main, image.sequence, image.id)
            )
        seen_uris = set()
        for image in images:
            if image.tiktok_uri in seen_uris:
                continue
            seen_uris.add(image.tiktok_uri)
            payload.append({"uri": image.tiktok_uri})
        return payload

    def _image_targets_sku(self, image, sku_binding):
        self.ensure_one()
        image.ensure_one()
        sku_binding.ensure_one()
        if not (image.active and image.tiktok_uri and image.image_scope == "variant"):
            return False
        if sku_binding.product_id in image.product_variant_ids:
            return True
        if not image.variant_value_ids:
            return False
        sku_variant_values = sku_binding.product_id.product_template_attribute_value_ids
        return all(value in sku_variant_values for value in image.variant_value_ids)

    def _get_tiktok_variant_image_uri(self, sku_binding, image_attribute=None, require_uploaded=True):
        self.ensure_one()
        sku_binding.ensure_one()
        image_attribute = image_attribute or self.tiktok_image_attribute_id or self._suggest_tiktok_image_attribute()
        if not image_attribute:
            return False
        target_value = self._get_sales_attribute_variant_value(sku_binding, image_attribute)
        if not target_value:
            return False
        images = self.image_ids.filtered(
            lambda image: (
                image.active
                and image.image_scope == "variant"
                and (image.tiktok_uri if require_uploaded else True)
                and target_value in image.variant_value_ids
            )
        ).sorted("sequence")
        if images:
            return images[0].tiktok_uri or True
        images = self.image_ids.filtered(
            lambda image: image.active and image.image_scope == "variant" and (image.tiktok_uri if require_uploaded else True)
        ).sorted("sequence")
        for image in images:
            variant_values = image.product_variant_ids.mapped("product_template_attribute_value_ids")
            if target_value in variant_values:
                return image.tiktok_uri or True
        return False

    def _prepare_price_payload(self, sku_binding):
        self.ensure_one()
        price_value = self._resolve_price_value(sku_binding)
        return {
            "amount": "%.2f" % price_value,
            "currency": self.currency_id.name or self.company_id.currency_id.name or self.env.company.currency_id.name,
        }

    def _prepare_inventory_payload(self, sku_binding):
        self.ensure_one()
        warehouse = self._resolve_warehouse_for_sku(sku_binding)
        return [
            {
                "warehouse_id": warehouse.tiktok_warehouse_id,
                "quantity": sku_binding.initial_quantity,
            }
        ]

    def _prepare_package_payload(self, validate_only=False):
        self.ensure_one()
        rule = self._get_category_rule()
        payload = {}
        package_weight = self._resolve_package_weight()
        if package_weight > 0 or (rule and rule.requires_package_weight):
            payload["package_weight"] = {
                "value": package_weight,
                "unit": "KILOGRAM",
            }
        dimensions = {
            "length": self.package_length,
            "width": self.package_width,
            "height": self.package_height,
            "unit": "CENTIMETER",
        }
        has_dimensions = any(dimensions[key] for key in ("length", "width", "height"))
        if has_dimensions or (rule and rule.requires_package_dimension):
            payload["dimensions"] = dimensions
        if validate_only:
            return payload
        return payload

    def _export_create_product_draft(self):
        self.ensure_one()
        if self.tiktok_product_id:
            raise UserError(_("This binding was already exported to TikTok as product %s.") % self.tiktok_product_id)
        try:
            self.action_validate_for_export()
            self.env["tiktok.product.image"].action_prepare_product_images(self)
            self.env["tiktok.product.image"]._upload_missing_images(self)
            payload = self._prepare_create_product_payload(save_as_draft=True)
            service = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id)
            response = service.create_product(self.shop_id, payload, save_as_draft=True)
            self.write(
                {
                    "last_create_payload": self._serialize_debug_payload(payload),
                    "last_create_response": self._serialize_debug_payload(response),
                    "last_payload_json": self._serialize_debug_payload(payload),
                    "last_response_json": self._serialize_debug_payload(response),
                    "last_export_at": fields.Datetime.now(),
                }
            )
            self._process_create_product_response(response, default_state="draft")
        except UserError as err:
            self._record_tiktok_error(str(err), state="sync_error", sync_status="error", sync_state="error")
            raise

    def _publish_new_tiktok_product(self):
        self.ensure_one()
        if self.tiktok_product_id:
            raise UserError(
                _("This binding already has TikTok product %s. Use Update TikTok Product instead.") % self.tiktok_product_id
            )
        try:
            self.action_validate_for_export()
            self.env["tiktok.product.image"].action_prepare_product_images(self)
            self.env["tiktok.product.image"]._upload_missing_images(self)
            payload = self._prepare_create_product_payload(save_as_draft=False)
            response = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).create_product(
                self.shop_id,
                payload,
                save_as_draft=False,
                listing_mode="live",
            )
            serialized_payload = self._serialize_debug_payload(payload)
            serialized_response = self._serialize_debug_payload(response)
            self.write(
                {
                    "last_payload_json": serialized_payload,
                    "last_response_json": serialized_response,
                    "last_create_payload": serialized_payload,
                    "last_create_response": serialized_response,
                    "last_export_at": fields.Datetime.now(),
                }
            )
            self._process_create_product_response(response, default_state="pending_review")
        except UserError as err:
            self._record_tiktok_error(str(err), state="sync_error", sync_status="error", sync_state="error")
            raise

    def _activate_existing_tiktok_draft(self):
        self.ensure_one()
        if not self.tiktok_product_id:
            raise UserError(_("TikTok product ID is missing. Publish the product first."))
        status_response = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).get_product(
            self.tiktok_product_id,
            params={"return_draft_version": "true"},
        )
        self._apply_tiktok_status_values(status_response)
        if self.state != "draft":
            raise UserError(_("Only TikTok draft products can be activated from this action."))
        try:
            response = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).activate_product(
                self.shop_id,
                self.tiktok_product_id,
            )
            self.write(
                {
                    "last_response_json": self._serialize_debug_payload(response),
                    "last_sync_at": fields.Datetime.now(),
                    "sync_status": "synced",
                    "sync_state": "synced",
                    "state": "pending_review",
                    "tiktok_status": "PENDING",
                    "audit_status": "PENDING",
                    "tiktok_raw_status": "PENDING",
                    "tiktok_audit_status": "PENDING",
                    "last_status_sync_at": fields.Datetime.now(),
                    "last_error": False,
                    "last_error_message": False,
                    "last_error_code": False,
                }
            )
        except UserError as err:
            self._record_tiktok_error(str(err), state="sync_error", sync_status="error", sync_state="error")
            raise

    def _update_tiktok_product(self):
        self.ensure_one()
        if not self.tiktok_product_id:
            raise UserError(_("TikTok product ID is missing. Publish the product before updating."))
        status_response = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).get_product(
            self.tiktok_product_id
        )
        status_values = self._apply_tiktok_status_values(status_response)
        if status_values["state"] in ("rejected", "deleted", "platform_deactivated", "pending_review"):
            raise UserError(
                _("TikTok product %s cannot be updated while it is in state %s.")
                % (self.tiktok_product_id, status_values["state"])
            )
        payload = self._prepare_update_product_payload()
        serialized_payload = self._serialize_debug_payload(payload)
        if serialized_payload == (self.last_payload_json or ""):
            self.write(
                {
                    "sync_status": "synced",
                    "last_error": False,
                    "last_error_message": False,
                    "last_error_code": False,
                }
            )
            return "skipped"
        try:
            response = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).partial_edit_product(
                self.shop_id,
                self.tiktok_product_id,
                payload,
            )
            self.write(
                {
                    "last_payload_json": serialized_payload,
                    "last_response_json": self._serialize_debug_payload(response),
                    "last_update_at": fields.Datetime.now(),
                    "last_sync_at": fields.Datetime.now(),
                    "sync_status": "synced",
                    "sync_state": "synced",
                    "last_error": False,
                    "last_error_message": False,
                    "last_error_code": False,
                }
            )
            self._sync_tiktok_status(return_under_review_version=True)
            return "updated"
        except UserError as err:
            self._record_tiktok_error(str(err), state="sync_error", sync_status="error", sync_state="error")
            raise

    def _sync_tiktok_status(self, return_draft_version=False, return_under_review_version=False):
        self.ensure_one()
        if not self.tiktok_product_id:
            raise UserError(_("TikTok product ID is missing on this binding."))
        params = {}
        if return_draft_version:
            params["return_draft_version"] = "true"
        if return_under_review_version:
            params["return_under_review_version"] = "true"
        try:
            response = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).get_product(
                self.tiktok_product_id,
                params=params,
            )
            return self._apply_tiktok_status_values(response)
        except UserError as err:
            message = str(err)
            state = "deleted" if "not found" in message.lower() else "sync_error"
            self._record_tiktok_error(message, state=state, sync_status="error", sync_state="error")
            raise

    def _apply_tiktok_status_values(self, response):
        self.ensure_one()
        parsed_status = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).parse_product_status(response)
        product_data = parsed_status["product_data"]
        values = {
            "tiktok_status": parsed_status["raw_status"] or self.tiktok_status,
            "audit_status": parsed_status["audit_status"] or self.audit_status,
            "state": parsed_status["state"],
            "tiktok_raw_status": parsed_status["raw_status"] or False,
            "tiktok_audit_status": parsed_status["audit_status"] or False,
            "tiktok_reject_reason": parsed_status["reject_reason"] or False,
            "last_status_sync_at": fields.Datetime.now(),
            "last_sync_at": fields.Datetime.now(),
            "last_response_json": self._serialize_debug_payload(response),
            "last_error": False,
            "last_error_message": False,
            "last_error_code": False,
        }
        if product_data:
            values["last_tiktok_product_data"] = self._serialize_debug_payload(product_data)
            values["tiktok_title"] = product_data.get("title") or self.tiktok_title
            values["tiktok_product_id"] = product_data.get("id") or product_data.get("product_id") or self.tiktok_product_id
        if parsed_status["state"] in ("draft", "pending_review", "active", "seller_deactivated", "platform_deactivated", "rejected", "deleted"):
            values["sync_status"] = "synced"
        self.with_context(skip_tiktok_need_update=True).write(values)
        self._sync_tiktok_sku_bindings_from_status(product_data)
        return parsed_status

    def _sync_tiktok_sku_bindings_from_status(self, product_data):
        self.ensure_one()
        sku_rows = product_data.get("skus") or product_data.get("sku_list") or []
        sku_by_seller = {}
        for sku_payload in sku_rows:
            seller_sku = sku_payload.get("seller_sku")
            if seller_sku:
                sku_by_seller[seller_sku] = sku_payload
        for sku_binding in self.sku_binding_ids.filtered(lambda item: item.active and item.seller_sku):
            sku_payload = sku_by_seller.get(sku_binding.seller_sku)
            if not sku_payload:
                continue
            sku_binding.write(
                {
                    "tiktok_sku_id": str(sku_payload.get("sku_id") or sku_payload.get("id") or sku_binding.tiktok_sku_id or ""),
                    "last_sync_at": fields.Datetime.now(),
                    "last_error": False,
                    "last_error_message": False,
                }
            )

    def _record_tiktok_error(self, message, state=None, sync_status="error", sync_state=None, error_code=False):
        self.ensure_one()
        values = {
            "last_error": message,
            "last_error_message": message,
            "last_error_code": error_code or False,
            "sync_status": sync_status,
        }
        if state:
            values["state"] = state
        if sync_state:
            values["sync_state"] = sync_state
        self.write(values)

    def _process_create_product_response(self, response, default_state="draft"):
        self.ensure_one()
        data = response.get("data", {}) if isinstance(response, dict) else {}
        product_id = data.get("product_id") or data.get("id")
        if not product_id:
            self._record_tiktok_error(
                _("TikTok create product response is missing product_id."),
                state="sync_error",
                sync_status="error",
                sync_state="error",
            )
            raise UserError(_("TikTok create product response is missing product_id."))
        sku_rows = data.get("skus") or data.get("sku_list") or []
        sku_by_seller = {}
        for sku_payload in sku_rows:
            seller_sku = sku_payload.get("seller_sku")
            if seller_sku:
                sku_by_seller[seller_sku] = sku_payload
        for sku_binding in self.sku_binding_ids.filtered(lambda line: line.active):
            sku_payload = sku_by_seller.get(sku_binding.seller_sku)
            if sku_payload:
                sku_binding.write(
                    {
                        "tiktok_sku_id": str(sku_payload.get("sku_id") or sku_payload.get("id") or ""),
                        "sync_state": "synced",
                        "last_error": False,
                        "last_error_message": False,
                        "last_sync_at": fields.Datetime.now(),
                    }
                )
        state_value = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).parse_product_status(
            {"product": data}
        )["state"]
        self.write(
            {
                "tiktok_product_id": str(product_id),
                "tiktok_status": data.get("status") or data.get("product_status") or "DRAFT",
                "audit_status": data.get("audit_status") or False,
                "tiktok_raw_status": data.get("status") or data.get("product_status") or "DRAFT",
                "tiktok_audit_status": data.get("audit_status") or False,
                "state": state_value if state_value != "sync_error" else default_state,
                "sync_status": "synced",
                "sync_state": "synced",
                "last_sync_at": fields.Datetime.now(),
                "last_status_sync_at": fields.Datetime.now(),
                "last_error": False,
                "last_error_message": False,
                "last_error_code": False,
            }
        )

    @api.model
    def cron_sync_tiktok_product_statuses(self):
        configs = self.env["tiktok.shop.config"].search(
            [("enable_product_status_sync", "=", True), ("active", "=", True)]
        )
        for config in configs:
            batch_size = max(1, config.product_status_sync_batch_size or 50)
            bindings = self.search(
                [
                    ("shop_id.config_id", "=", config.id),
                    ("tiktok_product_id", "!=", False),
                    ("state", "in", ("pending_review", "draft", "sync_error")),
                    ("active", "=", True),
                ],
                limit=batch_size,
                order="last_status_sync_at asc, id asc",
            )
            for binding in bindings:
                try:
                    binding._sync_tiktok_status(return_draft_version=binding.state == "draft")
                except UserError:
                    continue


class TikTokSkuBinding(models.Model):
    _name = "tiktok.sku.binding"
    _description = "TikTok SKU Binding"
    _order = "product_binding_id, product_id"

    _binding_product_unique = models.Constraint(
        "unique(product_binding_id, product_id)",
        "Each Odoo variant can only have one TikTok SKU binding in the same product binding.",
    )

    product_binding_id = fields.Many2one("tiktok.product.binding", required=True, ondelete="cascade")
    shop_id = fields.Many2one(related="product_binding_id.shop_id", store=True, readonly=True)
    product_tmpl_id = fields.Many2one(related="product_binding_id.product_tmpl_id", store=True, readonly=True)
    product_id = fields.Many2one("product.product", required=True, ondelete="cascade")
    odoo_variant_id = fields.Many2one(related="product_id", store=True, readonly=True)
    tiktok_sku_id = fields.Char(index=True)
    seller_sku = fields.Char()
    barcode = fields.Char()
    variant_display_name = fields.Char(compute="_compute_variant_display_name", store=True)
    tiktok_warehouse_id = fields.Many2one("tiktok.warehouse", domain="[('shop_id', '=', shop_id)]", ondelete="set null")
    odoo_warehouse_id = fields.Many2one(related="tiktok_warehouse_id.odoo_warehouse_id", store=True, readonly=True)
    initial_quantity = fields.Integer(default=0)
    initial_price = fields.Monetary(currency_field="currency_id", default=False)
    pending_sync_qty = fields.Float(default=False)
    pending_sync_price = fields.Monetary(currency_field="currency_id", default=False)
    last_synced_qty = fields.Float()
    last_synced_price = fields.Monetary(currency_field="currency_id")
    import_state = fields.Selection(
        [
            ("matched", "Matched"),
            ("need_mapping", "Need Mapping"),
            ("imported", "Imported"),
            ("error", "Error"),
        ],
        required=True,
        default="matched",
    )
    last_import_error = fields.Text()
    last_tiktok_sku_data = fields.Text()
    currency_id = fields.Many2one(related="product_binding_id.currency_id", store=True, readonly=True)
    inventory_sync_state = fields.Selection(
        [
            ("not_synced", "Not Synced"),
            ("synced", "Synced"),
            ("to_sync", "To Sync"),
            ("error", "Error"),
        ],
        required=True,
        default="not_synced",
    )
    price_sync_state = fields.Selection(
        [
            ("not_synced", "Not Synced"),
            ("synced", "Synced"),
            ("to_sync", "To Sync"),
            ("error", "Error"),
        ],
        required=True,
        default="not_synced",
    )
    last_inventory_sync_at = fields.Datetime()
    last_price_sync_at = fields.Datetime()
    last_sync_at = fields.Datetime()
    last_inventory_error = fields.Text()
    last_price_error = fields.Text()
    current_odoo_qty = fields.Float(compute="_compute_current_sync_values")
    current_odoo_price = fields.Monetary(currency_field="currency_id", compute="_compute_current_sync_values")
    sync_state = fields.Selection(
        [
            ("draft", "Draft"),
            ("ready", "Ready"),
            ("need_mapping", "Need Mapping"),
            ("synced", "Synced"),
            ("error", "Error"),
        ],
        required=True,
        default="draft",
    )
    last_error = fields.Text()
    last_error_message = fields.Text()
    active = fields.Boolean(default=True)

    @api.depends("product_id.display_name")
    def _compute_variant_display_name(self):
        for line in self:
            line.variant_display_name = line.product_id.display_name or line.product_id.name

    @api.constrains("tiktok_sku_id", "shop_id")
    def _check_tiktok_sku_id_unique(self):
        for line in self.filtered("tiktok_sku_id"):
            duplicate = self.search(
                [
                    ("id", "!=", line.id),
                    ("shop_id", "=", line.shop_id.id),
                    ("tiktok_sku_id", "=", line.tiktok_sku_id),
                ],
                limit=1,
            )
            if duplicate:
                raise ValidationError(_("TikTok SKU ID must be unique per shop."))

    @api.onchange("product_id")
    def _onchange_product_defaults(self):
        for line in self:
            if line.product_id:
                line.seller_sku = line.seller_sku or line.product_id.default_code
                line.barcode = line.barcode or line.product_id.barcode
                line.tiktok_warehouse_id = line.tiktok_warehouse_id or line.product_binding_id.default_tiktok_warehouse_id
                if line.initial_quantity in (False, None, 0):
                    line.initial_quantity = line._get_default_initial_quantity_value()
                if line.initial_price in (False, None, 0):
                    line.initial_price = line._get_default_initial_price_value()

    @api.model_create_multi
    def create(self, vals_list):
        prepared_vals_list = []
        for vals in vals_list:
            prepared_vals = dict(vals)
            product = False
            if prepared_vals.get("product_id"):
                product = self.env["product.product"].browse(prepared_vals["product_id"])
            if product:
                prepared_vals.setdefault("seller_sku", product.default_code)
                prepared_vals.setdefault("barcode", product.barcode)
                if not prepared_vals.get("tiktok_warehouse_id") and prepared_vals.get("product_binding_id"):
                    binding = self.env["tiktok.product.binding"].browse(prepared_vals["product_binding_id"])
                    prepared_vals["tiktok_warehouse_id"] = binding.default_tiktok_warehouse_id.id or False
                if prepared_vals.get("initial_quantity") in (False, None):
                    prepared_vals["initial_quantity"] = self._get_default_initial_quantity_value(product=product)
                if prepared_vals.get("initial_price") in (False, None, 0):
                    prepared_vals["initial_price"] = self._get_default_initial_price_value(product=product)
            prepared_vals_list.append(prepared_vals)
        return super().create(prepared_vals_list)

    def write(self, vals):
        vals = dict(vals)
        update_parent_sync_status = any(field_name in vals for field_name in ("seller_sku", "barcode", "tiktok_warehouse_id"))
        if "pending_sync_qty" in vals and "inventory_sync_state" not in vals:
            if vals["pending_sync_qty"] is not False and vals["pending_sync_qty"] is not None:
                vals["inventory_sync_state"] = "to_sync"
        if "pending_sync_price" in vals and "price_sync_state" not in vals:
            if vals["pending_sync_price"] is not False and vals["pending_sync_price"] is not None:
                vals["price_sync_state"] = "to_sync"
        result = super().write(vals)
        if update_parent_sync_status:
            self.mapped("product_binding_id").filtered("tiktok_product_id").write({"sync_status": "need_update"})
        return result

    def _get_default_initial_quantity_value(self, product=False):
        if not product:
            self.ensure_one()
        product = product or self.product_id
        return int(round(product.free_qty or 0.0)) if product else 0

    def _get_default_initial_price_value(self, product=False):
        if not product:
            self.ensure_one()
        product = product or self.product_id
        if not product:
            return 0.0
        return product.lst_price or product.product_tmpl_id.list_price or 0.0

    def _should_refresh_initial_quantity(self):
        self.ensure_one()
        return self.initial_quantity in (False, None, 0) and not self.last_synced_qty

    def _should_refresh_initial_price(self):
        self.ensure_one()
        return self.initial_price in (False, None, 0) and not self.last_synced_price

    def _has_pending_qty_override(self):
        self.ensure_one()
        return (
            self.inventory_sync_state in ("to_sync", "error")
            and self.pending_sync_qty is not False
            and self.pending_sync_qty is not None
        )

    def _has_pending_price_override(self):
        self.ensure_one()
        return (
            self.price_sync_state in ("to_sync", "error")
            and self.pending_sync_price is not False
            and self.pending_sync_price is not None
        )

    @api.depends(
        "pending_sync_qty",
        "pending_sync_price",
        "initial_quantity",
        "initial_price",
        "tiktok_warehouse_id",
        "product_id",
        "product_id.free_qty",
        "product_id.lst_price",
    )
    def _compute_current_sync_values(self):
        for line in self:
            qty = False
            try:
                qty = line._get_odoo_available_qty()
            except UserError:
                qty = (
                    line.pending_sync_qty
                    if line._has_pending_qty_override()
                    else line.initial_quantity
                )
            line.current_odoo_qty = qty or 0.0
            try:
                line.current_odoo_price = line._get_odoo_price()
            except UserError:
                line.current_odoo_price = 0.0

    def action_sync_inventory(self):
        self.ensure_one()
        result = self._sync_inventory(force=bool(self.env.context.get("force_sync")))
        if result == "skipped":
            return self._build_sync_notification(
                title=_("TikTok Inventory"),
                message=_("Inventory is unchanged, so the API call was skipped."),
                message_type="warning",
            )
        return self._build_sync_notification(
            title=_("TikTok Inventory"),
            message=_("Inventory sync completed successfully."),
            message_type="success",
        )

    def action_sync_price(self):
        self.ensure_one()
        result = self._sync_price(force=bool(self.env.context.get("force_sync")))
        if result == "skipped":
            return self._build_sync_notification(
                title=_("TikTok Price"),
                message=_("Price is unchanged, so the API call was skipped."),
                message_type="warning",
            )
        return self._build_sync_notification(
            title=_("TikTok Price"),
            message=_("Price sync completed successfully."),
            message_type="success",
        )

    def _build_sync_notification(self, title, message, message_type="success"):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": message_type,
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def _get_odoo_available_qty(self):
        self.ensure_one()
        if self._has_pending_qty_override():
            qty = self.pending_sync_qty
        elif self.tiktok_warehouse_id and (self.tiktok_warehouse_id.odoo_location_id or self.tiktok_warehouse_id.odoo_warehouse_id):
            location = self.tiktok_warehouse_id.odoo_location_id or self.tiktok_warehouse_id.odoo_warehouse_id.lot_stock_id
            if not location:
                raise UserError(_("No mapped Odoo location was found for TikTok warehouse %s.") % self.tiktok_warehouse_id.name)
            quants = self.env["stock.quant"].read_group(
                [
                    ("product_id", "=", self.product_id.id),
                    ("location_id", "child_of", location.id),
                ],
                ["quantity:sum", "reserved_quantity:sum"],
                [],
            )
            quantity = quants[0]["quantity"] if quants else 0.0
            reserved_quantity = quants[0]["reserved_quantity"] if quants else 0.0
            qty = quantity - reserved_quantity
        elif self.initial_quantity is not False and self.initial_quantity is not None:
            qty = self.initial_quantity
        else:
            raise UserError(_("Unable to resolve inventory quantity for SKU %s.") % self.variant_display_name)
        if qty < 0:
            raise UserError(_("Inventory quantity cannot be negative for SKU %s.") % self.variant_display_name)
        return int(round(qty))

    def _get_odoo_price(self):
        self.ensure_one()
        price = self.pending_sync_price if self._has_pending_price_override() else False
        if price is False or price is None:
            price = self.initial_price
        if price is False or price is None:
            price = self.product_id.lst_price or self.product_id.product_tmpl_id.list_price
        if price is False or price is None or price <= 0:
            raise UserError(_("Price must be greater than zero for SKU %s.") % self.variant_display_name)
        return price

    def _prepare_inventory_payload(self, quantity):
        self.ensure_one()
        warehouse = self.product_binding_id._resolve_warehouse_for_sku(self)
        if not warehouse or not warehouse.tiktok_warehouse_id:
            raise UserError(_("TikTok warehouse mapping is required for SKU %s.") % self.variant_display_name)
        return {
            "skus": [
                {
                    "id": self.tiktok_sku_id,
                    "inventory": [
                        {
                            "warehouse_id": warehouse.tiktok_warehouse_id,
                            "quantity": int(quantity),
                        }
                    ],
                }
            ]
        }

    def _prepare_price_payload(self, price):
        self.ensure_one()
        currency = self.currency_id or self.env.company.currency_id
        if not currency:
            raise UserError(_("Currency is missing for SKU %s.") % self.variant_display_name)
        return {
            "skus": [
                {
                    "id": self.tiktok_sku_id,
                    "price": {
                        "amount": "%.2f" % price,
                        "currency": currency.name,
                    },
                }
            ]
        }

    def _sync_inventory(self, force=False):
        self.ensure_one()
        try:
            self.product_binding_id._validate_can_sync_inventory()
            if not self.tiktok_sku_id:
                raise UserError(_("TikTok SKU ID is required before syncing inventory for SKU %s.") % self.variant_display_name)
            quantity = self._get_odoo_available_qty()
            if not force and self.inventory_sync_state == "synced" and quantity == int(round(self.last_synced_qty or 0.0)):
                return "skipped"
            payload = self._prepare_inventory_payload(quantity)
            response = TikTokService(
                self.env,
                self.shop_id.config_id,
                shop=self.shop_id,
            ).update_inventory(self.shop_id, self.product_binding_id.tiktok_product_id, payload)
            self._mark_inventory_synced(quantity, response)
            return "synced"
        except UserError as err:
            self._mark_inventory_error(str(err))
            raise

    def _sync_price(self, force=False):
        self.ensure_one()
        try:
            self.product_binding_id._validate_can_sync_price()
            if not self.tiktok_sku_id:
                raise UserError(_("TikTok SKU ID is required before syncing price for SKU %s.") % self.variant_display_name)
            price = self._get_odoo_price()
            effective_currency = self.currency_id or self.env.company.currency_id
            binding_currency = self.product_binding_id.currency_id or self.env.company.currency_id
            if effective_currency != binding_currency:
                raise UserError(
                    _("Currency mismatch for SKU %s. Automatic conversion is not enabled.") % self.variant_display_name
                )
            if not force and self.price_sync_state == "synced" and price == self.last_synced_price:
                return "skipped"
            payload = self._prepare_price_payload(price)
            response = TikTokService(
                self.env,
                self.shop_id.config_id,
                shop=self.shop_id,
            ).update_price(self.shop_id, self.product_binding_id.tiktok_product_id, payload)
            self._mark_price_synced(price, response)
            return "synced"
        except UserError as err:
            self._mark_price_error(str(err))
            raise

    def _mark_inventory_synced(self, qty, response):
        self.ensure_one()
        self.write(
            {
                "last_synced_qty": qty,
                "inventory_sync_state": "synced",
                "last_inventory_sync_at": fields.Datetime.now(),
                "last_sync_at": fields.Datetime.now(),
                "last_inventory_error": False,
                "pending_sync_qty": False,
                "last_error_message": False,
            }
        )
        return response

    def _mark_inventory_error(self, error, response=None):
        self.ensure_one()
        self.write(
            {
                "inventory_sync_state": "error",
                "last_inventory_error": error,
                "last_error_message": error,
            }
        )
        return response

    def _mark_price_synced(self, price, response):
        self.ensure_one()
        self.write(
            {
                "last_synced_price": price,
                "price_sync_state": "synced",
                "last_price_sync_at": fields.Datetime.now(),
                "last_sync_at": fields.Datetime.now(),
                "last_price_error": False,
                "pending_sync_price": False,
                "last_error_message": False,
            }
        )
        return response

    def _mark_price_error(self, error, response=None):
        self.ensure_one()
        self.write(
            {
                "price_sync_state": "error",
                "last_price_error": error,
                "last_error_message": error,
            }
        )
        return response


class TikTokSalesAttributeMapping(models.Model):
    _name = "tiktok.sales.attribute.mapping"
    _description = "TikTok Sales Attribute Mapping"
    _order = "binding_id, sequence, id"

    _binding_tiktok_attribute_unique = models.Constraint(
        "unique(binding_id, tiktok_attribute_id)",
        "A TikTok sales attribute can only be mapped once per binding.",
    )
    _binding_odoo_attribute_unique = models.Constraint(
        "unique(binding_id, odoo_attribute_id)",
        "An Odoo attribute can only be mapped once per binding.",
    )

    binding_id = fields.Many2one("tiktok.product.binding", required=True, ondelete="cascade")
    shop_id = fields.Many2one(related="binding_id.shop_id", store=True, readonly=True)
    category_id = fields.Many2one(related="binding_id.tiktok_category_id", store=True, readonly=True)
    tiktok_attribute_id = fields.Many2one(
        "tiktok.attribute",
        required=True,
        domain="[('category_id', '=', category_id), ('attribute_scope', '=', 'sales')]",
        ondelete="cascade",
    )
    tiktok_attribute_external_id = fields.Char(
        string="TikTok Attribute External ID",
        related="tiktok_attribute_id.tiktok_attribute_id",
        store=True,
        readonly=True,
    )
    attribute_name = fields.Char(related="tiktok_attribute_id.name", store=True, readonly=True)
    odoo_attribute_id = fields.Many2one("product.attribute", ondelete="restrict")
    is_required = fields.Boolean(related="tiktok_attribute_id.required", store=True, readonly=True)
    allow_custom_value = fields.Boolean(related="tiktok_attribute_id.allow_custom_value", store=True, readonly=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    @api.constrains("odoo_attribute_id", "binding_id")
    def _check_odoo_attribute_on_template(self):
        for mapping in self.filtered("odoo_attribute_id"):
            template_attribute_ids = set(mapping.binding_id.product_tmpl_id.attribute_line_ids.mapped("attribute_id").ids)
            if mapping.odoo_attribute_id.id not in template_attribute_ids:
                raise ValidationError(
                    _("Odoo attribute %s is not configured on product %s.")
                    % (mapping.odoo_attribute_id.name, mapping.binding_id.product_tmpl_id.display_name)
                )
