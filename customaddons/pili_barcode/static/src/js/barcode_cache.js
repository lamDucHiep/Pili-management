/** @odoo-module **/

/**
 * High-performance Cache Manager for Barcode Operations.
 * Isolates Odoo ORM RPC queries, computes base quantities,
 * and maintains O(1) direct memory lookup maps.
 */
export class BarcodeCacheManager {
    constructor(orm) {
        this.orm = orm;
        this.productCache = {};
        this.baseQuantities = new Map();
        this.productIdToSubRecordsMap = new Map();
        this.subRecordIdToRecordMap = new Map();
        this.productIdToBarcodeMap = new Map();
    }

    /**
     * Load initial product details and base quantities from Stock Picking via RPC.
     */
    async load(pickingId, clearScansCallback = false) {
        if (!pickingId) return;
        try {
            const [products, lines] = await Promise.all([
                this.orm.call("stock.picking", "pili_get_picking_products_cache_rpc", [pickingId], {}, { silent: true }),
                this.orm.call("stock.picking", "pili_get_picking_lines_lightweight_rpc", [pickingId], {}, { silent: true })
            ]);

            this.productCache = {};
            this.productIdToBarcodeMap = new Map();
            for (const p of products) {
                if (p.barcode) {
                    this.productCache[p.barcode] = p;
                    this.productIdToBarcodeMap.set(p.product_id, p.barcode);
                }
            }

            this.baseQuantities = new Map();
            for (const line of lines) {
                if (line.barcode) {
                    const current = this.baseQuantities.get(line.barcode) || 0;
                    this.baseQuantities.set(line.barcode, current + (line.quantity || 0));
                }
            }

            if (clearScansCallback === true || typeof clearScansCallback === "function") {
                if (typeof clearScansCallback === "function") {
                    clearScansCallback();
                }
            }
        } catch (e) {
            console.error("Failed to load product cache and base quantities:", e);
        }
    }

    /**
     * Look up product details from local cache or fetch from server dynamically.
     */
    async getOrFetchProduct(barcode) {
        if (this.productCache[barcode]) {
            return this.productCache[barcode];
        }

        try {
            const products = await this.orm.call(
                "product.product",
                "search_read",
                [[["barcode", "=", barcode]], ["id", "display_name", "uom_id"]],
                { limit: 1 }
            );

            if (products && products.length > 0) {
                const p = products[0];
                const details = {
                    barcode: barcode,
                    product_id: p.id,
                    product_name: p.display_name,
                    uom_id: p.uom_id ? p.uom_id[0] : false,
                    uom_name: p.uom_id ? p.uom_id[1] : "",
                };
                this.productCache[barcode] = details;
                this.productIdToBarcodeMap.set(p.id, barcode);
                return details;
            }
        } catch (e) {
            console.error("Failed to fetch product details for barcode:", barcode, e);
        }
        return null;
    }

    /**
     * Rebuild one2many relation maps to support O(1) direct lookups.
     */
    rebuild(record) {
        this.productIdToSubRecordsMap = new Map();
        this.subRecordIdToRecordMap = new Map();
        
        const possibleFields = [
            "move_ids_without_package",
            "move_ids",
            "move_line_ids_without_package",
            "move_line_ids"
        ];
        
        for (const fieldName of possibleFields) {
            const list = record && record.data && record.data[fieldName];
            if (list && list.records) {
                for (const r of list.records) {
                    const pid = this.getRecordProductId(r);
                    if (pid) {
                        if (!this.productIdToSubRecordsMap.has(pid)) {
                            this.productIdToSubRecordsMap.set(pid, []);
                        }
                        this.productIdToSubRecordsMap.get(pid).push(r);
                    }
                    this.subRecordIdToRecordMap.set(r.id, r);
                    if (r.resId) {
                        this.subRecordIdToRecordMap.set(String(r.resId), r);
                    }
                }
            }
        }
    }

    /**
     * Resolve the virtual move line record corresponding to the barcode.
     */
    getRecordByBarcode(barcode) {
        const product = this.productCache[barcode];
        if (!product) return null;
        
        const records = this.productIdToSubRecordsMap.get(product.product_id);
        if (!records || records.length === 0) return null;

        // Prioritize incomplete lines first
        for (const r of records) {
            const qtyFieldName = this.getQtyFieldName(r);
            const done = r.data[qtyFieldName] || 0;
            const demand = r.data.product_uom_qty || 0;
            if (done < demand) {
                return r;
            }
        }

        // Fallback to first matched record
        return records[0];
    }

    /**
     * Extract many2one product ID from a record safely.
     */
    getRecordProductId(record) {
        if (!record || !record.data || !record.data.product_id) return null;
        const pVal = record.data.product_id;
        if (Array.isArray(pVal)) {
            return pVal[0];
        }
        if (typeof pVal === "object") {
            return pVal.id || pVal.resId;
        }
        return pVal;
    }

    /**
     * Detect the dynamic done quantity field name based on record fields.
     */
    getQtyFieldName(recordInstance) {
        if (!recordInstance || !recordInstance.data) return "quantity";
        if ("quantity" in recordInstance.data) return "quantity";
        if ("quantity_done" in recordInstance.data) return "quantity_done";
        if ("product_uom_qty" in recordInstance.data) return "product_uom_qty";
        return "quantity";
    }
}
