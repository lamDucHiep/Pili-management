/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { CartLine } from "@website_sale/interactions/cart_line";

function isPiliCartLine(el) {
    return Boolean(el && el.closest(".pili-cart-list"));
}

patch(CartLine.prototype, {
    async changeQuantity(ev, currentTargetEl) {
        if (isPiliCartLine(this.el)) {
            return;
        }
        return super.changeQuantity(ev, currentTargetEl);
    },

    async incOrDecQuantity(ev, currentTargetEl) {
        if (isPiliCartLine(this.el)) {
            return;
        }
        return super.incOrDecQuantity(ev, currentTargetEl);
    },

    async deleteProduct(ev) {
        if (isPiliCartLine(this.el)) {
            return;
        }
        return super.deleteProduct(ev);
    },

    async _changeQuantity(input) {
        if (!this.el?.isConnected || isPiliCartLine(this.el)) {
            return;
        }
        const cart = this.el.closest("#shop_cart");
        if (!cart) {
            return;
        }
        return super._changeQuantity(input);
    },
});