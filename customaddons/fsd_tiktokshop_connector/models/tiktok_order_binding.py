# -*- coding: utf-8 -*-
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TikTokOrderBinding(models.Model):
    _name = "tiktok.order.binding"
    _description = "TikTok Order Binding"
    _order = "write_date desc, id desc"

    _shop_order_uniq = models.Constraint(
        "unique(shop_id, tiktok_order_id)",
        "TikTok order ID must be unique per shop.",
    )

    name = fields.Char(compute="_compute_name", store=True)
    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    sale_order_id = fields.Many2one("sale.order", ondelete="set null", copy=False)
    customer_partner_id = fields.Many2one(
        "res.partner",
        related="sale_order_id.partner_id",
        string="Customer",
        store=True,
        readonly=True,
    )
    sale_currency_id = fields.Many2one(
        "res.currency",
        related="sale_order_id.currency_id",
        string="Odoo Currency",
        store=True,
        readonly=True,
    )
    tiktok_order_id = fields.Char(required=True, copy=False, index=True)
    tiktok_order_status = fields.Char(copy=False)
    state = fields.Selection(
        [
            ("unpaid", "Unpaid"),
            ("on_hold", "On Hold"),
            ("awaiting_shipment", "Awaiting Shipment"),
            ("partially_shipping", "Partially Shipping"),
            ("in_transit", "In Transit"),
            ("delivered", "Delivered"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled"),
            ("error", "Error"),
        ],
        required=True,
        default="unpaid",
        copy=False,
    )
    odoo_state = fields.Selection(related="sale_order_id.state", string="Odoo State", store=True, readonly=True)
    sync_status = fields.Selection(
        [
            ("draft", "Draft"),
            ("synced", "Synced"),
            ("updated", "Updated"),
            ("error", "Error"),
            ("ignored", "Ignored"),
        ],
        required=True,
        default="draft",
        copy=False,
    )
    fulfillment_type = fields.Char()
    delivery_type = fields.Char()
    payment_method = fields.Char()
    currency = fields.Char()
    currency_id = fields.Many2one("res.currency", ondelete="set null")
    amount_total = fields.Monetary(currency_field="currency_id")
    shipping_amount = fields.Monetary(currency_field="currency_id")
    discount_amount = fields.Monetary(currency_field="currency_id")
    tax_amount = fields.Monetary(currency_field="currency_id")
    buyer_message = fields.Text()
    seller_note = fields.Text()
    recipient_name = fields.Char()
    recipient_phone = fields.Char()
    shipping_address_json = fields.Text()
    payment_json = fields.Text()
    price_json = fields.Text()
    package_json = fields.Text()
    raw_order_json = fields.Text()
    warning_message = fields.Text()
    last_sync_at = fields.Datetime()
    last_status_sync_at = fields.Datetime()
    last_error_code = fields.Char()
    last_error_message = fields.Text()
    active = fields.Boolean(default=True)
    line_binding_ids = fields.One2many("tiktok.order.line.binding", "order_binding_id", string="Order Lines")

    @api.depends("tiktok_order_id", "sale_order_id.name", "shop_id.name")
    def _compute_name(self):
        for binding in self:
            binding.name = (
                binding.tiktok_order_id
                or binding.sale_order_id.name
                or binding.shop_id.name
                or _("TikTok Order")
            )

    def action_open_sale_order(self):
        self.ensure_one()
        if not self.sale_order_id:
            raise UserError(_("No Odoo sale order is linked to this TikTok order yet."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Sale Order"),
            "res_model": "sale.order",
            "view_mode": "form",
            "res_id": self.sale_order_id.id,
            "target": "current",
        }

    def action_sync_status(self):
        self.ensure_one()
        TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).sync_existing_order_binding(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok Orders"),
                "message": _("TikTok order synced successfully."),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_reprocess_order(self):
        self.ensure_one()
        TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).reprocess_order_binding(self)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok Orders"),
                "message": _("TikTok order reprocessed successfully."),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "reload"},
            },
        }

    def action_create_sale_order(self):
        self.ensure_one()
        if self.sale_order_id:
            raise UserError(_("This TikTok order already has an Odoo sale order."))
        TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).create_sale_order_for_binding(self)
        return self.action_open_sale_order()

    def action_view_raw_json(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("TikTok Order"),
            "res_model": "tiktok.order.binding",
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
        }

    def _update_from_tiktok_payload(self, values):
        self.ensure_one()
        sanitized_values = dict(values or {})
        if sanitized_values.get("sale_order_id") == self.sale_order_id.id:
            sanitized_values.pop("sale_order_id")
        if sanitized_values.get("shop_id") == self.shop_id.id:
            sanitized_values.pop("shop_id")
        if sanitized_values.get("company_id") == self.company_id.id:
            sanitized_values.pop("company_id")
        self.write(sanitized_values)

    def _set_error(self, message, error_code=False, sync_status="error", state="error"):
        self.ensure_one()
        self.write(
            {
                "sync_status": sync_status,
                "state": state,
                "last_error_code": error_code or False,
                "last_error_message": message,
                "last_sync_at": fields.Datetime.now(),
            }
        )

    def _serialize_payload(self, payload):
        if payload in (False, None):
            return False
        if isinstance(payload, str):
            return payload
        return json.dumps(payload, ensure_ascii=False, indent=2, default=str)


class TikTokOrderLineBinding(models.Model):
    _name = "tiktok.order.line.binding"
    _description = "TikTok Order Line Binding"
    _order = "order_binding_id, id"

    _order_line_uniq = models.Constraint(
        "unique(order_binding_id, tiktok_order_line_id)",
        "TikTok order line ID must be unique per TikTok order binding.",
    )

    order_binding_id = fields.Many2one("tiktok.order.binding", required=True, ondelete="cascade", index=True)
    sale_order_line_id = fields.Many2one("sale.order.line", ondelete="set null", copy=False)
    shop_id = fields.Many2one(related="order_binding_id.shop_id", store=True, readonly=True)
    tiktok_order_id = fields.Char(required=True, copy=False)
    tiktok_order_line_id = fields.Char(required=True, copy=False)
    tiktok_product_id = fields.Char()
    tiktok_sku_id = fields.Char(index=True)
    seller_sku = fields.Char()
    product_id = fields.Many2one("product.product", ondelete="set null")
    product_template_id = fields.Many2one(
        "product.template",
        related="product_id.product_tmpl_id",
        store=True,
        readonly=True,
    )
    quantity = fields.Float(default=1.0)
    currency = fields.Char()
    currency_id = fields.Many2one("res.currency", ondelete="set null")
    unit_price = fields.Monetary(currency_field="currency_id")
    subtotal = fields.Monetary(currency_field="currency_id")
    discount_amount = fields.Monetary(currency_field="currency_id")
    tax_amount = fields.Monetary(currency_field="currency_id")
    raw_line_json = fields.Text()
