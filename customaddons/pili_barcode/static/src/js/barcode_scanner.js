/** @odoo-module **/

/**
 * High-performance Global Barcode Scanner Listener.
 * Intercepts physical hardware scanner keystrokes, calculates adaptive delay,
 * and calls the registered active callback when a barcode is fully resolved.
 */
export class BarcodeScannerService {
    constructor(onScanCallback) {
        this.onScanCallback = onScanCallback;
        this.barcodeBuffer = "";
        this.lastKeyTime = 0;
        this.maxInterKeystrokeDelay = 150;
        this.adaptiveInactivityDelay = 50;
        this.scanTimeout = null;

        this.onGlobalKeyDown = this.onGlobalKeyDown.bind(this);
    }

    start() {
        document.addEventListener("keydown", this.onGlobalKeyDown);
    }

    stop() {
        document.removeEventListener("keydown", this.onGlobalKeyDown);
        if (this.scanTimeout) {
            clearTimeout(this.scanTimeout);
            this.scanTimeout = null;
        }
    }

    onGlobalKeyDown(ev) {
        const activeEl = document.activeElement;
        if (activeEl) {
            const tagName = activeEl.tagName.toLowerCase();
            if (
                (tagName === "input" && !activeEl.classList.contains("pili_barcode_input")) || 
                tagName === "textarea" || 
                tagName === "select" || 
                activeEl.isContentEditable
            ) {
                return;
            }
        }

        if (ev.ctrlKey || ev.altKey || ev.metaKey) {
            return;
        }

        const isSpecialKey = ev.key.length > 1 && ev.key !== "Enter" && ev.key !== "Tab";
        if (isSpecialKey) {
            return;
        }

        if (this.scanTimeout) {
            clearTimeout(this.scanTimeout);
            this.scanTimeout = null;
        }

        const currentTime = Date.now();
        const timeDiff = currentTime - this.lastKeyTime;
        this.lastKeyTime = currentTime;

        if (timeDiff > 0 && timeDiff <= 15) {
            this.adaptiveInactivityDelay = 20;
        } else if (timeDiff > 15) {
            this.adaptiveInactivityDelay = 150;
        }

        if (timeDiff > this.maxInterKeystrokeDelay) {
            this.barcodeBuffer = "";
        }

        if (ev.key !== "Enter" && ev.key !== "Tab") {
            this.barcodeBuffer += ev.key;
            
            // Sync with manual input if it exists and is not currently focused
            const inputEl = document.querySelector(".pili_barcode_input");
            if (inputEl && activeEl !== inputEl) {
                inputEl.value = this.barcodeBuffer;
            }
        }

        const isEndCharacter = ev.key === "Enter" || ev.key === "Tab";
        if (isEndCharacter) {
            const barcode = this.barcodeBuffer.trim();
            this.barcodeBuffer = "";

            const inputEl = document.querySelector(".pili_barcode_input");
            if (inputEl) {
                inputEl.value = "";
            }

            if (barcode.length >= 3) {
                ev.preventDefault();
                ev.stopPropagation();
                if (this.onScanCallback) {
                    this.onScanCallback(barcode);
                }
            }
            return;
        }

        this.scanTimeout = setTimeout(() => {
            const barcode = this.barcodeBuffer.trim();
            if (barcode.length >= 3) {
                this.barcodeBuffer = "";
                
                const inputEl = document.querySelector(".pili_barcode_input");
                if (inputEl) {
                    inputEl.value = "";
                }

                if (this.onScanCallback) {
                    this.onScanCallback(barcode);
                }
            }
        }, this.adaptiveInactivityDelay);
    }
}
