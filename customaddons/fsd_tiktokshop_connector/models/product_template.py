# -*- coding: utf-8 -*-
from odoo import _, Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class ProductTemplate(models.Model):
    _inherit = "product.template"

    tiktok_shop_id = fields.Many2one("tiktok.shop", string="TikTok Shop", ondelete="set null")
    tiktok_category_id = fields.Many2one(
        "tiktok.category",
        string="TikTok Category",
        domain="[('shop_id', '=', tiktok_shop_id), ('is_leaf', '=', True)]",
        ondelete="set null",
    )
    tiktok_category_mapping_id = fields.Many2one(
        "tiktok.category.mapping",
        string="Category Mapping",
        compute="_compute_tiktok_category_mapping_id",
        store=False,
    )
    tiktok_attribute_line_ids = fields.One2many(
        "tiktok.product.attribute.line",
        "product_tmpl_id",
        string="TikTok Attribute Values",
    )
    tiktok_binding_ids = fields.One2many("tiktok.product.binding", "product_tmpl_id", string="TikTok Bindings")
    tiktok_binding_count = fields.Integer(compute="_compute_tiktok_binding_count")

    def _compute_tiktok_binding_count(self):
        binding_data = self.env["tiktok.product.binding"].sudo().read_group(
            [("product_tmpl_id", "in", self.ids)],
            ["product_tmpl_id"],
            ["product_tmpl_id"],
        )
        count_by_product = {
            item["product_tmpl_id"][0]: item["product_tmpl_id_count"]
            for item in binding_data
            if item.get("product_tmpl_id")
        }
        for product in self:
            product.tiktok_binding_count = count_by_product.get(product.id, 0)

    def _compute_tiktok_category_mapping_id(self):
        Mapping = self.env["tiktok.category.mapping"].sudo()
        for product in self:
            product.tiktok_category_mapping_id = Mapping.search(
                [
                    ("shop_id", "=", product.tiktok_shop_id.id),
                    ("odoo_category_id", "=", product.categ_id.id),
                ],
                limit=1,
            )

    @api.onchange("tiktok_shop_id", "tiktok_category_id")
    def _onchange_tiktok_category_setup(self):
        for product in self:
            product._sync_tiktok_category_attributes_if_needed()
            product._ensure_required_tiktok_attribute_lines()

    def _get_tiktok_service(self):
        self.ensure_one()
        if not self.tiktok_shop_id:
            return False
        return TikTokService(
            self.env,
            self.tiktok_shop_id.config_id,
            shop=self.tiktok_shop_id,
        )

    def _sync_tiktok_category_attributes_if_needed(self):
        for product in self:
            if not product.tiktok_shop_id or not product.tiktok_category_id:
                continue
            if not product.tiktok_category_id.is_leaf:
                continue
            if product.tiktok_category_id.attribute_ids:
                continue
            service = product._get_tiktok_service()
            if service:
                service.sync_category_attributes(product.tiktok_category_id)

    def _ensure_required_tiktok_attribute_lines(self):
        for product in self:
            category = product.tiktok_category_id
            if not category:
                continue
            existing_attribute_ids = set(product.tiktok_attribute_line_ids.mapped("attribute_id").ids)
            missing_commands = []
            for attribute in category.attribute_ids.filtered(
                lambda attr: attr.required and attr.attribute_scope == "product"
            ):
                if attribute.id in existing_attribute_ids:
                    continue
                missing_commands.append(
                    Command.create(
                        {
                            "attribute_id": attribute.id,
                        }
                    )
                )
            if missing_commands:
                product.update(
                    {
                        "tiktok_attribute_line_ids": missing_commands,
                    }
                )

    def action_check_tiktok_listing_rules(self):
        self.ensure_one()
        if not self.tiktok_shop_id:
            raise UserError(_("Select a TikTok shop before checking listing rules."))
        if not self.tiktok_category_id:
            raise UserError(_("Select a TikTok category before checking listing rules."))
        service = self._get_tiktok_service()
        self._sync_tiktok_category_attributes_if_needed()
        rules = service.check_listing_prerequisites(self.tiktok_category_id)
        warning_count = len(rules.get("warnings", [])) if isinstance(rules, dict) else 0
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _(
                    "TikTok listing rules loaded successfully. Required attributes: %(required)s, warnings: %(warnings)s"
                )
                % {
                    "required": len(self.tiktok_category_id.attribute_ids.filtered(lambda attr: attr.required)),
                    "warnings": warning_count,
                },
                "type": "success",
                "sticky": False,
            },
        }

    def action_push_to_tiktok(self):
        self.ensure_one()
        self._sync_tiktok_category_attributes_if_needed()
        self._ensure_required_tiktok_attribute_lines()
        self._get_tiktok_service().validate_product_listing(self)
        raise UserError(_("TikTok product push is not implemented yet."))

    def action_create_product_binding(self):
        self.ensure_one()
        if self.tiktok_shop_id:
            binding = self.env["tiktok.product.binding"].search(
                [
                    ("shop_id", "=", self.tiktok_shop_id.id),
                    ("product_tmpl_id", "=", self.id),
                ],
                limit=1,
            )
            if not binding:
                binding = self.env["tiktok.product.binding"].create(
                    {
                        "shop_id": self.tiktok_shop_id.id,
                        "product_tmpl_id": self.id,
                        "tiktok_category_id": self.tiktok_category_id.id or False,
                    }
                )
            return {
                "type": "ir.actions.act_window",
                "res_model": "tiktok.product.binding",
                "view_mode": "form",
                "res_id": binding.id,
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Create TikTok Listing"),
            "res_model": "tiktok.product.binding",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_product_tmpl_id": self.id,
                "default_shop_id": self.tiktok_shop_id.id or False,
                "default_tiktok_category_id": self.tiktok_category_id.id or False,
            },
        }

    def action_open_tiktok_bindings(self):
        self.ensure_one()
        action = {
            "type": "ir.actions.act_window",
            "name": _("TikTok Listings"),
            "res_model": "tiktok.product.binding",
            "view_mode": "list,form",
            "domain": [("product_tmpl_id", "=", self.id)],
            "target": "current",
            "context": {"default_product_tmpl_id": self.id},
        }
        if self.tiktok_binding_count == 1:
            action.update(
                {
                    "view_mode": "form",
                    "res_id": self.tiktok_binding_ids[:1].id,
                }
            )
        return action


class TikTokProductAttributeLine(models.Model):
    _name = "tiktok.product.attribute.line"
    _description = "TikTok Product Attribute Line"
    _order = "binding_id, product_tmpl_id, sequence, attribute_id"

    product_tmpl_id = fields.Many2one("product.template", ondelete="cascade")
    binding_id = fields.Many2one("tiktok.product.binding", ondelete="cascade")
    shop_id = fields.Many2one(related="binding_id.shop_id", store=True, readonly=True)
    attribute_id = fields.Many2one("tiktok.attribute", required=True, ondelete="cascade")
    tiktok_attribute_id = fields.Many2one(
        "tiktok.attribute",
        compute="_compute_tiktok_attribute_id",
        store=True,
        readonly=True,
    )
    tiktok_attribute_external_id = fields.Char(
        string="TikTok Attribute External ID",
        related="attribute_id.tiktok_attribute_id",
        store=True,
        readonly=True,
    )
    attribute_name = fields.Char(related="attribute_id.name", store=True, readonly=True)
    attribute_scope = fields.Selection(related="attribute_id.attribute_scope", store=True, readonly=True)
    category_id = fields.Many2one(related="attribute_id.category_id", store=True, readonly=True)
    is_required = fields.Boolean(related="attribute_id.required", store=True, readonly=True)
    is_sale_attribute = fields.Boolean(related="attribute_id.is_sale_attribute", store=True, readonly=True)
    allow_custom_value = fields.Boolean(related="attribute_id.allow_custom_value", store=True, readonly=True)
    input_type = fields.Selection(related="attribute_id.input_type", store=True, readonly=True)
    mapping_type = fields.Selection(
        [
            ("manual", "Manual"),
            ("fixed", "Fixed"),
            ("odoo_field", "Odoo Field"),
            ("odoo_attribute", "Odoo Attribute"),
            ("none", "None"),
        ],
        required=True,
        default="none",
    )
    manual_value = fields.Text()
    fixed_value = fields.Text()
    odoo_field_name = fields.Char()
    odoo_attribute_id = fields.Many2one("product.attribute", ondelete="restrict")
    tiktok_value_id = fields.Many2one(
        "tiktok.attribute.value",
        domain="[('attribute_id', '=', attribute_id)]",
        ondelete="set null",
    )
    value_text = fields.Char()
    value_number = fields.Float()
    value_boolean = fields.Boolean()
    value_image_url = fields.Char()
    value_display = fields.Char(compute="_compute_value_display")
    attribute_value_id = fields.Many2one(
        "tiktok.attribute.value",
        domain="[('attribute_id', '=', attribute_id)]",
        ondelete="set null",
    )
    sequence = fields.Integer(default=10)
    is_valid = fields.Boolean(compute="_compute_mapping_validation", store=False)
    validation_message = fields.Text(compute="_compute_mapping_validation", store=False)
    raw_mapping = fields.Text()
    active = fields.Boolean(default=True)

    @api.depends("attribute_id")
    def _compute_tiktok_attribute_id(self):
        for line in self:
            line.tiktok_attribute_id = line.attribute_id

    @api.depends(
        "input_type",
        "attribute_value_id.name",
        "value_text",
        "value_number",
        "value_boolean",
        "value_image_url",
        "manual_value",
        "fixed_value",
        "tiktok_value_id.name",
    )
    def _compute_value_display(self):
        for line in self:
            if line.input_type == "enum":
                line.value_display = (
                    line.tiktok_value_id.name
                    or line.attribute_value_id.name
                    or line.manual_value
                    or line.fixed_value
                    or ""
                )
            elif line.input_type == "number":
                line.value_display = "" if line.value_number in (False, None) else str(line.value_number)
            elif line.input_type == "boolean":
                line.value_display = _("Yes") if line.value_boolean else _("No")
            elif line.input_type == "image":
                line.value_display = line.value_image_url or ""
            else:
                line.value_display = line.manual_value or line.fixed_value or line.value_text or ""

    @api.depends(
        "mapping_type",
        "manual_value",
        "fixed_value",
        "odoo_field_name",
        "odoo_attribute_id",
        "tiktok_value_id",
        "is_required",
    )
    def _compute_mapping_validation(self):
        for line in self:
            message = False
            is_valid = True
            if line.is_required and line.mapping_type == "none":
                is_valid = False
                message = _("Required TikTok attribute must be mapped.")
            elif line.mapping_type == "manual" and not (line.manual_value or line.tiktok_value_id):
                is_valid = False
                message = _("Enter a manual value or choose a TikTok value.")
            elif line.mapping_type == "fixed" and not (line.fixed_value or line.tiktok_value_id):
                is_valid = False
                message = _("Enter a fixed value or choose a TikTok value.")
            elif line.mapping_type == "odoo_field" and not line.odoo_field_name:
                is_valid = False
                message = _("Select an Odoo field name.")
            elif line.mapping_type == "odoo_attribute" and not line.odoo_attribute_id:
                is_valid = False
                message = _("Select an Odoo attribute.")
            line.is_valid = is_valid
            line.validation_message = message

    @api.constrains("binding_id", "attribute_id", "product_tmpl_id")
    def _check_unique_attribute_per_scope(self):
        for line in self:
            if line.binding_id:
                duplicate = self.search(
                    [
                        ("id", "!=", line.id),
                        ("binding_id", "=", line.binding_id.id),
                        ("attribute_id", "=", line.attribute_id.id),
                        ("active", "=", True),
                    ],
                    limit=1,
                )
                if duplicate:
                    raise ValidationError(_("A TikTok attribute can only be mapped once per binding."))
            elif line.product_tmpl_id:
                duplicate = self.search(
                    [
                        ("id", "!=", line.id),
                        ("binding_id", "=", False),
                        ("product_tmpl_id", "=", line.product_tmpl_id.id),
                        ("attribute_id", "=", line.attribute_id.id),
                        ("active", "=", True),
                    ],
                    limit=1,
                )
                if duplicate:
                    raise ValidationError(_("A product can only have one value per TikTok attribute."))

    def get_effective_value(self):
        self.ensure_one()
        if self.input_type == "enum":
            return self.tiktok_value_id or self.attribute_value_id
        if self.input_type == "number":
            return self.value_number
        if self.input_type == "boolean":
            return self.value_boolean if self.value_boolean else False
        if self.input_type == "image":
            return self.value_image_url
        if self.manual_value:
            return self.manual_value
        if self.fixed_value:
            return self.fixed_value
        return self.value_text

    def _check_required_value(self):
        for line in self:
            if line.input_type == "enum" and not (line.tiktok_value_id or line.attribute_value_id):
                raise ValidationError(_("Select a TikTok attribute value."))
            elif line.input_type == "number" and line.value_number in (False, None):
                raise ValidationError(_("Enter a TikTok numeric attribute value."))
            elif line.input_type == "image" and not line.value_image_url:
                raise ValidationError(_("Enter a TikTok image attribute URL."))
            elif line.input_type == "text" and not (line.manual_value or line.fixed_value or line.value_text):
                raise ValidationError(_("Enter a TikTok text attribute value."))
