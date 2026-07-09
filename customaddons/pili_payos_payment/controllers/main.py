import logging
from odoo import http
from odoo.addons.payment.controllers.post_processing import PaymentPostProcessing
from odoo.http import request

_logger = logging.getLogger(__name__)


class PayosController(http.Controller):
    _return_url = '/payment/payos/return'
    _cancel_url = '/payment/payos/cancel'
    _webhook_url = '/payment/payos/webhook'

    @http.route('/payment/payos/return', type='http', auth='public', website=True, csrf=False)
    def payos_return(self, reference=None, access_token=None, **kwargs):
        """Callback khi user quay lại từ PayOS sau khi thanh toán.

        Thay vì chỉ _set_pending (state thường đã là pending rồi),
        gọi _payos_reconcile_status để đồng bộ trạng thái thực từ PayOS API.
        """
        if reference:
            tx_sudo = request.env['payment.transaction'].sudo().search(
                [('reference', '=', reference)], limit=1
            )
            if tx_sudo:
                try:
                    if tx_sudo.state in ('draft', 'pending'):
                        tx_sudo._payos_reconcile_status()
                except Exception:
                    _logger.exception("Failed to reconcile PayOS status for %s", reference)

                order_sudo = tx_sudo.sale_order_ids[:1]
                current_order = request.cart
                if access_token:
                    token_matches = bool(
                        order_sudo
                        and order_sudo.access_token
                        and access_token == order_sudo.access_token
                    )
                else:
                    # reference-only (we intentionally omit access_token from returnUrl to keep signature data clean)
                    token_matches = True
                session_matches = bool(
                    current_order
                    and order_sudo
                    and current_order.sudo().id == order_sudo.id
                )
                if order_sudo and (token_matches or session_matches):
                    request.session['sale_order_id'] = order_sudo.id
                    request.session['sale_last_order_id'] = order_sudo.id
                    request.session['website_sale_cart_quantity'] = order_sudo.cart_quantity
                    request.cart = order_sudo
                    PaymentPostProcessing.monitor_transaction(tx_sudo)

        # On success, redirect to PILI styled confirmation page
        if tx_sudo and tx_sudo.state == 'done':
            order_sudo = tx_sudo.sale_order_ids[:1]
            if order_sudo:
                request.session['sale_last_order_id'] = order_sudo.id
                return request.redirect('/shop/confirmation?order_id=%s' % order_sudo.id)
        return request.redirect('/payment/status')

    @http.route('/payment/payos/cancel', type='http', auth='public', website=True, csrf=False)
    def payos_cancel(self, reference=None, access_token=None, **kwargs):
        """Callback khi user huỷ thanh toán trên PayOS.

        Khôi phục lại cart của sale order vừa được gửi sang PayOS để khách
        quay về đúng bước thanh toán với các dòng hàng ban đầu.
        """
        if reference:
            tx_sudo = request.env['payment.transaction'].sudo().search(
                [('reference', '=', reference)], limit=1
            )
            if tx_sudo and tx_sudo.state in ('draft', 'pending'):
                order_sudo = tx_sudo.sale_order_ids[:1]
                current_order = request.cart
                if access_token:
                    token_matches = bool(
                        order_sudo
                        and order_sudo.access_token
                        and access_token == order_sudo.access_token
                    )
                else:
                    token_matches = True
                session_matches = bool(
                    current_order
                    and order_sudo
                    and current_order.sudo().id == order_sudo.id
                )
                if order_sudo and order_sudo.state in ('draft', 'sent') and (token_matches or session_matches):
                    tx_sudo._set_canceled()
                    tx_sudo.write({"payos_status": "cancelled"})
                    request.session['sale_order_id'] = order_sudo.id
                    request.session['website_sale_cart_quantity'] = order_sudo.cart_quantity
                    request.cart = order_sudo
        return request.redirect('/shop/payment')

    @http.route('/payment/payos/cancel_cart', type='jsonrpc', auth='public', csrf=False)
    def payos_cancel_cart(self, transaction_id=None):
        """Huỷ PayOS pending transaction và revert cart về trạng thái bình thường."""
        if not transaction_id:
            return {'success': False, 'error': 'Thiếu transaction_id'}
        tx_sudo = request.env['payment.transaction'].sudo().browse(int(transaction_id)).exists()
        if not tx_sudo or tx_sudo.provider_code != 'payos':
            return {'success': False, 'error': 'Giao dịch không tồn tại'}
        if tx_sudo.state == 'done':
            return {'success': False, 'error': 'Giao dịch đã thanh toán, không thể huỷ'}
        # Verify the current user owns this transaction's order
        order = tx_sudo.sale_order_ids[:1]
        if order and not request.env.user._is_public():
            if request.env.user.partner_id.id != order.partner_id.id:
                return {'success': False, 'error': 'Bạn không có quyền huỷ giao dịch này'}
        try:
            tx_sudo._payos_cancel('cancelled')
            return {'success': True}
        except Exception as e:
            _logger.exception("Failed to cancel PayOS cart transaction %s", transaction_id)
            return {'success': False, 'error': str(e)}

    @http.route('/payment/payos/webhook', type='jsonrpc', auth='public', csrf=False)
    def payos_webhook(self, **post):
        """Webhook từ PayOS xác nhận trạng thái thanh toán.

        Gọi _process_payos_webhook_internal (không yêu cầu group_system)
        vì auth ở đây dựa trên PayOS signature, không phải Odoo user session.
        """
        payload = request.jsonrequest
        try:
            request.env['payment.transaction'].sudo()._process_payos_webhook_internal(payload)
        except Exception as e:
            _logger.exception("Failed to process PayOS webhook: %s", e)
            return {"success": False, "error": str(e)}
        return {"success": True}
