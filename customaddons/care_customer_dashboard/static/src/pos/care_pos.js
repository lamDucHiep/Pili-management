/** @odoo-module **/

import { Component } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { Order } from "@point_of_sale/app/store/models";
import { ConfirmPopup } from "@point_of_sale/app/utils/confirm_popup/confirm_popup";
import { TextInputPopup } from "@point_of_sale/app/utils/input_popups/text_input_popup";

class CareCustomerButton extends Component {
    setup() {
        this.orm = useService("orm");
        this.popup = useService("popup");
        this.notification = useService("notification");
    }

    async onClick() {
        const order = this.env.pos.get_order();
        const partner = order ? order.get_partner() : null;
        if (!partner) {
            this.notification.add("Select a customer first.", { type: "warning" });
            return;
        }

        const partnerData = await this._getPartnerData(partner.id);
        const vouchers = await this._getSuggestedVouchers(partner.id);
        const tier = partnerData.care_tier_id ? partnerData.care_tier_id[1] : "Unassigned";
        const voucherText = vouchers.length
            ? vouchers.map((voucher) => voucher.code).join(", ")
            : "No vouchers";

        const { confirmed } = await this.popup.add(ConfirmPopup, {
            title: "Customer Care",
            body: `Points: ${partnerData.care_points || 0}\nTier: ${tier}\nVouchers: ${voucherText}`,
            confirmText: "Redeem Points",
            cancelText: "Close",
        });

        if (confirmed) {
            await this._redeemPoints(order, partnerData.care_points || 0);
        }
    }

    async _redeemPoints(order, availablePoints) {
        const { confirmed, payload } = await this.popup.add(TextInputPopup, {
            title: "Redeem Points",
            startingValue: "",
            confirmText: "Apply",
            cancelText: "Cancel",
        });

        if (!confirmed) {
            return;
        }

        const points = parseInt(payload, 10) || 0;
        if (points <= 0) {
            this.notification.add("Points must be greater than zero.", { type: "warning" });
            return;
        }
        if (points > availablePoints) {
            this.notification.add("Not enough loyalty points.", { type: "danger" });
            return;
        }

        const redeemRate = await this._getRedeemRate();
        const amount = points * redeemRate;
        const product = await this._getDiscountProduct();
        if (!product) {
            this.notification.add("Discount product is not available in POS.", { type: "danger" });
            return;
        }

        order.add_product(product, {
            quantity: 1,
            price: -Math.abs(amount),
        });
        order.care_loyalty_points_redeemed = points;
        this.notification.add("Points redemption applied.", { type: "success" });
    }

    async _getPartnerData(partnerId) {
        const result = await this.orm.read("res.partner", [partnerId], [
            "care_points",
            "care_tier_id",
        ]);
        return result[0] || { care_points: 0 };
    }

    async _getSuggestedVouchers(partnerId) {
        return this.orm.searchRead(
            "voucher.code",
            [
                ["active", "=", true],
                "|",
                ["customer_id", "=", partnerId],
                ["customer_id", "=", false],
            ],
            ["code", "discount_type", "discount_value", "expiry_date"],
            { limit: 5 }
        );
    }

    async _getRedeemRate() {
        try {
            const rate = await this.orm.call("ir.config_parameter", "get_param", [
                "care_customer_dashboard.point_redeem_rate",
            ]);
            return parseFloat(rate) || 100.0;
        } catch (error) {
            return 100.0;
        }
    }

    async _getDiscountProduct() {
        const products = await this.orm.searchRead(
            "product.product",
            [["default_code", "=", "CARE_DISCOUNT"]],
            ["id", "display_name"],
            { limit: 1 }
        );
        if (!products.length) {
            return null;
        }
        const product = this.env.pos.db.get_product_by_id(products[0].id);
        return product || null;
    }
}

CareCustomerButton.template = "care_customer_dashboard.CareCustomerButton";

class CareCustomerCoinButton extends Component {
    setup() {
        this.orm = useService("orm");
        this.popup = useService("popup");
        this.notification = useService("notification");
    }

    async onClick() {
        const order = this.env.pos.get_order();
        const partner = order ? order.get_partner() : null;
        if (!partner) {
            this.notification.add("Select a customer first.", { type: "warning" });
            return;
        }

        const partnerData = await this._getPartnerData(partner.id);
        await this._redeemCoins(order, partnerData.care_coin_balance || 0);
    }

    async _redeemCoins(order, availableCoins) {
        const { confirmed, payload } = await this.popup.add(TextInputPopup, {
            title: "Use Coins",
            startingValue: "",
            confirmText: "Apply",
            cancelText: "Cancel",
        });

        if (!confirmed) {
            return;
        }

        const coins = parseInt(payload, 10) || 0;
        if (coins <= 0) {
            this.notification.add("Coins must be greater than zero.", { type: "warning" });
            return;
        }
        if (coins > availableCoins) {
            this.notification.add("Not enough coin balance.", { type: "danger" });
            return;
        }

        const redeemRate = await this._getCoinRedeemRate();
        const maxPercent = await this._getCoinMaxPercent();
        const amount = coins * redeemRate;
        const baseAmount = order.get_total_with_tax();
        const maxAmount = baseAmount * (maxPercent / 100.0);
        if (maxAmount > 0 && amount > maxAmount) {
            const maxCoins = Math.floor(maxAmount / redeemRate);
            this.notification.add(
                `Coin discount exceeds ${maxPercent}%. Max coins: ${maxCoins}.`,
                { type: "warning" }
            );
            return;
        }

        const product = await this._getDiscountProduct();
        if (!product) {
            this.notification.add("Discount product is not available in POS.", { type: "danger" });
            return;
        }

        order.add_product(product, {
            quantity: 1,
            price: -Math.abs(amount),
        });
        order.care_coin_redeemed = coins;
        this.notification.add("Coin redemption applied.", { type: "success" });
    }

    async _getPartnerData(partnerId) {
        const result = await this.orm.read("res.partner", [partnerId], [
            "care_coin_balance",
        ]);
        return result[0] || { care_coin_balance: 0 };
    }

    async _getCoinRedeemRate() {
        try {
            const rate = await this.orm.call("ir.config_parameter", "get_param", [
                "care_customer_dashboard.coin_redeem_rate",
            ]);
            return parseFloat(rate) || 100.0;
        } catch (error) {
            return 100.0;
        }
    }

    async _getCoinMaxPercent() {
        try {
            const rate = await this.orm.call("ir.config_parameter", "get_param", [
                "care_customer_dashboard.coin_max_percent",
            ]);
            return parseFloat(rate) || 10.0;
        } catch (error) {
            return 10.0;
        }
    }

    async _getDiscountProduct() {
        const products = await this.orm.searchRead(
            "product.product",
            [["default_code", "=", "CARE_DISCOUNT"]],
            ["id", "display_name"],
            { limit: 1 }
        );
        if (!products.length) {
            return null;
        }
        const product = this.env.pos.db.get_product_by_id(products[0].id);
        return product || null;
    }
}

CareCustomerCoinButton.template = "care_customer_dashboard.CareCustomerCoinButton";

ProductScreen.addControlButton({
    component: CareCustomerButton,
    condition: () => true,
});

ProductScreen.addControlButton({
    component: CareCustomerCoinButton,
    condition: () => true,
});

patch(Order.prototype, {
    setup() {
        super.setup();
        this.care_loyalty_points_redeemed = this.care_loyalty_points_redeemed || 0;
        this.care_coin_redeemed = this.care_coin_redeemed || 0;
        this.care_voucher_id = this.care_voucher_id || false;
        this.care_promotion_ids = this.care_promotion_ids || [];
    },

    export_as_JSON() {
        const json = super.export_as_JSON();
        json.care_loyalty_points_redeemed = this.care_loyalty_points_redeemed || 0;
        json.care_coin_redeemed = this.care_coin_redeemed || 0;
        json.care_voucher_id = this.care_voucher_id || false;
        json.care_promotion_ids = this.care_promotion_ids || [];
        return json;
    },

    init_from_JSON(json) {
        super.init_from_JSON(json);
        this.care_loyalty_points_redeemed = json.care_loyalty_points_redeemed || 0;
        this.care_coin_redeemed = json.care_coin_redeemed || 0;
        this.care_voucher_id = json.care_voucher_id || false;
        this.care_promotion_ids = json.care_promotion_ids || [];
    },
});
