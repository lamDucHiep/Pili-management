/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { Checkout } from "@website_sale/interactions/checkout";

patch(Checkout.prototype, {
    _updateCartSummary(result, targetEl) {
        const amountDelivery = targetEl.querySelector(
            "tr[name='o_order_delivery'] .monetary_field"
        );
        const amountUntaxed = targetEl.querySelector(
            "tr[name='o_order_total_untaxed'] .monetary_field"
        );
        const amountTax = targetEl.querySelector(
            "tr[name='o_order_total_taxes'] .monetary_field"
        );
        const amountTotal = targetEl.parentElement
            ? targetEl.parentElement.querySelectorAll(
                  "tr[name='o_order_total'] .monetary_field, #amount_total_summary.monetary_field"
              )
            : [];

        if (amountDelivery) {
            if (amountDelivery.classList.contains("d-none")) {
                const valueCell = amountDelivery.closest("td") || amountDelivery.parentElement;
                valueCell
                    ?.querySelector('span[name="o_message_no_dm_set"]')
                    ?.classList.add("d-none");
                amountDelivery.classList.remove("d-none");
            }
            amountDelivery.innerHTML = result.amount_delivery;
        }

        if (amountUntaxed) {
            amountUntaxed.innerHTML = result.amount_untaxed;
        }

        if (amountTax) {
            amountTax.innerHTML = result.amount_tax;
            const taxRow = amountTax.closest("tr[name='o_order_total_taxes']");
            if (taxRow) {
                taxRow.classList.toggle("d-none", !parseFloat(result.amount_tax || 0));
            }
        }

        amountTotal.forEach((total) => {
            total.innerHTML = result.amount_total;
        });
    },
});