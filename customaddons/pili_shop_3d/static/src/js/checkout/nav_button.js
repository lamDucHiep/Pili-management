/**
 * PILI Checkout — route classes & back-link handling
 * Markup: views/checkout/shared.xml (.pili-back-to-shop)
 * No DOM injection — only body classes and click stopPropagation.
 */
(function () {
    "use strict";

    var CHECKOUT_PATHS = [
        "/shop/cart",
        "/shop/checkout",
        "/shop/address",
        "/shop/extra_info",
        "/shop/payment",
    ];

    function isCheckoutPath(pathname) {
        return CHECKOUT_PATHS.some(function (p) {
            return pathname === p
                || pathname.indexOf(p + "/") === 0
                || pathname.indexOf(p + "?") === 0;
        });
    }

    function markCheckoutRoute() {
        var pathname = window.location.pathname;
        document.body.classList.toggle("pili-checkout-flow-page", isCheckoutPath(pathname));
        document.body.classList.toggle("pili-checkout-cart-page", pathname === "/shop/cart");
    }

    function bindBackLinks() {
        document.querySelectorAll(".pili-back-to-shop").forEach(function (link) {
            if (link.dataset.piliBackBound === "1") {
                return;
            }
            link.dataset.piliBackBound = "1";
            link.addEventListener("click", function (ev) {
                ev.stopPropagation();
            });
        });
    }

    function initCheckoutFlow() {
        markCheckoutRoute();
        bindBackLinks();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initCheckoutFlow);
    } else {
        initCheckoutFlow();
    }

    window.addEventListener("load", function () {
        setTimeout(initCheckoutFlow, 50);
    });
})();