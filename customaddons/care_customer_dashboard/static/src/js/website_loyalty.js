/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";

/**
 * Care Loyalty — points & coins redemption widget on the cart page.
 *
 * Improvements over the original implementation:
 *   1. Surgical DOM update on success instead of window.location.reload(),
 *      so the GoShip rate selection, address form state, and scroll
 *      position are preserved.
 *   2. Buttons are disabled while a request is in flight to prevent
 *      double-clicks racing two RPCs.
 *   3. Stale-request guard: a request-id counter ensures only the
 *      most-recent response is applied to the DOM.
 *   4. parseInt(x, 10) instead of parseInt(x) — explicit radix.
 *   5. Error status uses .is-error class so it styles consistently
 *      with the .care-loyalty-status rules in website_loyalty.css.
 */
publicWidget.registry.CareLoyalty = publicWidget.Widget.extend({
    selector: '.care-loyalty-card',
    events: {
        'click .care-redeem-points-btn': '_onRedeemPoints',
        'click .care-redeem-coins-btn': '_onRedeemCoins',
    },

    init(parent, params) {
        this._super(parent, params);
        this._requestSeq = 0;
    },

    /**
     * @param {string} endpoint - '/shop/care/redeem_points' or '.../redeem_coins'
     * @param {object} payload - rpc params
     * @param {jQuery} $btn - button to disable
     * @param {jQuery} $status - status element
     * @param {jQuery} $input - source input
     * @param {string} kind - 'points' | 'coins' (for error messages)
     */
    async _doRedeem(endpoint, payload, $btn, $status, $input, kind) {
        const mySeq = ++this._requestSeq;
        const originalLabel = $btn.text();
        $btn.prop('disabled', true).text('Đang áp dụng…');
        $status.removeClass('is-error is-success d-none').text('');

        try {
            const data = await rpc(endpoint, payload, { silent: true });
            // Drop response if a newer request has fired meanwhile.
            if (mySeq !== this._requestSeq) {
                return;
            }
            if (data && data.error) {
                $status.addClass('is-error').text(data.error).removeClass('d-none');
            } else if (data && data.success) {
                $status.addClass('is-success').text(data.message || 'Áp dụng thành công.').removeClass('d-none');
                // Surgical update: refresh totals + loyalty balance without
                // nuking the page (preserves GoShip rate selection state).
                await this._refreshCartSummary(data);
                $input.val('');
            } else {
                // Fallback for backward compatibility with old endpoints
                // that returned a plain object — reload the page.
                window.location.reload();
            }
        } catch (error) {
            if (mySeq !== this._requestSeq) {
                return;
            }
            console.error(`Error redeeming ${kind}:`, error);
            const label = kind === 'points' ? 'điểm' : 'xu';
            $status.addClass('is-error').text(`Lỗi hệ thống khi đổi ${label}.`).removeClass('d-none');
        } finally {
            if (mySeq === this._requestSeq) {
                $btn.prop('disabled', false).text(originalLabel);
            }
        }
    },

    /**
     * Refresh only the cart summary card (totals) and loyalty balance
     * displays. Avoids window.location.reload() so user state survives.
     */
    async _refreshCartSummary(data) {
        try {
            // Ask the server for the updated cart summary fragment.
            const html = await rpc('/shop/care/cart_summary_fragment', {}, { silent: true });
            if (html) {
                const $summary = this.$('#o_cart_summary, .o_total_card').first();
                if ($summary.length) {
                    $summary[0].outerHTML = html;
                }
            }
        } catch (e) {
            // If the fragment endpoint is missing, fall back gracefully.
            console.warn('cart_summary_fragment unavailable, falling back to reload', e);
            window.location.reload();
        }
    },

    _onRedeemPoints(ev) {
        const points = parseInt(this.$('.care-redeem-points-input').val() || 0, 10);
        if (points <= 0) {
            this.$('.care-loyalty-status')
                .addClass('is-error')
                .text('Vui lòng nhập số điểm hợp lệ.')
                .removeClass('d-none');
            return;
        }
        this._doRedeem(
            '/shop/care/redeem_points',
            { points },
            this.$('.care-redeem-points-btn'),
            this.$('.care-loyalty-status'),
            this.$('.care-redeem-points-input'),
            'points'
        );
    },

    _onRedeemCoins(ev) {
        const coins = parseInt(this.$('.care-redeem-coins-input').val() || 0, 10);
        if (coins <= 0) {
            this.$('.care-loyalty-status')
                .addClass('is-error')
                .text('Vui lòng nhập số xu hợp lệ.')
                .removeClass('d-none');
            return;
        }
        this._doRedeem(
            '/shop/care/redeem_coins',
            { coins },
            this.$('.care-redeem-coins-btn'),
            this.$('.care-loyalty-status'),
            this.$('.care-redeem-coins-input'),
            'coins'
        );
    },
});
