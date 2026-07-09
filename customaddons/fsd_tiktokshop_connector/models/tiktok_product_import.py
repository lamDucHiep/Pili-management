# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TikTokProductImportBatch(models.Model):
    _name = "tiktok.product.import.batch"
    _description = "TikTok Product Import Batch"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("New Import Batch"))
    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("running", "Running"),
            ("done", "Done"),
            ("error", "Error"),
        ],
        required=True,
        default="draft",
    )
    started_at = fields.Datetime()
    finished_at = fields.Datetime()
    total_products = fields.Integer(default=0)
    created_bindings = fields.Integer(default=0)
    updated_bindings = fields.Integer(default=0)
    matched_skus = fields.Integer(default=0)
    unmatched_skus = fields.Integer(default=0)
    error_count = fields.Integer(default=0)
    log = fields.Text()
    raw_response = fields.Text()
    line_ids = fields.One2many("tiktok.product.import.line", "batch_id")

    @api.model_create_multi
    def create(self, vals_list):
        prepared_vals_list = []
        for vals in vals_list:
            prepared_vals = dict(vals)
            if not prepared_vals.get("name"):
                shop = self.env["tiktok.shop"].browse(prepared_vals.get("shop_id"))
                prepared_vals["name"] = _("Import %(shop)s %(date)s") % {
                    "shop": shop.display_name or _("TikTok Shop"),
                    "date": fields.Datetime.now(),
                }
            prepared_vals_list.append(prepared_vals)
        return super().create(prepared_vals_list)

    def action_view_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Lines"),
            "res_model": "tiktok.product.import.line",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "target": "current",
            "domain": [("batch_id", "=", self.id)],
            "context": {"default_batch_id": self.id, "default_shop_id": self.shop_id.id},
        }


class TikTokProductImportLine(models.Model):
    _name = "tiktok.product.import.line"
    _description = "TikTok Product Import Line"
    _order = "create_date desc, id desc"

    _batch_product_sku_unique = models.Constraint(
        "unique(batch_id, tiktok_product_id, tiktok_sku_id)",
        "A TikTok product SKU can only appear once per import batch.",
    )

    batch_id = fields.Many2one("tiktok.product.import.batch", required=True, ondelete="cascade")
    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    tiktok_product_id = fields.Char(required=True, index=True)
    tiktok_sku_id = fields.Char(index=True)
    seller_sku = fields.Char(index=True)
    barcode = fields.Char()
    tiktok_title = fields.Char()
    tiktok_variant_name = fields.Char()
    matched_product_tmpl_id = fields.Many2one("product.template", ondelete="set null")
    matched_product_id = fields.Many2one("product.product", ondelete="set null")
    product_binding_id = fields.Many2one("tiktok.product.binding", ondelete="set null")
    sku_binding_id = fields.Many2one("tiktok.sku.binding", ondelete="set null")
    match_method = fields.Selection(
        [
            ("existing_binding", "Existing Binding"),
            ("seller_sku", "Seller SKU"),
            ("barcode", "Barcode"),
            ("manual", "Manual"),
            ("none", "None"),
        ],
        default="none",
    )
    match_confidence = fields.Float(default=0.0)
    state = fields.Selection(
        [
            ("matched", "Matched"),
            ("need_mapping", "Need Mapping"),
            ("imported", "Imported"),
            ("ignored", "Ignored"),
            ("error", "Error"),
        ],
        required=True,
        default="need_mapping",
    )
    raw_product_data = fields.Text()
    raw_sku_data = fields.Text()
    error = fields.Text()

    @api.constrains("matched_product_tmpl_id", "matched_product_id")
    def _check_variant_matches_template(self):
        for line in self:
            if line.matched_product_tmpl_id and line.matched_product_id:
                if line.matched_product_id.product_tmpl_id != line.matched_product_tmpl_id:
                    raise ValidationError(_("The selected Odoo variant must belong to the selected Odoo template."))

    def action_apply_mapping(self):
        self.ensure_one()
        if not self.matched_product_id:
            raise UserError(_("Select an Odoo variant before applying manual mapping."))
        if self.matched_product_tmpl_id and self.matched_product_id.product_tmpl_id != self.matched_product_tmpl_id:
            raise UserError(_("The selected Odoo variant must belong to the selected Odoo template."))
        service = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id)
        service._apply_manual_mapping(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("Manual mapping applied successfully."),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_ignore(self):
        self.write({"state": "ignored", "error": False})
        return True

    def action_reset_to_need_mapping(self):
        self.write({"state": "need_mapping", "error": False})
        return True
