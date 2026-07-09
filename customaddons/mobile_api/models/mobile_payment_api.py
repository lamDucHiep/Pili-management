
from odoo import api, models


class MobilePaymentAPI(models.AbstractModel):
    _inherit = "mobile.base.api"
    _name = "mobile.payment.api"
    _description = "Mobile Payment API"

    @api.model
    def payos_create(self, orderId=None, returnUrl=None, cancelUrl=None):
        if not orderId:
            return {"success": False, "error": "orderId_required"}
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        order = self.env["sale.order"].sudo().search(
            [("id", "=", int(orderId)), ("partner_id", "=", partner.id)], limit=1,
        )
        if not order:
            return {"success": False, "error": "order_not_found"}
        try:
            result = self.env["payment.transaction"].sudo().create_payos_checkout(
                sale_order_id=order.id,
                return_url=returnUrl or "/api/v1/payments/payos/return",
                cancel_url=cancelUrl or "/api/v1/payments/payos/cancel",
            )
            return {"success": True, "data": result}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    @api.model
    def payos_status(self, transactionId=None):
        if not transactionId:
            return {"success": False, "error": "transactionId_required"}
        partner = self._current_partner()
        partner_id = partner.id if partner and partner.exists() else None
        try:
            result = self.env["payment.transaction"].sudo().get_payos_status(
                transaction_id=int(transactionId),
                partner_id=partner_id,
            )
            return {"success": True, "data": result}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    @api.model
    def payos_cancel(self, transactionId=None):
        if not transactionId:
            return {"success": False, "error": "transactionId_required"}
        partner = self._current_partner()
        partner_id = partner.id if partner and partner.exists() else None
        try:
            result = self.env["payment.transaction"].sudo().cancel_payos_checkout(
                transaction_id=int(transactionId),
                partner_id=partner_id,
            )
            return {"success": True, "data": result}
        except Exception as exc:
            return {"success": False, "error": str(exc)}
