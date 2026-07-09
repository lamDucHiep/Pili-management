from odoo import models

_GOSHIP_STATUS_LABELS = {
    "901": "Đã xác nhận",
    "902": "Chờ lấy hàng",
    "903": "Đã lấy hàng",
    "904": "Đang giao hàng",
    "905": "Giao thành công",
    "906": "Giao thất bại",
    "907": "Đang hoàn hàng",
    "908": "Hoàn hàng thất bại",
    "909": "Đã nhận lại hàng",
    "910": "Đang chuyển hoàn",
    "911": "Chuyển hoàn thành công",
    "912": "Đang trả hàng cho ĐVVC",
    "913": "Đã hủy",
    "914": "Sự cố vận chuyển",
    "916": "Hết hàng",
    "917": "Lỗi tạo vận đơn",
    "918": "Bàn giao ĐVVC thành công",
    "919": "Bàn giao ĐVVC thất bại",
    "1000": "Lỗi hệ thống",
}

_GOSHIP_DELIVERED_CODES = {"905", "909", "911"}
_GOSHIP_SHIPPING_CODES = {"902", "903", "904", "907", "910", "912", "918"}
_GOSHIP_FAILED_CODES = {"906", "908", "914", "916", "917", "919", "1000"}


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _pili_portal_has_pending_payos(self):
        self.ensure_one()
        pending_tx = self.transaction_ids.filtered(
            lambda tx: tx.provider_code == "payos" and tx.state in ("draft", "pending"),
        )
        return bool(pending_tx) or (
            "pili_payment_state" in self._fields
            and self.pili_payment_state == "pending"
        )

    def _pili_portal_goship_status(self):
        self.ensure_one()
        if "pili_goship_shipment_ids" not in self._fields:
            return None
        shipments = self.pili_goship_shipment_ids
        if not shipments:
            return None
        created = shipments.filtered(lambda shipment: shipment.state == "created")
        shipment = (
            created.sorted("create_date", reverse=True)[:1]
            or shipments.sorted("create_date", reverse=True)[:1]
        )
        if not shipment:
            return None
        shipment = shipment[0]
        code = str(shipment.status or "").strip()
        label = (
            (shipment.status_text or "").strip()
            or _GOSHIP_STATUS_LABELS.get(code)
            or code
        )
        if not label:
            return None
        if code in _GOSHIP_DELIVERED_CODES or "giao thành công" in label.lower():
            css_code = "delivered"
        elif code in _GOSHIP_FAILED_CODES or code == "913":
            css_code = "failed" if code != "913" else "cancelled"
        elif code in _GOSHIP_SHIPPING_CODES or "đang giao" in label.lower():
            css_code = "shipping"
        elif code == "901":
            css_code = "processing"
        else:
            css_code = "shipping"
        return {"label": label, "code": css_code}

    def _pili_portal_customer_status(self):
        """Customer-facing Vietnamese status for portal list/detail."""
        self.ensure_one()

        if self.state == "cancel":
            return {"label": "Đã hủy", "code": "cancelled"}
        if self.state == "draft":
            return {"label": "Chưa hoàn tất", "code": "draft"}
        if self.state == "sent":
            return {"label": "Chờ xác nhận", "code": "pending"}

        if self._pili_portal_has_pending_payos():
            return {"label": "Chờ thanh toán", "code": "payment_pending"}

        goship_status = self._pili_portal_goship_status()
        if goship_status:
            return goship_status

        if "delivery_status" in self._fields:
            if self.delivery_status == "full":
                return {"label": "Đã giao hàng", "code": "delivered"}
            if self.delivery_status in ("partial", "started"):
                return {"label": "Đang giao hàng", "code": "shipping"}
            if self.delivery_status == "pending":
                return {"label": "Đang xử lý", "code": "processing"}

        return {"label": "Đã xác nhận", "code": "confirmed"}
