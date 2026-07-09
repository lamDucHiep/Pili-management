// @odoo-module ignore

/**
 * PILI Cart — select-all, per-line checkboxes, summary recalc, card dimming.
 * Document-level delegation survives Odoo cart line DOM replacement.
 */
(function () {
    "use strict";

    var STORAGE_PREFIX = "pili_cart_unchecked_";
    var bound = false;
    window.piliCartSelectionAssetLoaded = true;

    function getCartRoot() {
        return document.querySelector("#shop_cart");
    }

    function getCartProducts(cart) {
        return cart ? cart.querySelector("#cart_products") : null;
    }

    function getStorageKey(cartProducts) {
        var orderId = (cartProducts && cartProducts.dataset.orderId) || "default";
        return STORAGE_PREFIX + orderId;
    }

    function getLines(cart) {
        if (!cart) {
            return [];
        }
        return Array.prototype.slice.call(
            cart.querySelectorAll(".o_cart_product[data-line-id]")
        );
    }

    function formatAmount(amount, cartProducts) {
        var symbol = (cartProducts && cartProducts.dataset.currencySymbol) || "₫";
        var position = (cartProducts && cartProducts.dataset.currencyPosition) || "after";
        var formatted = Math.round(amount).toLocaleString("vi-VN");
        if (position === "before") {
            return symbol + " " + formatted;
        }
        return formatted + " " + symbol;
    }

    function restoreSelection(cart) {
        var cartProducts = getCartProducts(cart);
        var unchecked = new Set();
        var stored = sessionStorage.getItem(getStorageKey(cartProducts));
        if (stored) {
            try {
                unchecked = new Set(JSON.parse(stored));
            } catch (e) {
                unchecked = new Set();
            }
        }
        getLines(cart).forEach(function (article) {
            var checkbox = article.querySelector(".pili-cart-line__input");
            if (checkbox) {
                checkbox.checked = !unchecked.has(article.dataset.lineId);
            }
        });
    }

    function saveSelection(cart) {
        var cartProducts = getCartProducts(cart);
        var unchecked = getLines(cart)
            .filter(function (article) {
                var checkbox = article.querySelector(".pili-cart-line__input");
                return checkbox && !checkbox.checked;
            })
            .map(function (article) {
                return article.dataset.lineId;
            });
        sessionStorage.setItem(getStorageKey(cartProducts), JSON.stringify(unchecked));
    }

    function updateSummary(cart, selectedLines) {
        var cartProducts = getCartProducts(cart);
        var untaxed = 0;
        var tax = 0;
        var total = 0;

        selectedLines.forEach(function (article) {
            untaxed += parseFloat(article.dataset.priceSubtotal || 0);
            tax += parseFloat(article.dataset.priceTax || 0);
            total += parseFloat(article.dataset.priceTotal || 0);
        });

        var untaxedEl = document.querySelector(
            '#order_total_untaxed .monetary_field, tr[name="o_order_total_untaxed"] .monetary_field'
        );
        var taxRow = document.querySelector(
            '#order_total_taxes, tr[name="o_order_total_taxes"]'
        );
        var taxEl = taxRow ? taxRow.querySelector(".monetary_field") : null;
        var totalEl = document.querySelector(
            '.pili-flow-summary__total-value.monetary_field, tr[name="o_order_total"] .monetary_field, #amount_total_summary.monetary_field'
        );

        if (untaxedEl) {
            untaxedEl.textContent = formatAmount(untaxed, cartProducts);
        }
        if (taxEl) {
            taxEl.textContent = formatAmount(tax, cartProducts);
            if (taxRow) {
                taxRow.classList.toggle("d-none", tax <= 0);
            }
        }
        if (totalEl) {
            totalEl.textContent = formatAmount(total, cartProducts);
        }
    }

    function htmlToFragment(html) {
        var template = document.createElement("template");
        template.innerHTML = String(html || "").trim();
        return template.content;
    }

    function replaceCartLines(html) {
        if (!html) {
            return;
        }
        var cartLines = Array.prototype.slice.call(
            document.querySelectorAll(".js_cart_lines")
        );
        if (!cartLines.length) {
            return;
        }
        var fragment = htmlToFragment(html);
        cartLines[0].parentNode.insertBefore(fragment, cartLines[0]);
        cartLines.forEach(function (node) {
            node.remove();
        });
    }

    function replaceCartSummary(html) {
        if (!html) {
            return;
        }
        var summaries = Array.prototype.slice.call(
            document.querySelectorAll("div.o_cart_total")
        );
        summaries.forEach(function (summary) {
            var fragment = htmlToFragment(html);
            var replacement = fragment.firstElementChild;
            if (replacement) {
                summary.replaceWith(replacement);
            }
        });
    }

    function updateCartIcon(cartQuantity) {
        sessionStorage.setItem("website_sale_cart_quantity", cartQuantity || 0);
        document.querySelectorAll(".my_cart_quantity").forEach(function (element) {
            if (!cartQuantity) {
                element.classList.add("d-none");
                return;
            }
            element.textContent = cartQuantity;
            element.classList.remove("d-none");
            var cartItem = document.querySelector("li.o_wsale_my_cart");
            if (cartItem) {
                cartItem.classList.remove("d-none");
            }
        });
    }

    function applyCartUpdate(data) {
        if (!data) {
            return;
        }
        if (!data.cart_quantity) {
            sessionStorage.setItem("website_sale_cart_quantity", 0);
            window.location.href = "/shop/cart";
            return;
        }

        replaceCartLines(data["website_sale.cart_lines"]);
        replaceCartSummary(data["website_sale.total"]);
        updateCartIcon(data.cart_quantity);

        var cart = getCartRoot();
        if (cart) {
            restoreSelection(cart);
            syncUI(cart);
        }

        var leftColumn = document.querySelector(".oe_cart");
        if (leftColumn) {
            leftColumn.classList.toggle("col-lg-7", Boolean(data.cart_quantity));
        }
    }

    function updateCartLineQuantity(lineId, productId, quantity) {
        if (!lineId || !productId) {
            return Promise.resolve(null);
        }

        return fetch("/shop/cart/update", {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                id: Date.now(),
                jsonrpc: "2.0",
                method: "call",
                params: {
                    line_id: lineId,
                    product_id: productId,
                    quantity: quantity,
                },
            }),
        })
            .then(function (response) {
                if (!response.ok) {
                    throw new Error("Cart update failed: " + response.status);
                }
                return response.json();
            })
            .then(function (payload) {
                if (payload.error) {
                    throw new Error(payload.error.message || "Cart update failed");
                }
                applyCartUpdate(payload.result);
                return payload.result;
            });
    }

    function callCartUpdate(input, quantity) {
        var lineId = parseInt(input.dataset.lineId || "0", 10);
        var productId = parseInt(input.dataset.productId || "0", 10);
        if (!lineId || !productId || input.dataset.piliUpdating === "1") {
            return Promise.resolve();
        }

        input.dataset.piliUpdating = "1";
        return updateCartLineQuantity(lineId, productId, quantity)
            .catch(function (error) {
                console.error("Unable to update cart quantity", error);
            })
            .finally(function () {
                delete input.dataset.piliUpdating;
            });
    }

    function isCartCheckoutPage() {
        return (
            window.location.pathname === "/shop/cart" ||
            document.body.classList.contains("pili-checkout-cart-page")
        );
    }

    function onCheckoutClick(ev) {
        var button = ev.target.closest('a[name="website_sale_main_button"]');
        if (!button || button.classList.contains("disabled") || !isCartCheckoutPage()) {
            return;
        }

        var cart = getCartRoot();
        if (!cart || !getCartProducts(cart)) {
            return;
        }

        var uncheckedLines = getLines(cart).filter(function (article) {
            var checkbox = article.querySelector(".pili-cart-line__input");
            return checkbox && !checkbox.checked;
        });
        if (!uncheckedLines.length) {
            return;
        }

        var targetHref = button.getAttribute("href");
        if (!targetHref) {
            return;
        }

        ev.preventDefault();
        ev.stopPropagation();
        if (ev.stopImmediatePropagation) {
            ev.stopImmediatePropagation();
        }

        var removals = uncheckedLines.map(function (article) {
            var input = article.querySelector("input.js_quantity");
            return {
                lineId: parseInt(
                    article.dataset.lineId || (input && input.dataset.lineId) || "0",
                    10
                ),
                productId: parseInt(
                    article.dataset.productId || (input && input.dataset.productId) || "0",
                    10
                ),
            };
        }).filter(function (item) {
            return item.lineId && item.productId;
        });

        var originalHtml = button.innerHTML;
        button.classList.add("disabled");
        button.innerHTML = "ĐANG XỬ LÝ...";

        removals
            .reduce(function (promise, item) {
                return promise.then(function () {
                    return updateCartLineQuantity(item.lineId, item.productId, 0);
                });
            }, Promise.resolve())
            .then(function () {
                var cartProducts = getCartProducts(getCartRoot());
                if (cartProducts) {
                    sessionStorage.removeItem(getStorageKey(cartProducts));
                }
                window.location.href = targetHref;
            })
            .catch(function (error) {
                console.error("Unable to sync cart selection before checkout", error);
                button.classList.remove("disabled");
                button.innerHTML = originalHtml;
            });
    }

    function syncUI(cart) {
        if (!cart) {
            return;
        }
        var lines = getLines(cart);
        var selectedLines = lines.filter(function (article) {
            var checkbox = article.querySelector(".pili-cart-line__input");
            return checkbox && checkbox.checked;
        });

        lines.forEach(function (article) {
            var checkbox = article.querySelector(".pili-cart-line__input");
            var checked = checkbox && checkbox.checked;
            article.classList.toggle("pili-cart-line--off", !checked);
        });

        var selectAll = cart.querySelector(".pili-cart-select-all__input");
        if (selectAll) {
            selectAll.checked = lines.length > 0 && selectedLines.length === lines.length;
            selectAll.indeterminate =
                selectedLines.length > 0 && selectedLines.length < lines.length;
        }

        var subtitle = document.querySelector(".pili-cart-count");
        if (subtitle) {
            var subtitleText = selectedLines.length + "/" + lines.length + " sản phẩm được chọn";
            if (subtitle.textContent.trim() !== subtitleText) {
                subtitle.textContent = subtitleText;
            }
        }

        updateSummary(cart, selectedLines);

        var cta = document.querySelector("a[name='website_sale_main_button']");
        if (cta && lines.length) {
            cta.classList.toggle("disabled", selectedLines.length === 0);
        }

        saveSelection(cart);
    }

    function getQuantityInput(target) {
        var quantity = target.closest(".css_quantity");
        return quantity ? quantity.querySelector("input.js_quantity") : null;
    }

    function selectAll(input) {
        var cart = getCartRoot();
        if (!cart || !input) {
            return;
        }
        var checked = input.checked;
        cart.querySelectorAll(".pili-cart-line__input").forEach(function (lineInput) {
            lineInput.checked = checked;
        });
        syncUI(cart);
    }

    function lineSelect() {
        var cart = getCartRoot();
        if (cart) {
            syncUI(cart);
        }
    }

    function quantityClick(button, ev) {
        var input = getQuantityInput(button);
        if (!input || input.dataset.piliUpdating === "1") {
            return;
        }

        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
            if (ev.stopImmediatePropagation) {
                ev.stopImmediatePropagation();
            }
        }

        var oldQuantity = parseInt(input.value || "0", 10);
        if (isNaN(oldQuantity)) {
            oldQuantity = 1;
        }

        var isMinus = Boolean(
            button.classList.contains("pili-qty__btn--minus") ||
                button.querySelector(".oi-minus")
        );
        var maxQuantity = parseFloat(input.dataset.max || "Infinity");
        var newQuantity = isMinus
            ? Math.max(oldQuantity - 1, 0)
            : Math.min(oldQuantity + 1, maxQuantity);

        if (newQuantity !== oldQuantity) {
            input.value = newQuantity;
            callCartUpdate(input, newQuantity);
        }
    }

    function quantityChange(input, ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
            if (ev.stopImmediatePropagation) {
                ev.stopImmediatePropagation();
            }
        }

        var quantity = parseInt(input.value || "0", 10);
        if (isNaN(quantity)) {
            quantity = 1;
            input.value = quantity;
        }
        callCartUpdate(input, quantity);
    }

    function deleteLine(link, ev) {
        if (ev) {
            ev.preventDefault();
            ev.stopPropagation();
            if (ev.stopImmediatePropagation) {
                ev.stopImmediatePropagation();
            }
        }

        var article = link.closest(".o_cart_product");
        var input = article ? article.querySelector("input.js_quantity") : null;
        if (input) {
            input.value = 0;
            callCartUpdate(input, 0);
        }
    }

    function onCartClick(ev) {
        var cart = getCartRoot();
        if (!cart || !cart.contains(ev.target)) {
            return;
        }

        var deleteButton = ev.target.closest(".js_delete_product");
        if (deleteButton && cart.contains(deleteButton)) {
            deleteLine(deleteButton, ev);
            return;
        }

        var quantityButton = ev.target.closest(".css_quantity > a");
        if (!quantityButton || !cart.contains(quantityButton)) {
            return;
        }

        quantityClick(quantityButton, ev);
    }

    function onCartChange(ev) {
        var cart = getCartRoot();
        if (!cart || !cart.contains(ev.target)) {
            return;
        }

        if (ev.target.matches(".css_quantity > input.js_quantity")) {
            quantityChange(ev.target, ev);
            return;
        }

        if (ev.target.matches(".pili-cart-select-all__input")) {
            selectAll(ev.target);
            return;
        }

        if (ev.target.matches(".pili-cart-line__input")) {
            lineSelect();
        }
    }

    function bindCartSelection() {
        var cart = getCartRoot();
        if (!cart || !getCartProducts(cart)) {
            return;
        }

        if (!bound) {
            document.addEventListener("click", onCheckoutClick, true);
            document.addEventListener("click", onCartClick, true);
            document.addEventListener("change", onCartChange, true);
            bound = true;
        }

        restoreSelection(cart);
        syncUI(cart);
    }

    function init() {
        bindCartSelection();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }

    window.addEventListener("load", function () {
        setTimeout(init, 100);
    });
    window.addEventListener("pageshow", function () {
        setTimeout(init, 100);
    });

    window.piliCartSelectAll = function (event, input) {
        if (event) {
            event.stopPropagation();
        }
        selectAll(input);
    };
    window.piliCartLineSelect = function (event) {
        if (event) {
            event.stopPropagation();
        }
        lineSelect();
    };
    window.piliCartQuantityClick = function (event, button) {
        quantityClick(button, event);
    };
    window.piliCartQuantityChange = function (event, input) {
        quantityChange(input, event);
    };
    window.piliCartDeleteLine = function (event, link) {
        deleteLine(link, event);
    };
})();
