(function () {
    "use strict";

    function isPaymentPage() {
        return Boolean(document.querySelector(".pili-payment-flow__title"));
    }

    function syncPaymentCards(root) {
        (root || document).querySelectorAll(".pili-payment-option__wrap").forEach(function (wrap) {
            var radio = wrap.querySelector('input[name="o_payment_radio"]');
            var card = wrap.querySelector(".pili-payment-option__card");
            if (!radio || !card) {
                return;
            }
            card.classList.toggle("is-selected", radio.checked);
        });
    }

    function preselectCashOnDelivery(form) {
        if (!form || form.querySelector('input[name="o_payment_radio"]:checked')) {
            return;
        }
        var cod = form.querySelector('input[name="o_payment_radio"][data-payment-method-code="cash_on_delivery"]');
        if (cod) {
            cod.checked = true;
            cod.dispatchEvent(new Event("change", { bubbles: true }));
        }
    }

    function bindPaymentCards(form) {
        if (!form || form.dataset.piliPaymentCardsReady) {
            return;
        }
        form.dataset.piliPaymentCardsReady = "1";
        form.querySelectorAll('input[name="o_payment_radio"]').forEach(function (radio) {
            radio.addEventListener("change", function () {
                syncPaymentCards(form);
            });
        });
        preselectCashOnDelivery(form);
        syncPaymentCards(form);
    }

    function enhancePaymentPage() {
        if (!isPaymentPage()) {
            return;
        }
        document.body.classList.add("pili-checkout-payment-page");

        var form = document.querySelector("#o_payment_form");
        if (form) {
            bindPaymentCards(form);
        }

        document.querySelectorAll('form[name="o_wsale_confirm_order"] .btn-primary').forEach(function (btn) {
            btn.classList.add("pili-payment-flow__place-order");
            btn.textContent = "Đặt hàng";
        });
    }

    function watchPaymentForm() {
        if (!isPaymentPage()) {
            return;
        }
        var observer = new MutationObserver(function () {
            enhancePaymentPage();
        });
        var target = document.querySelector("#payment_method") || document.body;
        observer.observe(target, { childList: true, subtree: true });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", function () {
            enhancePaymentPage();
            watchPaymentForm();
        });
    } else {
        enhancePaymentPage();
        watchPaymentForm();
    }
})();