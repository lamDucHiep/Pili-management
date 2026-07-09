from odoo import _, api, models
from odoo.http import request


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    @api.model
    def _get_compatible_providers(
        self, *args, sale_order_id=None, report=None, **kwargs
    ):
        availability_report = report if report is not None else {}
        providers = super()._get_compatible_providers(
            *args,
            sale_order_id=sale_order_id,
            report=availability_report,
            **kwargs,
        )

        order = self.env["sale.order"].browse(sale_order_id).exists()
        if not order:
            order = self._pili_goship_current_cart()
        if not self._pili_goship_allows_cod_without_odoo_carrier(order):
            return providers

        delivery_block_reason = _(
            "cash on delivery not allowed by selected delivery method"
        )
        goship_cod_providers = self.env["payment.provider"]
        for provider, status in availability_report.get("providers", {}).items():
            reason = status.get("reason")
            if (
                provider.custom_mode == "cash_on_delivery"
                and str(reason) == str(delivery_block_reason)
            ):
                goship_cod_providers |= provider
                status["available"] = True
                status["reason"] = ""

        return providers | goship_cod_providers

    def _pili_goship_allows_cod_without_odoo_carrier(self, order):
        if not order:
            return False
        return bool(
            order.pili_goship_shipping_rate_key
            and order.order_line.filtered("is_delivery")
            and not order.carrier_id
        )

    def _pili_goship_current_cart(self):
        try:
            return request.cart
        except RuntimeError:
            return self.env["sale.order"]
