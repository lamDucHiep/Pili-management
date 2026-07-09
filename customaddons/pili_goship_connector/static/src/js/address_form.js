(function () {
    "use strict";

    function setLoading(select, isLoading) {
        if (!select) return;
        select.disabled = !!isLoading;
        if (isLoading) {
            select.classList.add("pili-select-loading");
        } else {
            select.classList.remove("pili-select-loading");
        }
    }

    function showError(nearSelect, message) {
        if (!nearSelect) return;
        var existing = nearSelect.parentNode.querySelector(".pili-address-error");
        if (existing) {
            existing.remove();
        }
        var err = document.createElement("div");
        err.className = "pili-address-error";
        err.textContent = message;
        nearSelect.parentNode.appendChild(err);
        setTimeout(function () { err.remove(); }, 4000);
    }

    function clearOptions(select, placeholder) {
        select.innerHTML = "";
        select.appendChild(new Option(placeholder, ""));
    }

    function fetchJson(url, params, signal) {
        return fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                jsonrpc: "2.0",
                method: "call",
                params: params
            }),
            signal: signal
        }).then(function (response) { return response.json(); });
    }

    function selectedText(select) {
        if (!select || !select.selectedIndex || !select.options[select.selectedIndex]) {
            return "";
        }
        return select.options[select.selectedIndex].text || "";
    }

    function normalizeVietnamPlaceName(name) {
        return (name || "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .toLowerCase()
            .replace(/^(thanh pho|tp\.?|tinh|quan|huyen|thi xa|tx\.?|phuong|xa|thi tran)\s+/i, "")
            .replace(/[^a-z0-9]+/g, " ")
            .trim();
    }

    function stripRequiredOnHiddenFields(form) {
        form.querySelectorAll(
            ".d-none input, .d-none select, .d-none textarea, input[type='hidden']"
        ).forEach(function (element) {
            element.removeAttribute("required");
        });
    }

    function syncDefaultCheckbox(form) {
        var checkbox = form.querySelector("#pili_default_address");
        var hidden = form.querySelector("#pili_set_as_default");
        if (!checkbox || !hidden) {
            return;
        }
        hidden.value = checkbox.checked ? "1" : "0";
    }

    function showFormErrors(errorsDiv, result) {
        if (!errorsDiv) {
            return;
        }
        var form = errorsDiv.closest("form") || document.querySelector(".pili-goship-address-form");
        if (form) {
            form.querySelectorAll(".is-invalid").forEach(function (element) {
                if (!result.invalid_fields || !result.invalid_fields.includes(element.name)) {
                    element.classList.remove("is-invalid");
                }
            });
            (result.invalid_fields || []).forEach(function (fieldName) {
                if (form[fieldName]) {
                    form[fieldName].classList.add("is-invalid");
                }
            });
        }
        errorsDiv.replaceChildren();
        (result.messages || []).forEach(function (message) {
            var errorHeader = document.createElement("div");
            errorHeader.className = "alert alert-danger py-2 px-3 mb-2";
            errorHeader.textContent = message;
            errorsDiv.appendChild(errorHeader);
        });
    }

    function saveAddress(form, errorsDiv, saveButton) {
        syncDefaultCheckbox(form);
        stripRequiredOnHiddenFields(form);
        if (!form.reportValidity()) {
            return Promise.resolve();
        }

        var submitUrl = form.dataset.submitUrl || form.getAttribute("action") || "/shop/address/submit";
        var originalLabel = saveButton.textContent;
        saveButton.disabled = true;
        saveButton.classList.add("pili-address-saving");
        saveButton.textContent = "Đang lưu...";

        return fetch(submitUrl, {
            method: "POST",
            body: new FormData(form),
            headers: { "X-Requested-With": "XMLHttpRequest" }
        })
            .then(function (response) { return response.json(); })
            .then(function (result) {
                if (result.redirectUrl) {
                    window.location.href = result.redirectUrl;
                    return;
                }
                showFormErrors(errorsDiv, result);
            })
            .catch(function (err) {
                console.error("Error saving address:", err);
                if (errorsDiv) {
                    var errBox = document.createElement("div");
                    errBox.className = "alert alert-danger py-2 px-3 mb-2";
                    errBox.textContent = "Không lưu được địa chỉ. Vui lòng thử lại.";
                    errorsDiv.replaceChildren(errBox);
                }
            })
            .finally(function () {
                saveButton.disabled = false;
                saveButton.classList.remove("pili-address-saving");
                saveButton.textContent = originalLabel;
            });
    }

    function archiveAddress(partnerId) {
        return fetchJson("/my/address/archive", { partner_id: partnerId }).then(function (payload) {
            if (payload.error) {
                throw new Error(payload.error.data && payload.error.data.message || "Không thể xóa địa chỉ.");
            }
            return payload.result;
        });
    }

    function confirmDeleteAddress() {
        return window.confirm("Bạn có chắc muốn xóa địa chỉ này?");
    }

    function setupAddressDelete(section) {
        var deleteButton = section.querySelector("#delete_address");
        if (!deleteButton || deleteButton.dataset.piliGoshipDeleteReady) {
            return;
        }
        deleteButton.dataset.piliGoshipDeleteReady = "1";

        var errorsDiv = section.querySelector("#errors");
        deleteButton.addEventListener("click", function (ev) {
            ev.preventDefault();
            var partnerId = deleteButton.dataset.partnerId;
            if (!partnerId || !confirmDeleteAddress()) {
                return;
            }

            var originalLabel = deleteButton.textContent;
            deleteButton.disabled = true;
            deleteButton.textContent = "Đang xóa...";

            archiveAddress(partnerId)
                .then(function () {
                    window.location.href = "/shop/checkout";
                })
                .catch(function (err) {
                    deleteButton.disabled = false;
                    deleteButton.textContent = originalLabel;
                    if (errorsDiv) {
                        var errBox = document.createElement("div");
                        errBox.className = "alert alert-danger";
                        errBox.textContent = err.message || "Không thể xóa địa chỉ.";
                        errorsDiv.replaceChildren(errBox);
                    }
                });
        });
    }

    function setupCheckoutAddressRemoval() {
        document.addEventListener("click", function (ev) {
            var removeButton = ev.target.closest(".o_remove_address");
            if (!removeButton || !removeButton.closest("#shop_checkout, #delivery_address_list")) {
                return;
            }
            ev.preventDefault();
            ev.stopPropagation();

            var partnerId = removeButton.dataset.partnerId;
            if (!partnerId || !confirmDeleteAddress()) {
                return;
            }

            removeButton.setAttribute("aria-disabled", "true");
            archiveAddress(partnerId)
                .then(function () {
                    window.location.reload();
                })
                .catch(function () {
                    removeButton.removeAttribute("aria-disabled");
                    window.alert("Không thể xóa địa chỉ này.");
                });
        });
    }

    function setupAddressSave(form) {
        if (!form || form.dataset.piliGoshipSaveReady) {
            return;
        }
        form.dataset.piliGoshipSaveReady = "1";

        var section = form.closest(".s_pili_goship_address_page");
        if (!section) {
            return;
        }

        setupAddressDelete(section);

        var errorsDiv = section.querySelector("#errors");
        var saveButton = section.querySelector("#pili_save_address");
        var checkbox = form.querySelector("#pili_default_address");

        if (checkbox) {
            checkbox.addEventListener("change", function () {
                syncDefaultCheckbox(form);
            });
        }

        form.addEventListener("submit", function (ev) {
            ev.preventDefault();
            if (saveButton) {
                saveAddress(form, errorsDiv, saveButton);
            }
        });

        if (saveButton) {
            saveButton.addEventListener("click", function (ev) {
                ev.preventDefault();
                saveAddress(form, errorsDiv, saveButton);
            });
        }
    }

    function setupAddressForm(form) {
        if (!form || form.dataset.piliGoshipAddressReady) {
            return;
        }
        form.dataset.piliGoshipAddressReady = "1";

        setupAddressSave(form);

        var stateSelect = form.querySelector('select[name="state_id"]');
        var districtSelect = form.querySelector('select[name="district_id"]');
        var wardSelect = form.querySelector('select[name="ward_id"]');
        var cityInput = form.querySelector('input[name="city"]');
        var inflightDistricts = null;
        var inflightWards = null;

        if (!stateSelect || !districtSelect || !wardSelect) {
            return;
        }

        function setCityFromState() {
            if (cityInput) {
                cityInput.value = selectedText(stateSelect);
            }
        }

        function syncRequiredState() {
            stateSelect.required = true;
            districtSelect.required = Boolean(stateSelect.value);
            wardSelect.required = Boolean(districtSelect.value);
        }

        function resetDistrictAndWard() {
            clearOptions(districtSelect, "Quận / Huyện...");
            clearOptions(wardSelect, "Phường / Xã...");
            syncRequiredState();
        }

        function resetWard() {
            clearOptions(wardSelect, "Phường / Xã...");
            syncRequiredState();
        }

        function appendOptions(select, items) {
            items.forEach(function (item) {
                var opt = document.createElement("option");
                opt.value = item.id;
                opt.text = item.name;
                select.appendChild(opt);
            });
        }

        function findDuplicateStateOption() {
            var currentName = normalizeVietnamPlaceName(selectedText(stateSelect));
            if (!currentName) {
                return null;
            }
            for (var i = 0; i < stateSelect.options.length; i += 1) {
                var option = stateSelect.options[i];
                if (!option.value || option.value === stateSelect.value) {
                    continue;
                }
                if (normalizeVietnamPlaceName(option.text) === currentName) {
                    return option;
                }
            }
            return null;
        }

        function loadDistricts(stateID) {
            var controller = new AbortController();
            inflightDistricts = controller;
            setLoading(districtSelect, true);

            fetchJson("/shop/get_districts",
                { state_id: parseInt(stateID, 10) },
                controller.signal
            )
            .then(function (data) {
                if (data.result && data.result.length) {
                    appendOptions(districtSelect, data.result);
                    return;
                }
                var duplicateOption = findDuplicateStateOption();
                if (!duplicateOption) {
                    return;
                }
                return fetchJson("/shop/get_districts",
                    { state_id: parseInt(duplicateOption.value, 10) },
                    controller.signal
                ).then(function (fallbackData) {
                    if (fallbackData.result && fallbackData.result.length) {
                        stateSelect.value = duplicateOption.value;
                        setCityFromState();
                        appendOptions(districtSelect, fallbackData.result);
                    }
                });
            })
            .catch(function (err) {
                if (err.name === "AbortError") { return; }
                console.error("Error fetching districts:", err);
                showError(districtSelect, "Không tải được danh sách quận/huyện. Vui lòng thử lại.");
            })
            .finally(function () {
                if (inflightDistricts === controller) {
                    inflightDistricts = null;
                }
                setLoading(districtSelect, false);
                syncRequiredState();
            });
        }

        function loadWards(districtID) {
            var controller = new AbortController();
            inflightWards = controller;
            setLoading(wardSelect, true);

            fetchJson("/shop/get_wards",
                { district_id: parseInt(districtID, 10) },
                controller.signal
            )
            .then(function (data) {
                if (data.result) {
                    appendOptions(wardSelect, data.result);
                }
            })
            .catch(function (err) {
                if (err.name === "AbortError") { return; }
                console.error("Error fetching wards:", err);
                showError(wardSelect, "Không tải được danh sách phường/xã. Vui lòng thử lại.");
            })
            .finally(function () {
                if (inflightWards === controller) {
                    inflightWards = null;
                }
                setLoading(wardSelect, false);
                syncRequiredState();
            });
        }

        stateSelect.addEventListener("change", function (ev) {
            var stateID = ev.target.value;

            if (inflightDistricts) { inflightDistricts.abort(); }
            if (inflightWards) { inflightWards.abort(); }

            resetDistrictAndWard();

            if (stateID) {
                setCityFromState();
                loadDistricts(stateID);
            } else if (cityInput) {
                cityInput.value = "";
            }
        });

        districtSelect.addEventListener("change", function (ev) {
            var districtID = ev.target.value;

            if (inflightWards) { inflightWards.abort(); }

            resetWard();

            if (districtID) {
                loadWards(districtID);
            }
        });

        if (stateSelect.value) {
            setCityFromState();
            if (districtSelect.options.length <= 1) {
                loadDistricts(stateSelect.value);
            }
        }
        if (districtSelect.value) {
            if (wardSelect.options.length <= 1) {
                loadWards(districtSelect.value);
            }
        }
        syncRequiredState();
    }

    function setupAllAddressForms() {
        document.querySelectorAll("form.address_autoformat").forEach(setupAddressForm);
    }

    setupCheckoutAddressRemoval();

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", setupAllAddressForms);
    } else {
        setupAllAddressForms();
    }
})();