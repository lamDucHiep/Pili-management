from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    pili_payment_method = fields.Char(
        compute="_compute_pili_payment_state", compute_sudo=True, store=True
    )
    # Canonical method for the mobile detail screen. ``cod`` is the default so
    # orders that never go through PayOS (the common COD path) still surface
    # a real label instead of ``False``.
    pili_payment_method_cod = fields.Selection(
        selection=[("cod", "Cash on Delivery"), ("payos", "PayOS")],
        compute="_compute_pili_payment_state",
        compute_sudo=True,
        store=True,
    )
    pili_payment_state = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("paid", "Paid"),
            ("cancelled", "Cancelled"),
            ("expired", "Expired"),
            ("error", "Error"),
        ],
        compute="_compute_pili_payment_state",
        compute_sudo=True,
        store=True,
    )
    pili_payment_transaction_id = fields.Many2one(
        "payment.transaction",
        compute="_compute_pili_payment_state",
        compute_sudo=True,
        store=True,
    )

    @api.depends("transaction_ids.state", "transaction_ids.provider_code", "transaction_ids.payos_status")
    def _compute_pili_payment_state(self):
        for order in self:
            tx = order.transaction_ids.filtered(lambda item: item.provider_code == "payos").sorted(
                key=lambda item: item.id, reverse=True
            )[:1]
            order.pili_payment_method = "payos" if tx else False
            order.pili_payment_method_cod = "payos" if tx else "cod"
            order.pili_payment_transaction_id = tx.id if tx else False
            order.pili_payment_state = tx.payos_status if tx else False

    def get_portal_last_transaction(self):
        """Override: exclude PayOS pending transactions so the cart is not cleared.

        Core ``_get_and_cache_current_cart`` calls ``sale_reset()`` when the
        last transaction state is ``pending``. For PayOS this is wrong — the
        customer is still in the checkout flow. By hiding the pending PayOS
        transaction from this method, the cart stays visible.
        """
        tx = super().get_portal_last_transaction()
        if tx and tx.provider_code == 'payos' and tx.state == 'pending' and tx.payos_expires_at:
            return self.env['payment.transaction']
        return tx
