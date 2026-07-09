(function () {
    "use strict";

    function setupGoshipCheckout() {
        var shopCheckout = document.getElementById("shop_checkout");
        var ratesContainer = document.getElementById("goship_rates_container");
        if (!shopCheckout || !ratesContainer) {
            return;
        }

        var selectedRateKey = null;
        var fetchRequestId = 0;

        function getMainButton() {
            return Array.from(document.getElementsByName("website_sale_main_button")).find(
                function (button) {
                    return button.offsetParent !== null;
                }
            );
        }

        function getSelectedDeliveryCard() {
            return shopCheckout.querySelector(
                '.card.bg-400[data-address-type="delivery"]'
            );
        }

        function getDeliveryEditUrl(partnerId) {
            return (
                "/shop/address?partner_id=" +
                partnerId +
                "&address_type=delivery"
            );
        }

        function getMainButtonLabel() {
            var button = getMainButton();
            return button ? button.querySelector("span") : null;
        }

        function updateMainButtonForSelectedAddress() {
            var button = getMainButton();
            var card = getSelectedDeliveryCard();
            if (!button || !card) {
                return;
            }

            var label = getMainButtonLabel();
            var paymentHref = button.dataset.paymentHref || "/shop/payment";
            var isComplete = card.dataset.addressComplete === "true";

            if (!isComplete) {
                button.href = getDeliveryEditUrl(card.dataset.partnerId);
                if (label) {
                    label.textContent = "HOÀN THIỆN ĐỊA CHỈ";
                }
                selectedRateKey = null;
                disableMainButton();
                showError(
                    "Địa chỉ giao hàng chưa đầy đủ. " +
                    "Vui lòng bổ sung Tỉnh/TP, Quận/Huyện và Phường/Xã."
                );
                return;
            }

            button.href = paymentHref;
            if (label && button.dataset.labelPayment) {
                label.textContent = button.dataset.labelPayment;
            } else if (label) {
                label.textContent = "TIẾP TỤC ĐẾN THANH TOÁN";
            }
        }

        function disableMainButton() {
            var button = getMainButton();
            if (button) {
                button.classList.add("disabled");
            }
        }

        function enableMainButton() {
            if (!selectedRateKey) {
                return;
            }
            var button = getMainButton();
            if (button) {
                button.classList.remove("disabled");
            }
        }

        function watchMainButton() {
            var button = getMainButton();
            if (!button) {
                return;
            }
            var observer = new MutationObserver(function () {
                if (!selectedRateKey && !button.classList.contains("disabled")) {
                    button.classList.add("disabled");
                }
            });
            observer.observe(button, {
                attributes: true,
                attributeFilter: ["class"],
            });
        }

        function formatFee(fee) {
            return new Intl.NumberFormat("vi-VN", {
                style: "currency",
                currency: "VND",
            }).format(fee);
        }

        function showLoading() {
            selectedRateKey = null;
            disableMainButton();
            ratesContainer.innerHTML =
                '<div class="goship-loading">' +
                '<i class="fa fa-spinner fa-spin"></i>' +
                'Đang tải phí vận chuyển...</div>';
        }

        function showError(message) {
            selectedRateKey = null;
            disableMainButton();
            ratesContainer.innerHTML =
                '<div class="goship-error">' + message + '</div>';
        }

        function updateCartSummaries(result) {
            if (!result.amount_delivery && !result.amount_total) {
                return;
            }

            var summaryRoots = document.querySelectorAll(
                "#o_cart_summary_offcanvas, div.o_total_card"
            );
            summaryRoots.forEach(function (root) {
                var amountDelivery = root.querySelector(
                    'tr[name="o_order_delivery"] .monetary_field'
                );
                var amountUntaxed = root.querySelector(
                    'tr[name="o_order_total_untaxed"] .monetary_field'
                );
                var amountTax = root.querySelector(
                    'tr[name="o_order_total_taxes"] .monetary_field'
                );
                var amountTotals = root.parentElement
                    ? root.parentElement.querySelectorAll(
                          'tr[name="o_order_total"] .monetary_field, #amount_total_summary.monetary_field'
                      )
                    : [];

                if (amountDelivery && result.amount_delivery) {
                    var noDmMsg = amountDelivery.parentElement ? amountDelivery.parentElement.querySelector('span[name="o_message_no_dm_set"]') : null;
                    if (noDmMsg) {
                        noDmMsg.classList.add("d-none");
                    }
                    amountDelivery.classList.remove("d-none");
                    amountDelivery.innerHTML = result.amount_delivery;
                }
                if (amountUntaxed && result.amount_untaxed) {
                    amountUntaxed.innerHTML = result.amount_untaxed;
                }
                if (amountTax && result.amount_tax) {
                    amountTax.innerHTML = result.amount_tax;
                }
                if (result.amount_total) {
                    amountTotals.forEach(function (total) {
                        total.innerHTML = result.amount_total;
                    });
                }
            });
        }

        function triggerRateChange(inputEl) {
            var rateKey = inputEl.value;
            var fee = inputEl.dataset.fee;
            var snapshot = JSON.parse(inputEl.dataset.snapshot);

            disableMainButton();

            fetch("/shop/goship/set_rate", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    jsonrpc: "2.0",
                    method: "call",
                    params: {
                        rate_key: rateKey,
                        snapshot: snapshot,
                        fee: parseFloat(fee),
                    },
                }),
            })
                .then(function (response) {
                    return response.json();
                })
                .then(function (data) {
                    var result = data.result || {};
                    if (result.success) {
                        selectedRateKey = rateKey;
                        updateCartSummaries(result);
                        enableMainButton();
                    } else {
                        selectedRateKey = null;
                        disableMainButton();
                    }
                })
                .catch(function (err) {
                    console.error("Error setting rate:", err);
                    selectedRateKey = null;
                    disableMainButton();
                });
        }

        function renderRates(rates) {
            ratesContainer.innerHTML = "";

            rates.forEach(function (rate, index) {
                var opt = rate.option || {};
                var raw = rate.rawRate || {};
                var carrierName =
                    opt.carrier_name ||
                    raw.carrier_name ||
                    "Hãng vận chuyển";
                var serviceName =
                    opt.service_name || raw.service_name || "Tiêu chuẩn";
                var snapshot = {
                    carrierCode:
                        opt.carrier_code ||
                        raw.carrier_short_name ||
                        raw.carrier_code || "",
                    carrierName: carrierName,
                    serviceName: serviceName,
                    fee: opt.fee,
                    paymentMethod: "cod",
                    shippingRateKey: rate.key,
                };

                var label = document.createElement("label");
                label.className = "goship-rate-card";
                if (index === 0) {
                    label.classList.add("active");
                }

                var left = document.createElement("div");
                left.className = "d-flex align-items-center";

                var radio = document.createElement("input");
                radio.className = "form-check-input goship-rate-radio me-3 mt-0";
                radio.type = "radio";
                radio.name = "goship_rate";
                radio.value = rate.key;
                radio.dataset.fee = String(opt.fee);
                radio.dataset.snapshot = JSON.stringify(snapshot);
                if (index === 0) {
                    radio.checked = true;
                }

                var titleWrap = document.createElement("div");
                titleWrap.className = "goship-rate-copy";

                var title = document.createElement("p");
                title.className = "goship-rate-title";
                title.textContent = serviceName || carrierName;

                var subtitle = document.createElement("p");
                subtitle.className = "goship-rate-subtitle";
                var serviceLower = (serviceName || "").toLowerCase();
                if (
                    serviceLower.indexOf("nhanh") !== -1 ||
                    serviceLower.indexOf("hỏa") !== -1 ||
                    serviceLower.indexOf("hoa") !== -1 ||
                    serviceLower.indexOf("express") !== -1
                ) {
                    subtitle.textContent = "Giao trong 24h (Chỉ áp dụng nội thành HN)";
                } else {
                    subtitle.textContent = "Dự kiến giao: 2-3 ngày làm việc";
                }

                var fee = document.createElement("div");
                fee.className = "goship-rate-fee";
                fee.textContent = formatFee(opt.fee);

                titleWrap.appendChild(title);
                titleWrap.appendChild(subtitle);
                left.appendChild(radio);
                left.appendChild(titleWrap);
                label.appendChild(left);
                label.appendChild(fee);
                ratesContainer.appendChild(label);

                radio.addEventListener("change", function (ev) {
                    ratesContainer.querySelectorAll(".goship-rate-card").forEach(function(el) {
                        el.classList.remove("active");
                    });
                    var card = ev.target.closest(".goship-rate-card");
                    if (card) card.classList.add("active");
                    triggerRateChange(ev.target);
                });
            });

            var firstInput = ratesContainer.querySelector('input[name="goship_rate"]:checked');
            if (firstInput) {
                triggerRateChange(firstInput);
            }
        }

        function fetchRates() {
            var requestId = ++fetchRequestId;
            showLoading();

            fetch("/shop/goship/rates", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    jsonrpc: "2.0",
                    method: "call",
                    params: {},
                }),
            })
                .then(function (response) {
                    return response.json();
                })
                .then(function (data) {
                    if (requestId !== fetchRequestId) {
                        return;
                    }

                    var result = data.result || {};
                    if (!result.ok || !result.data || !result.data.length) {
                        showError(
                            "Không có đơn vị vận chuyển hỗ trợ địa chỉ này. Vui lòng chọn địa chỉ khác."
                        );
                        return;
                    }

                    renderRates(result.data);
                })
                .catch(function (err) {
                    if (requestId !== fetchRequestId) {
                        return;
                    }
                    console.error("Error fetching rates:", err);
                    showError("Không thể tải phí vận chuyển. Vui lòng thử lại.");
                });
        }

        function hasSelectedDeliveryAddress() {
            return Boolean(
                shopCheckout.querySelector('.card.bg-400[data-address-type="delivery"]')
            );
        }

        shopCheckout.querySelectorAll('.card[data-address-type="delivery"]').forEach(function (card) {
            var observer = new MutationObserver(function (mutations) {
                mutations.forEach(function (mutation) {
                    if (
                        mutation.attributeName === "class" &&
                        card.classList.contains("bg-400")
                    ) {
                        updateMainButtonForSelectedAddress();
                        if (card.dataset.addressComplete === "true") {
                            fetchRates();
                        }
                    }
                });
            });
            observer.observe(card, { attributes: true, attributeFilter: ["class"] });
        });

        watchMainButton();
        disableMainButton();
        updateMainButtonForSelectedAddress();
        if (hasSelectedDeliveryAddress()) {
            var selectedCard = getSelectedDeliveryCard();
            if (selectedCard && selectedCard.dataset.addressComplete === "true") {
                fetchRates();
            }
        } else {
            showError("Vui lòng chọn địa chỉ giao hàng để xem phí vận chuyển.");
        }
    }

    // Odoo loads scripts async — DOMContentLoaded may have already fired
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", setupGoshipCheckout);
    } else {
        setupGoshipCheckout();
    }
})();