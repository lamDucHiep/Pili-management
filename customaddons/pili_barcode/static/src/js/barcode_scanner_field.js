/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, useRef, useState, onWillUnmount, onMounted, onPatched } from "@odoo/owl";
import { formatFloat } from "@web/views/fields/formatters";
import { BarcodeScannerService } from "./barcode_scanner";
import { BarcodeCacheManager } from "./barcode_cache";

/**
 * High-performance Barcode Scanner OWL Component for Odoo 19.
 * Coordinates UI rendering, flashing animations, and delegates
 * keyboard intercepting and ORM mapping data cache to dedicated services.
 */
export class BarcodeScannerField extends Component {
    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.inputRef = useRef("barcodeInput");
        
        this.state = useState({
            processing: false,
            unsavedCount: 0,
        });
        
        this.clientScanMap = new Map();
        this.activeAnimations = new Map();
        this.subRecordIdToDOMRowMap = new Map();

        this.isReloading = false;
        this.isApplyingFlashes = false;
        this.isDestroyed = false;
        this.isSaving = false;

        // Initialize BarcodeCacheManager
        this.cache = new BarcodeCacheManager(this.orm);

        // Initialize BarcodeScannerService
        this.scannerService = new BarcodeScannerService((barcode) => {
            if (this.isScannerDisabled) return;
            this.addToClientQueue(barcode);
        });

        this.onSaveBtnClick = this.onSaveBtnClick.bind(this);
        document.addEventListener("click", this.onSaveBtnClick, true);

        this.onBeforeUnload = this.onBeforeUnload.bind(this);
        window.addEventListener("beforeunload", this.onBeforeUnload);

        this.onTableInput = (ev) => {
            const input = ev.target;
            if (input && input.tagName.toLowerCase() === "input" && input.closest(".o_list_table")) {
                this.applyDOMFlashes();
            }
        };
        document.addEventListener("input", this.onTableInput, true);

        this.lastScannedBarcode = null;
        this.tableObserver = null;

        // Register active scanner instance globally for FormController patching
        window.pili_active_scanner = this;
        this.lastDirtyState = false;
        
        onMounted(() => {
            this.lastDirtyState = this.props.record.dirty;
            this.cache.load(this.getPickingId()).then(() => {
                if (this.isDestroyed) return;
                this.cache.rebuild(this.props.record);
                setTimeout(() => this.applyDOMFlashes(), 0);
                this.setupTableObserver();
                this.scannerService.start();
            });
        });

        onPatched(() => {
            if (this.isSaving || this.isDestroyed) return;
            const isDirty = this.props.record.dirty;
            if (this.clientScanMap && this.clientScanMap.size > 0 && this.lastDirtyState && !isDirty) {
                this.clientScanMap.clear();
                this.state.unsavedCount = 0;
                this.cache.load(this.getPickingId()).then(() => {
                    if (this.isDestroyed) return;
                    this.cache.rebuild(this.props.record);
                    setTimeout(() => this.applyDOMFlashes(), 0);
                });
            } else {
                this.cache.rebuild(this.props.record);
            }
            this.lastDirtyState = isDirty;
            this.setupTableObserver(); // Re-bind observer to the active DOM form node
            setTimeout(() => this.applyDOMFlashes(), 0);
        });

        onWillUnmount(() => {
            this.isDestroyed = true;
            if (window.pili_active_scanner === this) {
                window.pili_active_scanner = null;
            }
            document.removeEventListener("click", this.onSaveBtnClick, true);
            window.removeEventListener("beforeunload", this.onBeforeUnload);
            document.removeEventListener("input", this.onTableInput, true);
            this.scannerService.stop();
            if (this.tableObserver) {
                this.tableObserver.disconnect();
            }
        });
    }

    get isScannerDisabled() {
        const record = this.props.record;
        if (!record || !record.data) return true;
        const state = record.data.state;
        return state === "draft" || state === "done" || state === "cancel";
    }

    get scannerPlaceholder() {
        if (!this.props.record || !this.props.record.data) return "";
        const state = this.props.record.data.state;
        if (state === "draft" || state === "done" || state === "cancel") {
            return _t("Barcode Scanning Locked...");
        }
        return _t("Type manually...");
    }

    get scannerStatusSubtitle() {
        if (this.state.processing) {
            return _t("Processing scanned data...");
        }
        if (!this.props.record || !this.props.record.data) {
            return "";
        }
        const state = this.props.record.data.state;
        if (state === "draft" || state === "done" || state === "cancel") {
            return _t("Barcode Scanning Locked");
        }
        return _t("Ready to scan");
    }

    getPickingId() {
        const record = this.props.record;
        return record.resId || (record.data && record.data.id) || (record.model && record.model.root && record.model.root.resId) || false;
    }

    /**
     * Intercepts Save button click and triggers a native Odoo save.
     */
    async onSaveBtnClick(ev) {
        const btn = ev.target.closest(".pili_btn_save_large, .pili_btn_save_large_bottom");
        if (!btn) return;

        // Prevent double clicking / redundant saving
        if (this.state.processing || this.isSaving || this.isDestroyed) return;

        // Prevent standard event behavior to bypass Odoo's button click action
        ev.preventDefault();
        ev.stopPropagation();

        // Disconnect observer and set saving flag to prevent any DOM updates or flashes
        // during intermediate Virtual DOM writes and Odoo save cycles.
        if (this.tableObserver) {
            this.tableObserver.disconnect();
            this.tableObserver = null;
        }
        this.isSaving = true;
        this.state.processing = true;

        const scansToCommit = new Map(this.clientScanMap);

        try {
            const record = this.props.record;

            // Clear scans immediately so that any background updates see empty scan buffer
            this.clientScanMap.clear();
            this.state.unsavedCount = 0;

            // 1. Commit and sync all client-side buffered scans to Odoo's Virtual DOM in a single batch pass
            if (scansToCommit.size > 0) {
                for (const [barcode, scannedQty] of scansToCommit.entries()) {
                    if (scannedQty > 0) {
                        const subRecord = this.cache.getRecordByBarcode(barcode);
                        if (subRecord) {
                            const qtyFieldName = this.cache.getQtyFieldName(subRecord);
                            const currentQty = subRecord.data[qtyFieldName] || 0;
                            const newQty = currentQty + scannedQty;
                            
                            // Perform VDOM update
                            await subRecord.update({ [qtyFieldName]: newQty });
                        }
                    }
                }
            }

            if (this.isDestroyed) return;

            // 2. Trigger native Odoo record save to commit changes to database.
            await record.save();

            if (this.isDestroyed) return;

            // Reload our lightweight cache from database to sync base quantities
            await this.cache.load(this.getPickingId());
            
            this.notification.add(_t("Changes saved successfully."), {
                type: "success",
                sticky: false,
            });
        } catch (e) {
            console.error("Failed to save picking record:", e);
            
            // Restore client scan map if the save fails to prevent data loss
            if (scansToCommit && scansToCommit.size > 0) {
                for (const [barcode, qty] of scansToCommit.entries()) {
                    const current = this.clientScanMap.get(barcode) || 0;
                    this.clientScanMap.set(barcode, current + qty);
                }
                let totalUnsaved = 0;
                for (const qty of this.clientScanMap.values()) {
                    totalUnsaved += qty;
                }
                this.state.unsavedCount = totalUnsaved;
            }

            this.notification.add(_t("Failed to save changes."), {
                type: "danger",
            });
        } finally {
            if (!this.isDestroyed) {
                this.isSaving = false;
                this.state.processing = false;
                
                // Rebuild cache from final record state, re-enable observer and apply flashes
                this.cache.rebuild(this.props.record);
                this.setupTableObserver();
                this.applyDOMFlashes();
            }
        }
    }

    /**
     * Prevents data loss on reload or exit if there are unsaved scans.
     */
    onBeforeUnload(ev) {
        if (this.clientScanMap && this.clientScanMap.size > 0) {
            ev.preventDefault();
            ev.returnValue = _t("You have unsaved scanned quantities. Are you sure you want to leave?");
            return ev.returnValue;
        }
    }

    /**
     * Handles manual keyboard submit in the focused input.
     */
    async onKeyDown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            ev.stopPropagation();
            
            const barcode = (ev.target.value || "").trim();
            if (!barcode) return;

            if (this.inputRef.el) {
                this.inputRef.el.value = "";
            }
            if (this.scannerService) {
                this.scannerService.barcodeBuffer = "";
            }
            this.addToClientQueue(barcode);
        }
    }

    /**
     * Handles clicking the Submit button.
     */
    async onClickSubmit(ev) {
        if (this.state.processing || this.isDestroyed) return;

        const inputEl = this.inputRef.el;
        if (!inputEl) return;

        const barcode = (inputEl.value || "").trim();
        if (!barcode) return;

        inputEl.value = "";
        if (this.scannerService) {
            this.scannerService.barcodeBuffer = "";
        }
        this.addToClientQueue(barcode);
    }

    /**
     * Processes scanned barcode by validating and adding it to the scan map.
     */
    async addToClientQueue(barcode) {
        if (this.isScannerDisabled) {
            this.notification.add(_t("Cannot scan barcode. The picking must be in an active state to scan products."), {
                title: _t("Barcode Scanning Locked"),
                type: "warning"
            });
            return;
        }
        // Prevent scanning while busy processing a prior scan or save
        if (this.state.processing || this.isDestroyed) {
            return;
        }

        const record = this.props.record;
        const pickingId = this.getPickingId();
        if (!pickingId) {
            this.notification.add(_t("Please save the picking record before scanning products."), {
                title: _t("Unsaved Record"),
                type: "warning"
            });
            return;
        }

        if (this.inputRef.el) {
            const inputEl = this.inputRef.el;
            inputEl.classList.remove("pili_input_success_flash", "pili_input_error_flash");
            void inputEl.offsetWidth;
            inputEl.classList.add("pili_input_success_flash");
            setTimeout(() => {
                if (this.isDestroyed) return;
                inputEl.classList.remove("pili_input_success_flash");
            }, 800);
        }

        const product = await this.cache.getOrFetchProduct(barcode);
        if (this.isDestroyed) return;

        if (!product) {
            if (this.inputRef.el) {
                const inputEl = this.inputRef.el;
                inputEl.classList.remove("pili_input_success_flash", "pili_input_error_flash");
                void inputEl.offsetWidth;
                inputEl.classList.add("pili_input_error_flash");
                setTimeout(() => {
                    if (this.isDestroyed) return;
                    inputEl.classList.remove("pili_input_error_flash");
                }, 800);
            }
            this.notification.add(_t("Product barcode not found in system."), {
                title: _t("Unknown Product"),
                type: "danger",
            });
            this.triggerFormFlash(false);
            return;
        }

        const subRecord = this.cache.getRecordByBarcode(barcode);
        if (subRecord) {
            // Update client-side buffered scans map (O(1) local bouncing - NO RPC network latency)
            const scanQty = this.clientScanMap.get(barcode) || 0;
            this.clientScanMap.set(barcode, scanQty + 1);

            // Record active animation start timestamp (matching the 1.5s SCSS animation duration)
            this.activeAnimations.set(barcode, Date.now());

            let totalUnsaved = 0;
            for (const qty of this.clientScanMap.values()) {
                totalUnsaved += qty;
            }
            this.state.unsavedCount = totalUnsaved;

            // Force restart the CSS scale/flash transition on the specific row and quantity cell
            const matchedRow = this.subRecordIdToDOMRowMap.get(subRecord.id) || this.getRowByBarcode(barcode);
            if (matchedRow) {
                const qtyCell = this.getColumnCell(matchedRow, "quantity") || 
                                this.getColumnCell(matchedRow, "quantity_done") || 
                                this.getColumnCell(matchedRow, "product_uom_qty");
                if (qtyCell) {
                    qtyCell.classList.remove("pili_qty_flash_active");
                    qtyCell.style.animation = "";
                    const targetTextEl = qtyCell.querySelector("span") || qtyCell.querySelector("div") || qtyCell.querySelector("input") || qtyCell;
                    if (targetTextEl) {
                        targetTextEl.style.animation = "";
                    }
                    void qtyCell.offsetWidth; // Force synchronous browser reflow
                }
                matchedRow.classList.remove("pili_row_flash_active");
                void matchedRow.offsetWidth; // Force synchronous browser reflow
            }

            // Immediately redraw client VDOM on the active DOM page
            this.applyDOMFlashes();
            this.triggerFormFlash(true);
        } else {
            // Extra product scanned for the first time: Call backend API immediately to add it to operations list
            try {
                this.state.processing = true;

                this.notification.add(
                    _t("Adding extra product to operations list..."),
                    { type: "info", sticky: false }
                );

                const res = await this.orm.call(
                    "stock.picking",
                    "pili_add_extra_product_rpc",
                    [pickingId, barcode]
                );

                if (this.isDestroyed) return;

                if (res && res.status === "success") {
                    // Reload the Odoo record from database to draw new row immediately in Odoo UI
                    if (record.model && record.model.root) {
                        await record.model.root.load();
                    }

                    if (this.isDestroyed) return;

                    // Reload cache and base quantities
                    await this.cache.load(pickingId);

                    if (this.isDestroyed) return;

                    this.notification.add(
                        _t("Product added successfully."),
                        { type: "success" }
                    );

                    this.activeAnimations.set(barcode, Date.now());

                    this.applyDOMFlashes();
                    this.triggerFormFlash(true);
                } else {
                    this.notification.add(
                        res.message || _t("Failed to add extra product."),
                        { type: "danger" }
                    );
                    this.triggerFormFlash(false);
                }
            } catch (e) {
                console.error("Failed to add extra product immediately:", e);
                this.notification.add(_t("Error communicating with server."), { type: "danger" });
                this.triggerFormFlash(false);
            } finally {
                if (!this.isDestroyed) {
                    this.state.processing = false;
                }
            }
        }
    }

    /**
     * Resolves DOM row matching the barcode (O(1) lookup).
     */
    getRowByBarcode(barcode) {
        const product = this.cache.productCache[barcode];
        if (!product) return null;
        
        const subRecord = this.cache.getRecordByBarcode(barcode);
        if (subRecord) {
            // 1. Check O(1) DOM Row Map by subRecord ID (very fast)
            if (this.subRecordIdToDOMRowMap && this.subRecordIdToDOMRowMap.has(subRecord.id)) {
                const cachedRow = this.subRecordIdToDOMRowMap.get(subRecord.id);
                if (document.body.contains(cachedRow)) {
                    return cachedRow;
                }
            }
            
            // 2. Fallback query
            let row = document.querySelector(`.o_list_table .o_data_row[data-id="${subRecord.id}"]`);
            if (row) return row;
            
            if (subRecord.resId) {
                row = document.querySelector(`.o_list_table .o_data_row[data-id="${subRecord.resId}"]`);
                if (row) return row;
            }
        }
        
        return null;
    }

    /**
     * Robustly resolves specific cells inside list view.
     */
    getColumnCell(row, fieldName) {
        if (!row) return null;
        
        let cell = row.querySelector(`td[data-name='${fieldName}']`);
        if (cell) return cell;
        
        cell = row.querySelector(`td[name='${fieldName}'], [name='${fieldName}']`);
        if (cell) return cell;

        cell = row.querySelector(`.o_column_${fieldName}, .o_${fieldName}_cell`);
        if (cell) return cell;

        const table = row.closest(".o_list_table") || row.closest("table");
        if (table) {
            const ths = Array.from(table.querySelectorAll("thead th"));
            const idx = ths.findIndex(th => th.dataset.name === fieldName || th.getAttribute("name") === fieldName || th.getAttribute("data-name") === fieldName);
            if (idx !== -1) {
                const cells = row.querySelectorAll("td");
                if (cells[idx]) return cells[idx];
            }
        }
        return null;
    }

    /**
     * Re-applies custom quantity highlights, active scale animations, and highlights extra products.
     */
    applyDOMFlashes() {
        if (this.isApplyingFlashes || this.isDestroyed) return;
        this.isApplyingFlashes = true;

        if (this.tableObserver) {
            this.tableObserver.disconnect();
        }

        try {
            // Clear old scanned classes safely across all Odoo column naming variants
            const allQtyCells = document.querySelectorAll(
                ".o_list_table td[data-name='quantity'], .o_list_table td[data-name='quantity_done'], " +
                ".o_list_table td[name='quantity'], .o_list_table td[name='quantity_done'], " +
                ".o_list_table td.o_column_quantity, .o_list_table td.o_column_quantity_done"
            );
            allQtyCells.forEach(cell => {
                cell.classList.remove("pili_scanned_qty");
            });

            // Build O(1) DOM Row Map and apply amber highlights for extra products in a single O(M) pass
            this.subRecordIdToDOMRowMap = new Map();
            const rows = document.querySelectorAll(".o_list_table .o_data_row");
            rows.forEach(row => {
                const dataId = row.dataset.id || row.getAttribute("data-id");
                if (dataId) {
                    this.subRecordIdToDOMRowMap.set(dataId, row);
                }

                // Identify demand cell and permanently highlight extra scans (demand = 0.0) with Amber
                const demandCell = this.getColumnCell(row, "product_uom_qty");
                if (demandCell) {
                    const val = parseFloat((demandCell.textContent || "").trim().replace(",", "."));
                    if (val === 0) {
                        demandCell.classList.add("pili_extra_barcode_qty");
                    }
                }

                const doneCell = this.getColumnCell(row, "quantity") || this.getColumnCell(row, "quantity_done");
                if (doneCell) {
                    // Optimize and compute dynamic client-side quantity by adding buffered scans
                    // Find the corresponding sub-record in O(1) via map lookup
                    const subRec = this.cache.subRecordIdToRecordMap.get(dataId);

                    if (subRec) {
                        // Lookup the correct product barcode of this sub-record in O(1) from map cache
                        const productId = this.cache.getRecordProductId(subRec);
                        const matchBarcode = this.cache.productIdToBarcodeMap.get(productId);

                        if (matchBarcode) {
                            const qtyFieldName = this.cache.getQtyFieldName(subRec);
                            const baseVal = subRec.data[qtyFieldName] || 0;
                            const scannedVal = this.clientScanMap.get(matchBarcode) || 0;
                            const displayVal = baseVal + scannedVal;

                             const targetTextEl = doneCell.querySelector("span") || doneCell.querySelector("div") || doneCell.querySelector("input") || doneCell;
                             if (targetTextEl && document.activeElement !== targetTextEl) {
                                 if (targetTextEl.tagName.toLowerCase() === "input") {
                                     targetTextEl.value = displayVal;
                                 } else {
                                     // Safely mutate the existing text node's value to prevent breaking OWL's tracking tree
                                     let textNode = null;
                                     for (const child of targetTextEl.childNodes) {
                                         if (child.nodeType === Node.TEXT_NODE) {
                                             textNode = child;
                                             break;
                                         }
                                     }
                                     const digits = subRec.fields?.[qtyFieldName]?.digits ?? [16, 0];
                                     const newTextVal = formatFloat(displayVal, { digits });
                                     if (textNode) {
                                         if (textNode.nodeValue !== newTextVal) {
                                             textNode.nodeValue = newTextVal;
                                         }
                                     } else {
                                         targetTextEl.textContent = newTextVal;
                                     }
                                 }
                             }

                              // Update dynamic, real-time client-side quantity status decorations
                              const demandVal = subRec.data.product_uom_qty || 0;
                              let currentQtyVal = displayVal;
                              const inputEl = doneCell.querySelector("input");
                              if (inputEl) {
                                  const rawVal = inputEl.value.trim().replace(",", ".");
                                  if (rawVal !== "") {
                                      currentQtyVal = parseFloat(rawVal) || 0;
                                  }
                              }

                              doneCell.classList.remove("pili_qty_status_success", "pili_qty_status_danger", "pili_qty_status_warning");
                              if (currentQtyVal === demandVal) {
                                  doneCell.classList.add("pili_qty_status_success");
                              } else if (currentQtyVal > demandVal) {
                                  doneCell.classList.add("pili_qty_status_danger");
                              }
                         }
                    }
                }
            });

            // 1. Re-apply regular scans visual indicators
            if (this.clientScanMap && this.clientScanMap.size > 0) {
                for (const [barcode, qty] of this.clientScanMap.entries()) {
                    if (qty > 0) {
                        const r = this.getRowByBarcode(barcode);
                        if (r) {
                            const qtyCell = this.getColumnCell(r, "quantity") || 
                                            this.getColumnCell(r, "quantity_done") || 
                                            this.getColumnCell(r, "product_uom_qty");
                            if (qtyCell) {
                                qtyCell.classList.add("pili_scanned_qty");
                            }
                        }
                    }
                }
            }

            // 2. Re-apply active flash animations and scrolling (1.5s time window)
            if (this.activeAnimations && this.activeAnimations.size > 0) {
                const now = Date.now();
                for (const [barcode, animStart] of this.activeAnimations.entries()) {
                    const r = this.getRowByBarcode(barcode);
                    if (now - animStart < 1500) {
                        if (r) {
                            const qtyCell = this.getColumnCell(r, "quantity") || 
                                            this.getColumnCell(r, "quantity_done") || 
                                            this.getColumnCell(r, "product_uom_qty");
                            if (qtyCell) {
                                if (!qtyCell.classList.contains("pili_qty_flash_active")) {
                                    qtyCell.classList.add("pili_qty_flash_active");
                                }
                                if (!r.classList.contains("pili_row_flash_active")) {
                                    r.classList.add("pili_row_flash_active");
                                    this.scrollToRow(r);
                                }

                                // Directly apply the keyframe animation inline to the native value element
                                const targetTextEl = qtyCell.querySelector("span") || qtyCell.querySelector("div") || qtyCell.querySelector("input") || qtyCell;
                                if (targetTextEl) {
                                    if (targetTextEl !== qtyCell) {
                                        targetTextEl.style.transformOrigin = "right center";
                                        targetTextEl.style.display = "inline-block";
                                    }
                                    targetTextEl.style.animation = "pili_split_pill_flash_glow 1.5s cubic-bezier(0.25, 1, 0.5, 1) forwards";
                                }
                                qtyCell.style.animation = "pili_qty_flash 1.5s cubic-bezier(0.25, 1, 0.5, 1) forwards, pili_qty_border_flash 1.5s cubic-bezier(0.25, 1, 0.5, 1) forwards";
                            }
                        }
                    } else {
                        this.activeAnimations.delete(barcode);
                        // Remove classes after animation expires
                        if (r) {
                            const qtyCell = this.getColumnCell(r, "quantity") || 
                                            this.getColumnCell(r, "quantity_done") || 
                                            this.getColumnCell(r, "product_uom_qty");
                            if (qtyCell) {
                                qtyCell.classList.remove("pili_qty_flash_active");
                                qtyCell.style.animation = "";
                                const targetTextEl = qtyCell.querySelector("span") || qtyCell.querySelector("div") || qtyCell.querySelector("input") || qtyCell;
                                if (targetTextEl) {
                                    targetTextEl.style.animation = "";
                                    targetTextEl.style.transform = "";
                                    targetTextEl.style.textShadow = "";
                                    if (targetTextEl !== qtyCell) {
                                        targetTextEl.style.display = "";
                                    }
                                }
                            }
                            r.classList.remove("pili_row_flash_active");
                        }
                    }
                }
            }

            // 3. Update dynamic enabled/disabled state for custom header and footer Save buttons
            this.updateSaveButtonsDisabledState();
        } finally {
            this.isApplyingFlashes = false;
            if (!this.isDestroyed) {
                this.setupTableObserver();
            }
        }
    }

    /**
     * Dynamically shows or hides the custom Save buttons based on record dirty/unsaved state.
     */
    updateSaveButtonsDisabledState() {
        const hasUnsavedChanges = (this.state.unsavedCount > 0) || (this.props.record && this.props.record.dirty);
        
        const headerBtn = document.querySelector(".pili_btn_save_large");
        if (headerBtn) {
            headerBtn.disabled = !hasUnsavedChanges;
            headerBtn.style.setProperty("display", hasUnsavedChanges ? "inline-block" : "none", "important");
        }

        const bottomBtn = document.querySelector(".pili_btn_save_large_bottom");
        if (bottomBtn) {
            bottomBtn.disabled = !hasUnsavedChanges;
            const bottomBox = bottomBtn.closest("[data-od-id='pili-save-bottom-box']") || bottomBtn.parentElement;
            if (bottomBox) {
                bottomBox.style.setProperty("display", hasUnsavedChanges ? "flex" : "none", "important");
            }
        }

        // Prevent native Validate button from being hidden when the form is dirty
        const pickingState = this.props.record && this.props.record.data && this.props.record.data.state;
        if (pickingState === "assigned") {
            const validateBtns = document.querySelectorAll("button[name='button_validate']");
            for (const btn of validateBtns) {
                btn.style.setProperty("display", "inline-block", "important");
                btn.classList.remove("o_hidden", "d-none");
            }
        }
    }

    /**
     * Triggers a success or error flash around the form.
     */
    triggerFormFlash(isSuccess) {
        try {
            const formEl = this.inputRef.el ? this.inputRef.el.closest(".o_form_view") : null;
            if (formEl) {
                formEl.classList.remove("pili_form_scan_success", "pili_form_scan_error");
                void formEl.offsetWidth;
                formEl.classList.add(isSuccess ? "pili_form_scan_success" : "pili_form_scan_error");
                setTimeout(() => {
                    if (this.isDestroyed) return;
                    formEl.classList.remove("pili_form_scan_success", "pili_form_scan_error");
                }, 1800);
            }
        } catch (e) {
            console.error("Failed to trigger full-form flash animation:", e);
        }
    }

    /**
     * Scrolls the page to the target row.
     */
    scrollToRow(rowEl) {
        if (!rowEl) return;
        try {
            rowEl.scrollIntoView({
                behavior: "auto",
                block: "center",
                inline: "nearest"
            });
        } catch (e) {
            console.error("Failed to scroll to scanned row:", e);
        }
    }

    /**
     * Set up a MutationObserver to watch Odoo's form view for list view re-renders.
     * Leverages the `isApplyingFlashes` flag to gracefully bypass scanner-induced mutations.
     */
    setupTableObserver() {
        if (this.tableObserver) {
            this.tableObserver.disconnect();
        }

        const targetNode = this.inputRef.el ? this.inputRef.el.closest(".o_form_view") : document.querySelector(".o_form_view");
        if (!targetNode) return;

        this.tableObserver = new MutationObserver((mutations) => {
            if (this.isApplyingFlashes || this.isDestroyed) return;
            
            let shouldReapply = false;
            for (const m of mutations) {
                if (m.type === "childList" || m.type === "subtree") {
                    shouldReapply = true;
                    break;
                }
            }
            if (shouldReapply) {
                this.applyDOMFlashes();
            }
        });

        this.tableObserver.observe(targetNode, {
            childList: true,
            subtree: true
        });
    }
}

BarcodeScannerField.template = "pili_barcode.BarcodeScannerField";

export const barcodeScannerField = {
    component: BarcodeScannerField,
    supportedTypes: ["char"],
};

registry.category("fields").add("pili_barcode_scanner", barcodeScannerField);