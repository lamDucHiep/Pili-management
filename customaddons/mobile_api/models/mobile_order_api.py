
import re

from odoo import api, models

DELIVERED_STATUS_CODES = {905, 909, 910, 911, 912}
DELIVERED_PATTERN = re.compile(
    r"delivered|giao thành công|đã giao|da giao|thành công",
    re.IGNORECASE,
)


class MobileOrderAPI(models.AbstractModel):
    _name = "mobile.order.api"
    _description = "Mobile Order API"
    _inherit = "mobile.base.api"


    @api.model
    def _get_goship_shipment_model(self):
        ir_model = self.env["ir.model"].sudo().search(
            [("model", "=", "pili.goship.shipment")], limit=1,
        )
        if not ir_model:
            return None
        return self.env["pili.goship.shipment"]

    @api.model
    def _is_delivered(self, order):
        if order.note and DELIVERED_PATTERN.search(order.note):
            return True
        shipment_model = self._get_goship_shipment_model()
        if not shipment_model:
            return False
        shipments = shipment_model.sudo().search(
            [("sale_order_id", "=", order.id)], limit=5,
        )
        for ship in shipments:
            status_code = ship.status_code if hasattr(ship, "status_code") else None
            if status_code and int(status_code) in DELIVERED_STATUS_CODES:
                return True
        return False

    @api.model
    def _get_status_label(self, order):
        if order.state == "cancel":
            return "Đã hủy"
        if order.delivery_status == "full":
            return "Đã bàn giao cho đơn vị vận chuyển"
        if order.delivery_status in ("started", "partial"):
            return "Đang giao hàng"
        if order.state == "sale":
            return "Đã xác nhận"
        if order.state == "sent":
            return "Đã gửi báo giá"
        return "Chờ xác nhận"

    @api.model
    def _serialize_order_summary(self, order):
        lines_data = []
        for line in order.order_line:
            lines_data.append(
                {
                    "id": line.id,
                    "product_id": line.product_id.id if line.product_id else False,
                    "product_name": line.name or "",
                    "name": line.name or "",
                    "quantity": line.product_uom_qty,
                    "delivered": line.qty_delivered,
                    "invoiced": line.qty_invoiced,
                    "unit_price": line.price_unit,
                    "discount": line.discount or 0,
                    "total": line.price_total,
                },
            )
        shipping_addr = order.partner_shipping_id
        shipment_data = {}
        shipment_model = self._get_goship_shipment_model()
        if shipment_model:
            shipment = shipment_model.sudo().search(
                [("sale_order_id", "=", order.id)], order="id desc", limit=1,
            )
            if shipment:
                shipment_data = {
                    "shipment_id": shipment.id,
                    "shipment_code": shipment.shipment_code if hasattr(shipment, "shipment_code") else "",
                    "tracking_code": shipment.tracking_code if hasattr(shipment, "tracking_code") else "",
                    "shipment_carrier": shipment.carrier if hasattr(shipment, "carrier") else "",
                    "shipment_service_name": shipment.service_name if hasattr(shipment, "service_name") else "",
                    "shipment_status": shipment.status if hasattr(shipment, "status") else "",
                    "shipment_status_text": shipment.status_text if hasattr(shipment, "status_text") else "",
                    "goship_status": shipment.status_code if hasattr(shipment, "status_code") else None,
                    "goship_state": shipment.state if hasattr(shipment, "state") else "",
                }
        payment_method = ""
        payment_state = ""
        if hasattr(order, "pili_payment_method"):
            payment_method = order.pili_payment_method or ""
        if hasattr(order, "pili_payment_state"):
            payment_state = order.pili_payment_state or ""
        return {
            "id": order.id,
            "name": order.name,
            "state": order.state,
            "invoice_status": order.invoice_status,
            "delivery_status": order.delivery_status,
            "status_label": self._get_status_label(order),
            "amount_total": order.amount_total,
            "date_order": str(order.date_order) if order.date_order else "",
            "client_order_ref": order.client_order_ref or "",
            "payment_method": payment_method,
            "payment_state": payment_state,
            "lines": lines_data,
            "shipping_address": {
                "id": shipping_addr.id if shipping_addr else False,
                "name": shipping_addr.name or "" if shipping_addr else "",
                "phone": shipping_addr.phone or "" if shipping_addr else "",
                "street": shipping_addr.street or "" if shipping_addr else "",
                "full_address": shipping_addr.full_address if shipping_addr and hasattr(shipping_addr, "full_address") else "",
            },
            **shipment_data,
        }

    @api.model
    def list(self, limit=20):
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        limit = min(int(limit or 20), 200)
        orders = self.env["sale.order"].sudo().search(
            [("partner_id", "=", partner.id)],
            order="date_order desc, id desc",
            limit=limit,
        )
        data = [self._serialize_order_summary(o) for o in orders]
        return {"success": True, "data": data}

    @api.model
    def detail(self, orderId=None):
        if not orderId:
            return {"success": False, "error": "orderId_required"}
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        order = self.env["sale.order"].sudo().search(
            [("id", "=", int(orderId)), ("partner_id", "=", partner.id)],
            limit=1,
        )
        if not order:
            return {"success": False, "error": "not_found"}
        summary = self._serialize_order_summary(order)
        rated_product_ids = []
        ratings = self.env["rating.rating"].sudo().search(
            [
                ("res_model", "=", "product.template"),
                ("partner_id", "=", partner.id),
                ("parent_res_model", "=", "sale.order"),
                ("parent_res_id", "=", order.id),
                ("consumed", "=", True),
            ],
            limit=100,
        )
        for r in ratings:
            tmpl = self.env["product.template"].sudo().browse(r.res_id)
            if tmpl.exists():
                variants = self.env["product.product"].sudo().search(
                    [("product_tmpl_id", "=", tmpl.id)], limit=1,
                )
                if variants:
                    rated_product_ids.append(variants.id)
        summary["rated_product_ids"] = rated_product_ids
        payment_data = {}
        if hasattr(order, "pili_payment_transaction_id") and order.pili_payment_transaction_id:
            tx = self.env["payment.transaction"].sudo().browse(
                order.pili_payment_transaction_id,
            )
            if tx.exists():
                payment_data = {
                    "id": tx.id,
                    "amount": tx.amount,
                    "state": tx.state,
                    "provider_code": tx.provider_code if hasattr(tx, "provider_code") else "",
                    "payos_status": tx.payos_status if hasattr(tx, "payos_status") else "",
                    "payos_checkout_url": tx.payos_checkout_url if hasattr(tx, "payos_checkout_url") else "",
                    "reference": tx.reference or "",
                }
        summary["payment"] = payment_data
        totals = {
            "subtotal": order.amount_untaxed,
            "tax": order.amount_tax,
            "total": order.amount_total,
            "reward_amount": order.reward_amount if hasattr(order, "reward_amount") else 0,
            "shipping_fee": 0,
        }
        for line in order.order_line:
            if line.product_id and line.product_id.type == "service":
                if (line.product_id.default_code in ("SHIP", "SHIPPING", "GHN", "GHTK")
                        or "phí vận chuyển" in (line.name or "").lower()):
                    totals["shipping_fee"] += line.price_subtotal
        summary["totals"] = totals
        return {"success": True, "data": summary}

    @api.model
    def submit_rating(self, orderId=None, productId=None, rating=None):
        if not orderId or not productId or rating is None:
            return {"success": False, "error": "missing_fields"}
        try:
            rating_val = int(rating)
        except (ValueError, TypeError):
            return {"success": False, "error": "invalid_rating"}
        if rating_val < 1 or rating_val > 5:
            return {"success": False, "error": "invalid_rating",
                    "message": "Rating phải từ 1 đến 5"}
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        product = self.env["product.product"].sudo().browse(int(productId))
        if not product.exists():
            return {"success": False, "error": "product_not_found"}
        template_id = product.product_tmpl_id.id
        order = self.env["sale.order"].sudo().search(
            [("id", "=", int(orderId)), ("partner_id", "=", partner.id)],
            limit=1,
        )
        if not order:
            return {"success": False, "error": "order_not_found"}
        if not self._is_delivered(order):
            return {"success": False, "error": "not_delivered",
                    "message": "Chỉ được đánh giá sau khi đã nhận hàng"}
        product_in_order = any(
            line.product_id.id == product.id
            or line.product_id.product_tmpl_id.id == template_id
            for line in order.order_line
        )
        if not product_in_order:
            return {"success": False, "error": "product_not_in_order",
                    "message": "Sản phẩm không thuộc đơn hàng này"}
        existing = self.env["rating.rating"].sudo().search(
            [
                ("res_model", "=", "product.template"),
                ("res_id", "=", template_id),
                ("partner_id", "=", partner.id),
                ("parent_res_model", "=", "sale.order"),
                ("parent_res_id", "=", order.id),
            ],
            limit=1,
        )
        if existing:
            return {"success": False, "error": "already_rated",
                    "message": "Bạn đã đánh giá sản phẩm này rồi"}
        tmpl_model = self.env["ir.model"].sudo().search(
            [("model", "=", "product.template")], limit=1,
        )
        order_model = self.env["ir.model"].sudo().search(
            [("model", "=", "sale.order")], limit=1,
        )
        new_rating = self.env["rating.rating"].sudo().create(
            {
                "res_model_id": tmpl_model.id,
                "res_model": "product.template",
                "res_id": template_id,
                "parent_res_model_id": order_model.id,
                "parent_res_model": "sale.order",
                "parent_res_id": order.id,
                "partner_id": partner.id,
                "rating": rating_val,
                "consumed": True,
            },
        )
        return {"success": True, "rating_id": new_rating.id}
