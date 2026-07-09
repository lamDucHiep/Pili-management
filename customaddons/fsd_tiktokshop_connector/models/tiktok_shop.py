# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TikTokShop(models.Model):
    _name = "tiktok.shop"
    _description = "TikTok Shop"
    _order = "name"

    _shop_id_per_config_uniq = models.Constraint(
        "unique(config_id, shop_id)",
        "TikTok Shop ID must be unique per configuration.",
    )
    _shop_cipher_per_config_uniq = models.Constraint(
        "unique(config_id, shop_cipher)",
        "TikTok shop cipher must be unique per configuration.",
    )

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    config_id = fields.Many2one(
        "tiktok.shop.config",
        string="Configuration",
        required=True,
        ondelete="cascade",
    )
    shop_id = fields.Char(string="Shop ID")
    shop_cipher = fields.Char(required=True)
    seller_name = fields.Char()
    region = fields.Char()
    access_token = fields.Text()
    refresh_token = fields.Text()
    access_token_expire_at = fields.Datetime()
    refresh_token_expire_at = fields.Datetime()
    token_last_refreshed_at = fields.Datetime()
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("authorized", "Authorized"),
            ("expired", "Expired"),
            ("error", "Error"),
        ],
        required=True,
        default="draft",
    )
    active = fields.Boolean(default=True)
    api_log_ids = fields.One2many("tiktok.api.log", "shop_id", string="API Logs")
    category_ids = fields.One2many("tiktok.category", "shop_id", string="Categories")
    category_rule_ids = fields.One2many("tiktok.category.rule", "shop_id", string="Category Rules")
    warehouse_ids = fields.One2many("tiktok.warehouse", "shop_id", string="Warehouses")
    attribute_ids = fields.One2many("tiktok.attribute", "shop_id", string="Category Attributes")
    import_batch_ids = fields.One2many("tiktok.product.import.batch", "shop_id", string="Import Batches")
    import_line_ids = fields.One2many("tiktok.product.import.line", "shop_id", string="Import Lines")
    order_binding_ids = fields.One2many("tiktok.order.binding", "shop_id", string="Order Bindings")
    order_sync_enabled = fields.Boolean(default=False)
    order_sync_from_date = fields.Datetime()
    last_order_sync_at = fields.Datetime()
    last_order_cursor = fields.Char()
    order_sync_batch_size = fields.Integer(default=50)
    order_sync_status_filter = fields.Char()
    default_order_warehouse_id = fields.Many2one(
        "stock.warehouse",
        domain="[('company_id', '=', company_id)]",
        ondelete="set null",
    )
    default_customer_id = fields.Many2one(
        "res.partner",
        domain="[('company_id', 'in', [False, company_id])]",
        ondelete="set null",
    )
    create_customer_from_tiktok_order = fields.Boolean(default=True)
    auto_confirm_sale_order = fields.Boolean(default=False)
    auto_create_invoice = fields.Boolean(default=False)
    auto_create_delivery = fields.Boolean(default=False)
    order_import_tax_policy = fields.Selection(
        [
            ("ignore_tax", "Ignore Tax"),
            ("use_tiktok_tax", "Use TikTok Tax"),
            ("map_tax", "Map Tax"),
        ],
        required=True,
        default="ignore_tax",
    )
    order_import_discount_product_id = fields.Many2one(
        "product.product",
        domain="[('company_id', 'in', [False, company_id])]",
        ondelete="set null",
    )
    order_import_shipping_product_id = fields.Many2one(
        "product.product",
        domain="[('company_id', 'in', [False, company_id])]",
        ondelete="set null",
    )
    product_binding_count = fields.Integer(compute="_compute_connector_counts")
    import_batch_count = fields.Integer(compute="_compute_connector_counts")
    need_mapping_line_count = fields.Integer(compute="_compute_connector_counts")
    order_binding_count = fields.Integer(compute="_compute_connector_counts")

    def _compute_connector_counts(self):
        ProductBinding = self.env["tiktok.product.binding"].sudo()
        ImportBatch = self.env["tiktok.product.import.batch"].sudo()
        ImportLine = self.env["tiktok.product.import.line"].sudo()
        OrderBinding = self.env["tiktok.order.binding"].sudo()
        for shop in self:
            shop.product_binding_count = ProductBinding.search_count([("shop_id", "=", shop.id)])
            shop.import_batch_count = ImportBatch.search_count([("shop_id", "=", shop.id)])
            shop.need_mapping_line_count = ImportLine.search_count(
                [("shop_id", "=", shop.id), ("state", "=", "need_mapping")]
            )
            shop.order_binding_count = OrderBinding.search_count([("shop_id", "=", shop.id)])

    @api.model
    def cron_update_expired_tokens(self):
        self.search([])._update_token_state()

    def _refresh_token_if_needed(self):
        self.ensure_one()
        self._update_token_state()
        if self.state == "expired" or (
            self.access_token_expire_at
            and fields.Datetime.now()
            >= fields.Datetime.add(self.access_token_expire_at, hours=-6)
        ):
            TikTokService(self.env, self.config_id, shop=self).refresh_token()

    def _update_token_state(self):
        now = fields.Datetime.now()
        for shop in self:
            if shop.access_token_expire_at and shop.access_token_expire_at <= now:
                shop.state = "expired"
            elif shop.access_token and shop.refresh_token:
                shop.state = "authorized"

    def action_sync_categories(self):
        self.ensure_one()
        result = TikTokService(self.env, self.config_id, shop=self).sync_category_tree(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok categories synced: %s") % result["count"],
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_sync_category_attributes(self):
        self.ensure_one()
        result = TikTokService(self.env, self.config_id, shop=self).sync_attributes_for_categories(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok category attributes synced: %s categories, %s errors")
                % (result["synced_categories"], result["error_count"]),
                "type": "success" if not result["error_count"] else "warning",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_sync_category_rules(self):
        self.ensure_one()
        result = TikTokService(self.env, self.config_id, shop=self).sync_category_rules_for_categories(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok category rules synced: %s categories, %s errors")
                % (result["synced_categories"], result["error_count"]),
                "type": "success" if not result["error_count"] else "warning",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_sync_warehouses(self):
        self.ensure_one()
        result = TikTokService(self.env, self.config_id, shop=self).sync_warehouses(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("TikTok warehouses synced: %s") % result["count"],
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def action_import_products(self):
        self.ensure_one()
        batch = TikTokService(self.env, self.config_id, shop=self).import_products_for_shop(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _(
                    "Product import finished. Products: %(products)s, Created: %(created)s, Updated: %(updated)s, Need Mapping: %(mapping)s, Errors: %(errors)s"
                )
                % {
                    "products": batch.total_products,
                    "created": batch.created_bindings,
                    "updated": batch.updated_bindings,
                    "mapping": batch.unmatched_skus,
                    "errors": batch.error_count,
                },
                "type": "success" if batch.state == "done" else "warning",
                "sticky": False,
                "next": batch.action_view_lines(),
            },
        }

    def action_sync_orders_now(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Sync Orders"),
            "res_model": "tiktok.order.sync.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_shop_id": self.id,
                "default_date_from": self.last_order_sync_at or self.order_sync_from_date or fields.Datetime.now(),
                "default_limit": self.order_sync_batch_size or 50,
                "default_status": self.order_sync_status_filter or False,
            },
        }

    def action_view_product_bindings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Product Bindings"),
            "res_model": "tiktok.product.binding",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "target": "current",
            "domain": [("shop_id", "=", self.id)],
            "context": {"default_shop_id": self.id},
        }

    def action_view_import_batches(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Batches"),
            "res_model": "tiktok.product.import.batch",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "target": "current",
            "domain": [("shop_id", "=", self.id)],
            "context": {"default_shop_id": self.id},
        }

    def action_view_need_mapping_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Need Mapping Lines"),
            "res_model": "tiktok.product.import.line",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "target": "current",
            "domain": [("shop_id", "=", self.id), ("state", "=", "need_mapping")],
            "context": {"default_shop_id": self.id},
        }

    def action_view_order_bindings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("TikTok Orders"),
            "res_model": "tiktok.order.binding",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "target": "current",
            "domain": [("shop_id", "=", self.id)],
            "context": {"default_shop_id": self.id},
        }

    @api.model
    def cron_sync_orders(self):
        shops = self.search([("order_sync_enabled", "=", True), ("state", "=", "authorized"), ("active", "=", True)])
        for shop in shops:
            try:
                TikTokService(self.env, shop.config_id, shop=shop).sync_orders_for_shop(shop)
            except UserError:
                continue

    @api.constrains("shop_cipher")
    def _check_shop_cipher_required(self):
        for shop in self:
            if not shop.shop_cipher:
                raise ValidationError(_("TikTok shop cipher is required."))

    @api.model_create_multi
    def create(self, vals_list):
        sanitized_vals_list = []
        for vals in vals_list:
            sanitized_vals_list.append(self._sanitize_manual_shop_values(vals))
        return super().create(sanitized_vals_list)

    def write(self, vals):
        sanitized_vals = self._sanitize_manual_shop_values(vals)
        return super().write(sanitized_vals)

    def unlink(self):
        protected_shops = self.filtered(lambda shop: shop._has_related_business_records())
        if protected_shops:
            raise UserError(
                _("You cannot delete TikTok shops that already have mapping or order data. Archive them instead.")
            )
        return super().unlink()

    def _sanitize_manual_shop_values(self, vals):
        vals = dict(vals)
        if self.env.context.get("allow_tiktok_shop_sync"):
            return vals
        if "shop_id" in vals and vals.get("shop_id"):
            raise ValidationError(_("TikTok shop_id is synced from API and cannot be entered manually."))
        return vals

    def _has_related_business_records(self):
        self.ensure_one()
        relations_to_check = [
            ("tiktok.product.binding", [("shop_id", "=", self.id)]),
            ("tiktok.product.mapping", [("shop_id", "=", self.id)]),
            ("tiktok.order.binding", [("shop_id", "=", self.id)]),
        ]
        for model_name, domain in relations_to_check:
            if model_name in self.env:
                if self.env[model_name].sudo().search_count(domain):
                    return True
        return False
