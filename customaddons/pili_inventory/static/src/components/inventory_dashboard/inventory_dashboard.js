/** @odoo-module **/

import {loadBundle} from "@web/core/assets";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";
import {Component, onWillStart, onWillUnmount, useEffect, useRef, useState} from "@odoo/owl";

export class InventoryCustomDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.stockChartRef = useRef("stockChart");
        this.orderChartRef = useRef("orderChart");
        this.charts = {};
        this.state = useState({
            loading: true,
            data: null,
            selectedWarehouseId: "",
            createPanelOpen: false,
            assignPanel: {
                open: false,
                productId: null,
                productName: "",
                availableQty: 0,
                shelfId: "",
                floorId: "",
                quantity: "1",
            },
            shelfNotice: {
                open: false,
                shelfId: null,
            },
            createForm: {
                warehouseId: "",
                createType: "shelf",
                shelfName: "",
                shelfId: "",
                floorCount: "1",
            },
            shelfViewer: {
                open: false,
                shelfId: null,
                selectedFloorId: "all",
                productQuery: "",
                skuQuery: "",
                selectedTemplateId: null,
                selectedVariantValues: [],
            },
            unassignedViewer: {
                open: false,
                query: "",
                skuQuery: "",
                selectedTemplateId: null,
                selectedVariantValues: [],
            },
            receivableTransferViewer: {
                open: false,
                selectedPickingId: null,
                productQuery: "",
                skuQuery: "",
                selectedTemplateId: null,
                selectedVariantValues: [],
            },
            pendingTransferViewer: {
                open: false,
                selectedPickingId: null,
                productQuery: "",
                skuQuery: "",
                selectedTemplateId: null,
                selectedVariantValues: [],
            },
            inventoryViewer: {
                open: false,
                query: "",
                skuQuery: "",
                selectedTemplateId: null,
                selectedVariantValues: [],
                countLines: {},
            },
            reorderViewer: {
                open: false,
                mode: "all",
                query: "",
                skuQuery: "",
                selectedTemplateId: null,
                ruleEdits: {},
                qtyEdits: {},
                selectedTemplateIds: [],
                selectedVariantIds: [],
                vendorSelections: {},
            },
        });

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            await this.loadDashboard();
        });

        useEffect(
            () => {
                this.renderCharts();
                return () => this.destroyCharts();
            },
            () => [this.state.loading, JSON.stringify(this.state.data?.charts || {})]
        );

        onWillUnmount(() => this.destroyCharts());
    }

    get selectedWarehouse() {
        return this.state.data?.selected_warehouse || null;
    }

    get summary() {
        return this.state.data?.summary || {};
    }

    get unassignedProductCount() {
        return this.selectedWarehouse?.unassigned_count || 0;
    }

    get hasUnassignedProducts() {
        return this.unassignedProductCount > 0;
    }

    get unassignedToggleButtonClass() {
        return this.hasUnassignedProducts ? "btn btn-warning" : "btn btn-light border";
    }

    get hasSupplierWarehouse() {
        return Boolean(this.selectedWarehouse?.supplied_by?.length);
    }

    get showPendingTransferCard() {
        return !this.hasSupplierWarehouse;
    }

    get supplyCardLabel() {
        return this.hasSupplierWarehouse
            ? "Hàng được chuyển đến từ kho gốc"
            : "Kho tự cấp hàng";
    }

    get supplyCardNote() {
        return this.hasSupplierWarehouse
            ? "Warehouse này nhận hàng từ kho cấp theo cấu hình resupply"
            : "Warehouse này không nhận hàng từ kho gốc khác";
    }

    get unassignedProducts() {
        return this.selectedWarehouse?.unassigned_products || [];
    }

    get filteredUnassignedProducts() {
        const query = (this.state.unassignedViewer.query || "").trim().toLowerCase();
        if (!query) {
            return this.unassignedProducts;
        }
        return this.unassignedProducts.filter((product) => {
            return (product.name || "").toLowerCase().includes(query)
                || (product.skus || []).some((sku) => (sku.sku || "").toLowerCase().includes(query));
        });
    }

    get selectedUnassignedTemplate() {
        return this.filteredUnassignedProducts.find(
            (product) => product.row_id === this.state.unassignedViewer.selectedTemplateId
        ) || this.filteredUnassignedProducts[0] || null;
    }

    get filteredUnassignedSkus() {
        const template = this.selectedUnassignedTemplate;
        if (!template) {
            return [];
        }
        const query = (this.state.unassignedViewer.skuQuery || "").trim().toLowerCase();
        return (template.skus || []).filter((sku) => {
            const matchesQuery = !query || (
                (sku.name || "").toLowerCase().includes(query)
                || (sku.sku || "").toLowerCase().includes(query)
            );
            const matchesBadges = !this.state.unassignedViewer.selectedVariantValues.length
                || this.state.unassignedViewer.selectedVariantValues.every(
                    (value) => (sku.variant_values || []).includes(value)
                );
            return matchesQuery && matchesBadges;
        });
    }

    get unassignedSkuBadgeOptions() {
        return [...new Set((this.selectedUnassignedTemplate?.skus || []).flatMap((sku) => sku.variant_values || []))];
    }

    get pendingTransfers() {
        return this.selectedWarehouse?.pending_transfers || [];
    }

    get receivableTransfers() {
        return this.selectedWarehouse?.receivable_transfers || [];
    }

    get receivableTransferCount() {
        return this.selectedWarehouse?.receivable_transfer_count || 0;
    }

    get hasReceivableTransfers() {
        return this.receivableTransferCount > 0;
    }

    get receivableTransferButtonClass() {
        return this.hasReceivableTransfers ? "btn btn-warning" : "btn btn-light border";
    }

    get selectedReceivableTransfer() {
        return this.receivableTransfers.find(
            (picking) => String(picking.id) === String(this.state.receivableTransferViewer.selectedPickingId)
        ) || this.receivableTransfers[0] || null;
    }

    get filteredReceivableProducts() {
        const products = this.selectedReceivableTransfer?.products || [];
        const query = (this.state.receivableTransferViewer.productQuery || "").trim().toLowerCase();
        if (!query) {
            return products;
        }
        return products.filter((product) => {
            return (product.name || "").toLowerCase().includes(query)
                || (product.skus || []).some((sku) => (sku.sku || "").toLowerCase().includes(query));
        });
    }

    get selectedReceivableTemplate() {
        return this.filteredReceivableProducts.find(
            (product) => product.row_id === this.state.receivableTransferViewer.selectedTemplateId
        ) || this.filteredReceivableProducts[0] || null;
    }

    get filteredReceivableSkus() {
        const template = this.selectedReceivableTemplate;
        if (!template) {
            return [];
        }
        const query = (this.state.receivableTransferViewer.skuQuery || "").trim().toLowerCase();
        return (template.skus || []).filter((sku) => {
            const matchesQuery = !query || (
                (sku.name || "").toLowerCase().includes(query)
                || (sku.sku || "").toLowerCase().includes(query)
            );
            const matchesBadges = !this.state.receivableTransferViewer.selectedVariantValues.length
                || this.state.receivableTransferViewer.selectedVariantValues.every(
                    (value) => (sku.variant_values || []).includes(value)
                );
            return matchesQuery && matchesBadges;
        });
    }

    get receivableSkuBadgeOptions() {
        return [...new Set((this.selectedReceivableTemplate?.skus || []).flatMap((sku) => sku.variant_values || []))];
    }

    get pendingTransferCount() {
        return this.selectedWarehouse?.pending_transfer_count || 0;
    }

    get selectedPendingTransfer() {
        return this.pendingTransfers.find(
            (picking) => String(picking.id) === String(this.state.pendingTransferViewer.selectedPickingId)
        ) || this.pendingTransfers[0] || null;
    }

    get filteredPendingProducts() {
        const products = this.selectedPendingTransfer?.products || [];
        const query = (this.state.pendingTransferViewer.productQuery || "").trim().toLowerCase();
        if (!query) {
            return products;
        }
        return products.filter((product) => {
            return (product.name || "").toLowerCase().includes(query)
                || (product.skus || []).some((sku) => (sku.sku || "").toLowerCase().includes(query));
        });
    }

    get selectedPendingTemplate() {
        return this.filteredPendingProducts.find(
            (product) => product.row_id === this.state.pendingTransferViewer.selectedTemplateId
        ) || this.filteredPendingProducts[0] || null;
    }

    get filteredPendingSkus() {
        const template = this.selectedPendingTemplate;
        if (!template) {
            return [];
        }
        const query = (this.state.pendingTransferViewer.skuQuery || "").trim().toLowerCase();
        return (template.skus || []).filter((sku) => {
            const matchesQuery = !query || (
                (sku.name || "").toLowerCase().includes(query)
                || (sku.sku || "").toLowerCase().includes(query)
            );
            const matchesBadges = !this.state.pendingTransferViewer.selectedVariantValues.length
                || this.state.pendingTransferViewer.selectedVariantValues.every(
                    (value) => (sku.variant_values || []).includes(value)
                );
            return matchesQuery && matchesBadges;
        });
    }

    get pendingSkuBadgeOptions() {
        return [...new Set((this.selectedPendingTemplate?.skus || []).flatMap((sku) => sku.variant_values || []))];
    }

    get inventoryCountProducts() {
        return this.selectedWarehouse?.inventory_count_products || [];
    }

    get inventoryCountProductCount() {
        return this.selectedWarehouse?.inventory_count_product_count || 0;
    }

    get filteredInventoryProducts() {
        const query = (this.state.inventoryViewer.query || "").trim().toLowerCase();
        if (!query) {
            return this.inventoryCountProducts;
        }
        return this.inventoryCountProducts.filter((product) => {
            return (product.name || "").toLowerCase().includes(query)
                || (product.skus || []).some((sku) => (sku.sku || "").toLowerCase().includes(query));
        });
    }

    get selectedInventoryTemplate() {
        return this.filteredInventoryProducts.find(
            (product) => product.row_id === this.state.inventoryViewer.selectedTemplateId
        ) || this.filteredInventoryProducts[0] || null;
    }

    get filteredInventorySkus() {
        const template = this.selectedInventoryTemplate;
        if (!template) {
            return [];
        }
        const query = (this.state.inventoryViewer.skuQuery || "").trim().toLowerCase();
        return (template.skus || []).filter((sku) => {
            const matchesQuery = !query || (
                (sku.name || "").toLowerCase().includes(query)
                || (sku.sku || "").toLowerCase().includes(query)
            );
            const matchesBadges = !this.state.inventoryViewer.selectedVariantValues.length
                || this.state.inventoryViewer.selectedVariantValues.every(
                    (value) => (sku.variant_values || []).includes(value)
                );
            return matchesQuery && matchesBadges;
        });
    }

    get inventorySkuBadgeOptions() {
        return [...new Set((this.selectedInventoryTemplate?.skus || []).flatMap((sku) => sku.variant_values || []))];
    }

    get reorderRuleProducts() {
        return this.selectedWarehouse?.reorder_rule_products || [];
    }

    get replenishmentProducts() {
        return this.selectedWarehouse?.replenishment_products || [];
    }

    get replenishmentProductCount() {
        return this.selectedWarehouse?.replenishment_product_count || 0;
    }

    get activeReorderProducts() {
        return this.state.reorderViewer.mode === "replenish"
            ? this.replenishmentProducts
            : this.reorderRuleProducts;
    }

    get reorderRuleProductCount() {
        return this.selectedWarehouse?.reorder_rule_product_count || 0;
    }

    get filteredReorderProducts() {
        const query = (this.state.reorderViewer.query || "").trim().toLowerCase();
        if (!query) {
            return this.activeReorderProducts;
        }
        return this.activeReorderProducts.filter((product) => {
            return (product.name || "").toLowerCase().includes(query)
                || (product.variants || []).some((variant) => {
                    return (variant.name || "").toLowerCase().includes(query)
                        || (variant.sku || "").toLowerCase().includes(query);
                });
        });
    }

    get selectedReorderProduct() {
        return this.filteredReorderProducts.find(
            (product) => product.row_id === this.state.reorderViewer.selectedTemplateId
        ) || this.filteredReorderProducts[0] || null;
    }

    get filteredReorderVariants() {
        const product = this.selectedReorderProduct;
        if (!product) {
            return [];
        }
        const query = (this.state.reorderViewer.skuQuery || "").trim().toLowerCase();
        if (!query) {
            return product.variants || [];
        }
        return (product.variants || []).filter((variant) => {
            return (variant.name || "").toLowerCase().includes(query)
                || (variant.sku || "").toLowerCase().includes(query);
        });
    }

    get reorderViewerTitle() {
        return this.state.reorderViewer.mode === "replenish"
            ? `Sản phẩm cần nhập hàng cho ${this.selectedWarehouse?.name || ""}`
            : `Thiết lập reorder rule cho ${this.selectedWarehouse?.name || ""}`;
    }

    get reorderViewerCountLabel() {
        return this.state.reorderViewer.mode === "replenish"
            ? `${this.replenishmentProductCount} sản phẩm cần nhập`
            : `${this.reorderRuleProductCount} sản phẩm trong kho`;
    }

    get selectedReplenishVariants() {
        if (this.state.reorderViewer.mode !== "replenish") {
            return [];
        }
        const selectedIds = new Set(this.state.reorderViewer.selectedVariantIds || []);
        return this.activeReorderProducts.flatMap((product) => product.variants || []).filter(
            (variant) => selectedIds.has(variant.product_id)
        );
    }

    get selectedReplenishSummary() {
        const variants = this.selectedReplenishVariants;
        return {
            variantCount: variants.length,
            totalQty: variants.reduce((sum, variant) => sum + this.getEnteredReplenishQty(variant), 0),
        };
    }

    getReorderMinValue(variant) {
        return this.state.reorderViewer.ruleEdits?.[variant.product_id]?.min
            ?? String(variant.current_min || variant.recommended_min || 0);
    }

    getReorderMaxValue(variant) {
        return this.state.reorderViewer.ruleEdits?.[variant.product_id]?.max
            ?? String(variant.current_max || variant.recommended_max || 0);
    }

    getRequiredReplenishQty(variant) {
        if (this.state.reorderViewer.mode === "replenish") {
            return Math.max(Number.parseFloat(variant.replenish_qty || 0) || 0, 0);
        }
        const minQty = Number.parseFloat(this.getReorderMinValue(variant) || 0);
        const maxQty = Number.parseFloat(this.getReorderMaxValue(variant) || 0);
        const effectiveMin = Number.isNaN(minQty) ? 0 : Math.max(minQty, 0);
        const effectiveMaxBase = Number.isNaN(maxQty) ? 0 : Math.max(maxQty, 0);
        const effectiveMax = effectiveMaxBase >= effectiveMin ? effectiveMaxBase : effectiveMin;
        if (variant.on_hand >= effectiveMin) {
            return 0;
        }
        return Math.max(effectiveMax - variant.on_hand, 0);
    }

    getEnteredReplenishQty(variant) {
        const qtyValue = this.state.reorderViewer.qtyEdits?.[variant.product_id];
        if (qtyValue !== undefined) {
            const parsedQty = Number.parseFloat(qtyValue || 0);
            return Number.isNaN(parsedQty) ? 0 : Math.max(parsedQty, 0);
        }
        return this.getRequiredReplenishQty(variant);
    }

    getReplenishmentStatusLabel(variant) {
        const qty = this.getRequiredReplenishQty(variant);
        return qty > 0 ? this.formatNumber(qty) : "Đủ tồn";
    }

    get viewedShelf() {
        return this.selectedWarehouse?.shelves?.find((shelf) => shelf.id === this.state.shelfViewer.shelfId) || null;
    }

    get selectedFloor() {
        if (!this.viewedShelf || this.state.shelfViewer.selectedFloorId === "all") {
            return null;
        }
        return this.viewedShelf.floors.find(
            (floor) => String(floor.id) === String(this.state.shelfViewer.selectedFloorId)
        ) || null;
    }

    get filteredShelfProducts() {
        const source = this.selectedFloor || this.viewedShelf;
        if (!source) {
            return [];
        }
        const query = (this.state.shelfViewer.productQuery || "").trim().toLowerCase();
        if (!query) {
            return source.products || [];
        }
        return (source.products || []).filter((product) => {
            return (
                (product.name || "").toLowerCase().includes(query)
                || (product.skus || []).some((sku) => (sku.sku || "").toLowerCase().includes(query))
            );
        });
    }

    get selectedTemplate() {
        return this.filteredShelfProducts.find(
            (product) => product.row_id === this.state.shelfViewer.selectedTemplateId
        ) || this.filteredShelfProducts[0] || null;
    }

    get filteredSkus() {
        const template = this.selectedTemplate;
        if (!template) {
            return [];
        }
        const query = (this.state.shelfViewer.skuQuery || "").trim().toLowerCase();
        return (template.skus || []).filter((sku) => {
            const matchesQuery = !query || (
                (sku.name || "").toLowerCase().includes(query)
                || (sku.sku || "").toLowerCase().includes(query)
            );
            const matchesBadges = !this.state.shelfViewer.selectedVariantValues.length || this.state.shelfViewer.selectedVariantValues.every(
                (value) => (sku.variant_values || []).includes(value)
            );
            return matchesQuery && matchesBadges;
        });
    }

    get skuBadgeOptions() {
        return [...new Set((this.selectedTemplate?.skus || []).flatMap((sku) => sku.variant_values || []))];
    }

    async loadDashboard(warehouseId) {
        this.state.loading = true;
        try {
            const effectiveWarehouseId = warehouseId || this.state.selectedWarehouseId || false;
            this.state.data = await this.orm.call(
                "inventory.custom.dashboard",
                "get_dashboard_data",
                [effectiveWarehouseId || false]
            );
            this.state.selectedWarehouseId = String(this.state.data.selected_warehouse_id || "");
            this.state.createForm.warehouseId = this.state.selectedWarehouseId;
            this.syncCreateFormWithWarehouse();
            this.syncAssignFormWithWarehouse();
            this.syncShelfViewer();
            this.syncPendingTransferViewer();
            this.syncInventoryViewer();
            this.syncReorderViewer();
            if (!this.hasUnassignedProducts) {
                this.closeUnassignedViewer();
            }
            this.syncUnassignedViewer();
            if (!this.hasReceivableTransfers) {
                this.closeReceivableTransferViewer();
            } else {
                this.syncReceivableTransferViewer();
            }
            if (!this.hasReceivableTransfers) {
                this.closeReceivableTransferViewer();
            }
            if (!this.showPendingTransferCard) {
                this.closePendingTransferViewer();
            }
        } catch (error) {
            this.notification.add("Không thể tải dữ liệu dashboard kho.", {
                type: "danger",
            });
            throw error;
        } finally {
            this.state.loading = false;
        }
    }

    syncCreateFormWithWarehouse() {
        if (this.state.createForm.warehouseId !== this.state.selectedWarehouseId) {
            this.state.createForm.warehouseId = this.state.selectedWarehouseId;
        }
        const firstShelf = this.selectedWarehouse?.shelves?.[0];
        if (!this.state.createForm.shelfId || !this.selectedWarehouse?.shelves?.some((shelf) => String(shelf.id) === String(this.state.createForm.shelfId))) {
            this.state.createForm.shelfId = firstShelf ? String(firstShelf.id) : "";
        }
    }

    syncAssignFormWithWarehouse() {
        if (!this.state.assignPanel.open) {
            return;
        }
        const shelves = this.selectedWarehouse?.shelves || [];
        const selectedShelf = shelves.find(
            (shelf) => String(shelf.id) === String(this.state.assignPanel.shelfId)
        ) || shelves[0] || null;
        this.state.assignPanel.shelfId = selectedShelf ? String(selectedShelf.id) : "";
        const floors = selectedShelf?.floors || [];
        if (!floors.length) {
            this.state.assignPanel.floorId = "";
            return;
        }
        const selectedFloor = floors.find(
            (floor) => String(floor.id) === String(this.state.assignPanel.floorId)
        ) || floors[0];
        this.state.assignPanel.floorId = selectedFloor ? String(selectedFloor.id) : "";
    }

    syncShelfViewer() {
        if (!this.state.shelfViewer.open) {
            return;
        }
        const currentShelf = this.selectedWarehouse?.shelves?.find((shelf) => shelf.id === this.state.shelfViewer.shelfId);
        if (!currentShelf) {
            this.closeShelfViewer();
            return;
        }
        if (
            this.state.shelfViewer.selectedFloorId !== "all"
            && !currentShelf.floors.some((floor) => String(floor.id) === String(this.state.shelfViewer.selectedFloorId))
        ) {
            this.state.shelfViewer.selectedFloorId = "all";
        }
        if (!this.state.shelfViewer.selectedTemplateId && currentShelf.products.length) {
            this.state.shelfViewer.selectedTemplateId = currentShelf.products[0].row_id;
        }
    }

    syncPendingTransferViewer() {
        if (!this.state.pendingTransferViewer.open) {
            return;
        }
        const picking = this.selectedPendingTransfer;
        if (!picking) {
            this.closePendingTransferViewer();
            return;
        }
        this.state.pendingTransferViewer.selectedPickingId = picking.id;
        if (
            this.state.pendingTransferViewer.selectedTemplateId
            && !picking.products.some((product) => product.row_id === this.state.pendingTransferViewer.selectedTemplateId)
        ) {
            this.state.pendingTransferViewer.selectedTemplateId = null;
        }
        if (!this.state.pendingTransferViewer.selectedTemplateId && picking.products.length) {
            this.state.pendingTransferViewer.selectedTemplateId = picking.products[0].row_id;
        }
    }

    syncUnassignedViewer() {
        if (!this.state.unassignedViewer.open) {
            return;
        }
        if (
            this.state.unassignedViewer.selectedTemplateId
            && !this.unassignedProducts.some((product) => product.row_id === this.state.unassignedViewer.selectedTemplateId)
        ) {
            this.state.unassignedViewer.selectedTemplateId = null;
        }
        if (!this.state.unassignedViewer.selectedTemplateId && this.unassignedProducts.length) {
            this.state.unassignedViewer.selectedTemplateId = this.unassignedProducts[0].row_id;
        }
    }

    syncReceivableTransferViewer() {
        if (!this.state.receivableTransferViewer.open) {
            return;
        }
        const picking = this.selectedReceivableTransfer;
        if (!picking) {
            this.closeReceivableTransferViewer();
            return;
        }
        this.state.receivableTransferViewer.selectedPickingId = picking.id;
        if (
            this.state.receivableTransferViewer.selectedTemplateId
            && !picking.products.some((product) => product.row_id === this.state.receivableTransferViewer.selectedTemplateId)
        ) {
            this.state.receivableTransferViewer.selectedTemplateId = null;
        }
        if (!this.state.receivableTransferViewer.selectedTemplateId && picking.products.length) {
            this.state.receivableTransferViewer.selectedTemplateId = picking.products[0].row_id;
        }
    }

    syncInventoryViewer() {
        if (!this.state.inventoryViewer.open) {
            return;
        }
        if (
            this.state.inventoryViewer.selectedTemplateId
            && !this.inventoryCountProducts.some((product) => product.row_id === this.state.inventoryViewer.selectedTemplateId)
        ) {
            this.state.inventoryViewer.selectedTemplateId = null;
        }
        if (!this.state.inventoryViewer.selectedTemplateId && this.inventoryCountProducts.length) {
            this.state.inventoryViewer.selectedTemplateId = this.inventoryCountProducts[0].row_id;
        }
        const nextCountLines = {};
        for (const product of this.inventoryCountProducts) {
            for (const sku of product.skus || []) {
                const existingValue = this.state.inventoryViewer.countLines[sku.product_id];
                nextCountLines[sku.product_id] = existingValue ?? String(sku.counted_qty ?? sku.qty ?? 0);
            }
        }
        this.state.inventoryViewer.countLines = nextCountLines;
    }

    syncReorderViewer() {
        if (!this.state.reorderViewer.open) {
            return;
        }
        if (
            this.state.reorderViewer.selectedTemplateId
            && !this.activeReorderProducts.some((product) => product.row_id === this.state.reorderViewer.selectedTemplateId)
        ) {
            this.state.reorderViewer.selectedTemplateId = null;
        }
        if (!this.state.reorderViewer.selectedTemplateId && this.activeReorderProducts.length) {
            this.state.reorderViewer.selectedTemplateId = this.activeReorderProducts[0].row_id;
        }
        const ruleEdits = {};
        const qtyEdits = {};
        const vendorSelections = {};
        for (const product of this.activeReorderProducts) {
            for (const variant of product.variants || []) {
                const currentRuleEdit = this.state.reorderViewer.ruleEdits?.[variant.product_id] || {};
                ruleEdits[variant.product_id] = {
                    min: currentRuleEdit.min ?? String(variant.current_min || variant.recommended_min || 0),
                    max: currentRuleEdit.max ?? String(variant.current_max || variant.recommended_max || 0),
                };
                const currentQtyEdit = this.state.reorderViewer.qtyEdits?.[variant.product_id];
                qtyEdits[variant.product_id] = currentQtyEdit !== undefined
                    ? currentQtyEdit
                    : String(variant.replenish_qty || 0);
                const currentValue = this.state.reorderViewer.vendorSelections?.[variant.product_id];
                vendorSelections[variant.product_id] = currentValue || String(variant.default_vendor_id || "");
            }
        }
        this.state.reorderViewer.ruleEdits = ruleEdits;
        this.state.reorderViewer.qtyEdits = qtyEdits;
        const availableTemplateIds = new Set(this.activeReorderProducts.map((product) => product.row_id));
        const availableVariantIds = new Set(
            this.activeReorderProducts.flatMap((product) => (product.variants || []).map((variant) => variant.product_id))
        );
        this.state.reorderViewer.selectedTemplateIds = (this.state.reorderViewer.selectedTemplateIds || []).filter(
            (rowId) => availableTemplateIds.has(rowId)
        );
        this.state.reorderViewer.selectedVariantIds = (this.state.reorderViewer.selectedVariantIds || []).filter(
            (productId) => availableVariantIds.has(productId)
        );
        this.state.reorderViewer.vendorSelections = vendorSelections;
    }

    async onRefresh() {
        await this.loadDashboard(this.state.selectedWarehouseId);
        this.notification.add("Dashboard kho đã được làm mới.", {
            type: "success",
        });
    }

    async onWarehouseChange(ev) {
        this.state.selectedWarehouseId = ev.target.value;
        this.state.createForm.warehouseId = ev.target.value;
        this.state.shelfNotice.open = false;
        this.state.shelfNotice.shelfId = null;
        this.closeShelfViewer();
        this.closeUnassignedViewer();
        this.closeReceivableTransferViewer();
        this.closePendingTransferViewer();
        this.closeInventoryViewer();
        this.closeReorderViewer();
        this.closeAssignPanel();
        await this.loadDashboard(ev.target.value);
    }

    openInventory() {
        this.state.inventoryViewer.open = true;
        this.state.inventoryViewer.query = "";
        this.state.inventoryViewer.skuQuery = "";
        this.state.inventoryViewer.selectedVariantValues = [];
        this.state.inventoryViewer.selectedTemplateId = this.inventoryCountProducts[0]?.row_id || null;
        const countLines = {};
        for (const product of this.inventoryCountProducts) {
            for (const sku of product.skus || []) {
                countLines[sku.product_id] = String(sku.counted_qty ?? sku.qty ?? 0);
            }
        }
        this.state.inventoryViewer.countLines = countLines;
    }

    closeInventoryViewer() {
        this.state.inventoryViewer.open = false;
        this.state.inventoryViewer.query = "";
        this.state.inventoryViewer.skuQuery = "";
        this.state.inventoryViewer.selectedTemplateId = null;
        this.state.inventoryViewer.selectedVariantValues = [];
        this.state.inventoryViewer.countLines = {};
    }

    openReorderViewer(mode = "all") {
        this.state.reorderViewer.open = true;
        this.state.reorderViewer.mode = mode;
        this.state.reorderViewer.query = "";
        this.state.reorderViewer.skuQuery = "";
        this.state.reorderViewer.selectedTemplateId = this.activeReorderProducts[0]?.row_id || null;
        this.syncReorderViewer();
    }

    closeReorderViewer() {
        this.state.reorderViewer.open = false;
        this.state.reorderViewer.mode = "all";
        this.state.reorderViewer.query = "";
        this.state.reorderViewer.skuQuery = "";
        this.state.reorderViewer.selectedTemplateId = null;
        this.state.reorderViewer.ruleEdits = {};
        this.state.reorderViewer.qtyEdits = {};
        this.state.reorderViewer.selectedTemplateIds = [];
        this.state.reorderViewer.selectedVariantIds = [];
        this.state.reorderViewer.vendorSelections = {};
    }

    openLowStockReorderViewer() {
        this.openReorderViewer("replenish");
    }

    updateReorderProductQuery(ev) {
        this.state.reorderViewer.query = ev.target.value;
        this.state.reorderViewer.selectedTemplateId = this.filteredReorderProducts[0]?.row_id || null;
    }

    updateReorderSkuQuery(ev) {
        this.state.reorderViewer.skuQuery = ev.target.value;
    }

    selectReorderProduct(rowId) {
        this.state.reorderViewer.selectedTemplateId = this.state.reorderViewer.selectedTemplateId === rowId
            ? null
            : rowId;
        this.state.reorderViewer.skuQuery = "";
    }

    isSelectedReorderProduct(templateId) {
        return this.state.reorderViewer.selectedTemplateId === templateId;
    }

    updateReorderMin(productId, ev) {
        const current = this.state.reorderViewer.ruleEdits[productId] || {min: "0", max: "0"};
        this.state.reorderViewer.ruleEdits[productId] = {
            ...current,
            min: ev.target.value,
        };
    }

    updateReorderMax(productId, ev) {
        const current = this.state.reorderViewer.ruleEdits[productId] || {min: "0", max: "0"};
        this.state.reorderViewer.ruleEdits[productId] = {
            ...current,
            max: ev.target.value,
        };
    }

    updateReplenishmentQty(productId, ev) {
        this.state.reorderViewer.qtyEdits[productId] = ev.target.value;
    }

    toggleReorderProductSelection(rowId) {
        const selectedIds = this.state.reorderViewer.selectedTemplateIds;
        const index = selectedIds.indexOf(rowId);
        if (index >= 0) {
            selectedIds.splice(index, 1);
        } else {
            selectedIds.push(rowId);
        }
        const product = this.activeReorderProducts.find((item) => item.row_id === rowId);
        const variantIds = (product?.variants || []).map((variant) => variant.product_id);
        const selectedVariantIds = this.state.reorderViewer.selectedVariantIds;
        if (index >= 0) {
            this.state.reorderViewer.selectedVariantIds = selectedVariantIds.filter((id) => !variantIds.includes(id));
        } else {
            for (const variantId of variantIds) {
                if (!selectedVariantIds.includes(variantId)) {
                    selectedVariantIds.push(variantId);
                }
            }
        }
    }

    toggleReorderVariantSelection(productId) {
        const selectedIds = this.state.reorderViewer.selectedVariantIds;
        const index = selectedIds.indexOf(productId);
        if (index >= 0) {
            selectedIds.splice(index, 1);
        } else {
            selectedIds.push(productId);
        }
    }

    isSelectedReorderProductRow(rowId) {
        return (this.state.reorderViewer.selectedTemplateIds || []).includes(rowId);
    }

    isSelectedReorderVariant(productId) {
        return (this.state.reorderViewer.selectedVariantIds || []).includes(productId);
    }

    updateReorderVendor(productId, ev) {
        this.state.reorderViewer.vendorSelections[productId] = ev.target.value;
    }

    getReorderVendorId(variant) {
        return this.state.reorderViewer.vendorSelections?.[variant.product_id] || String(variant.default_vendor_id || "");
    }

    canCreatePurchaseReplenishment(variant) {
        return Boolean(this.getReorderVendorId(variant)) && this.getEnteredReplenishQty(variant) > 0;
    }

    async createReplenishment(variant, openDocument = true) {
        if (!this.selectedWarehouse?.id) {
            return;
        }
        const plannedQty = this.getEnteredReplenishQty(variant);
        if (plannedQty <= 0) {
            this.notification.add("SKU này đang đủ tồn, không cần phê duyệt nhập thêm.", {
                type: "warning",
            });
            return;
        }
        if (variant.replenishment_mode === "purchase" && !this.getReorderVendorId(variant)) {
            this.notification.add("Vui lòng chọn nhà cung cấp trước khi phê duyệt.", {
                type: "danger",
            });
            return;
        }
        const values = {
            product_id: variant.product_id,
            quantity: plannedQty,
            location_name: variant.location_name,
        };
        if (variant.replenishment_mode === "purchase") {
            values.vendor_id = parseInt(this.getReorderVendorId(variant) || 0, 10);
        }
        const result = await this.orm.call(
            "inventory.custom.dashboard",
            "action_create_replenishment",
            [this.selectedWarehouse.id, values]
        );
        await this.loadDashboard(String(result.warehouse_id));
        this.state.reorderViewer.open = true;
        this.state.reorderViewer.mode = "replenish";
        this.syncReorderViewer();
        this.notification.add(
            result.document_type === "transfer"
                ? `Đã tạo phiếu điều chuyển ${result.document_name} cho ${result.product_name}.`
                : `Đã tạo RFQ ${result.document_name} cho ${result.product_name}.`,
            {type: "success"}
        );
        if (openDocument && result.action) {
            this.action.doAction(result.action);
        }
    }

    async quickApproveSelectedReplenishments() {
        const variants = this.selectedReplenishVariants.filter((variant) => this.getEnteredReplenishQty(variant) > 0);
        if (!variants.length) {
            this.notification.add("Chưa có SKU nào được chọn để phê duyệt nhanh.", {
                type: "warning",
            });
            return;
        }
        const totalQty = variants.reduce((sum, variant) => sum + this.getEnteredReplenishQty(variant), 0);
        const isConfirmed = window.confirm(
            `Bạn có chắc chắn phê duyệt ${variants.length} SKU với tổng số lượng ${this.formatNumber(totalQty)}?`
        );
        if (!isConfirmed) {
            return;
        }
        for (const variant of variants) {
            await this.createReplenishment(variant, false);
        }
        await this.loadDashboard(String(this.selectedWarehouse.id));
        this.openReorderViewer("replenish");
        this.notification.add(`Đã phê duyệt nhanh ${variants.length} SKU.`, {
            type: "success",
        });
    }

    async applyReorderRules() {
        if (!this.selectedWarehouse?.id) {
            return;
        }
        const lines = [];
        for (const product of this.reorderRuleProducts) {
            for (const variant of product.variants || []) {
                lines.push({
                    product_id: variant.product_id,
                    min_qty: Number.parseFloat(this.getReorderMinValue(variant) || 0),
                    max_qty: Number.parseFloat(this.getReorderMaxValue(variant) || 0),
                });
            }
        }
        const result = await this.orm.call(
            "inventory.custom.dashboard",
            "action_apply_reorder_rules",
            [this.selectedWarehouse.id, lines]
        );
        await this.loadDashboard(String(result.warehouse_id));
        this.openReorderViewer("all");
        this.notification.add(`Đã áp dụng ${result.updated_count} reorder rule ở chế độ hỏi duyệt.`, {
            type: "success",
        });
    }

    updateInventoryProductQuery(ev) {
        this.state.inventoryViewer.query = ev.target.value;
        this.state.inventoryViewer.selectedTemplateId = this.filteredInventoryProducts[0]?.row_id || null;
        this.state.inventoryViewer.selectedVariantValues = [];
    }

    updateInventorySkuQuery(ev) {
        this.state.inventoryViewer.skuQuery = ev.target.value;
    }

    selectInventoryTemplate(rowId) {
        this.state.inventoryViewer.selectedTemplateId = this.state.inventoryViewer.selectedTemplateId === rowId
            ? null
            : rowId;
        this.state.inventoryViewer.skuQuery = "";
        this.state.inventoryViewer.selectedVariantValues = [];
    }

    toggleInventorySkuBadgeFilter(value) {
        const selectedValues = this.state.inventoryViewer.selectedVariantValues;
        const index = selectedValues.indexOf(value);
        if (index >= 0) {
            selectedValues.splice(index, 1);
        } else {
            selectedValues.push(value);
        }
    }

    updateInventoryCountedQty(productId, ev) {
        this.state.inventoryViewer.countLines[productId] = ev.target.value;
    }

    getInventoryCountedQty(productId, fallbackQty = 0) {
        return this.state.inventoryViewer.countLines[productId] ?? String(fallbackQty);
    }

    isSelectedInventoryTemplate(templateId) {
        return this.state.inventoryViewer.selectedTemplateId === templateId;
    }

    isSelectedInventorySkuBadge(value) {
        return this.state.inventoryViewer.selectedVariantValues.includes(value);
    }

    openUnassignedViewer() {
        if (!this.hasUnassignedProducts) {
            this.notification.add("Warehouse này hiện không có sản phẩm chưa vào kệ.", {
                type: "success",
            });
            return;
        }
        this.state.unassignedViewer.open = true;
        this.state.unassignedViewer.query = "";
        this.state.unassignedViewer.skuQuery = "";
        this.state.unassignedViewer.selectedTemplateId = this.unassignedProducts[0]?.row_id || null;
        this.state.unassignedViewer.selectedVariantValues = [];
    }

    closeUnassignedViewer() {
        this.state.unassignedViewer.open = false;
        this.state.unassignedViewer.query = "";
        this.state.unassignedViewer.skuQuery = "";
        this.state.unassignedViewer.selectedTemplateId = null;
        this.state.unassignedViewer.selectedVariantValues = [];
    }

    updateUnassignedQuery(ev) {
        this.state.unassignedViewer.query = ev.target.value;
        this.state.unassignedViewer.selectedTemplateId = this.filteredUnassignedProducts[0]?.row_id || null;
        this.state.unassignedViewer.selectedVariantValues = [];
    }

    openReceivableTransferViewer() {
        if (!this.hasReceivableTransfers) {
            this.notification.add("Kho này hiện chưa có phiếu cần nhận hàng.", {
                type: "success",
            });
            return;
        }
        this.state.receivableTransferViewer.open = true;
        this.state.receivableTransferViewer.selectedPickingId = this.receivableTransfers[0].id;
        this.state.receivableTransferViewer.productQuery = "";
        this.state.receivableTransferViewer.skuQuery = "";
        this.state.receivableTransferViewer.selectedTemplateId = this.receivableTransfers[0].products[0]?.row_id || null;
        this.state.receivableTransferViewer.selectedVariantValues = [];
    }

    closeReceivableTransferViewer() {
        this.state.receivableTransferViewer.open = false;
        this.state.receivableTransferViewer.selectedPickingId = null;
        this.state.receivableTransferViewer.productQuery = "";
        this.state.receivableTransferViewer.skuQuery = "";
        this.state.receivableTransferViewer.selectedTemplateId = null;
        this.state.receivableTransferViewer.selectedVariantValues = [];
    }

    selectReceivableTransfer(pickingId) {
        this.state.receivableTransferViewer.selectedPickingId = pickingId;
        this.state.receivableTransferViewer.productQuery = "";
        this.state.receivableTransferViewer.skuQuery = "";
        this.state.receivableTransferViewer.selectedVariantValues = [];
        this.state.receivableTransferViewer.selectedTemplateId = this.selectedReceivableTransfer?.products?.[0]?.row_id || null;
    }

    updateReceivableProductQuery(ev) {
        this.state.receivableTransferViewer.productQuery = ev.target.value;
        this.state.receivableTransferViewer.selectedTemplateId = this.filteredReceivableProducts[0]?.row_id || null;
        this.state.receivableTransferViewer.selectedVariantValues = [];
    }

    updateReceivableSkuQuery(ev) {
        this.state.receivableTransferViewer.skuQuery = ev.target.value;
    }

    selectReceivableTemplate(rowId) {
        this.state.receivableTransferViewer.selectedTemplateId = this.state.receivableTransferViewer.selectedTemplateId === rowId
            ? null
            : rowId;
        this.state.receivableTransferViewer.skuQuery = "";
        this.state.receivableTransferViewer.selectedVariantValues = [];
    }

    toggleReceivableSkuBadgeFilter(value) {
        const selectedValues = this.state.receivableTransferViewer.selectedVariantValues;
        const index = selectedValues.indexOf(value);
        if (index >= 0) {
            selectedValues.splice(index, 1);
        } else {
            selectedValues.push(value);
        }
    }

    async receiveTransfer(pickingId) {
        const result = await this.orm.call(
            "inventory.custom.dashboard",
            "action_receive_transfer_to_warehouse",
            [parseInt(this.state.selectedWarehouseId || 0, 10), parseInt(pickingId || 0, 10)]
        );
        await this.loadDashboard(String(result.warehouse_id));
        this.notification.add(`Đã nhận hàng cho phiếu ${result.picking_name}.`, {
            type: "success",
        });
    }

    async applyInventoryCounts() {
        if (!this.selectedWarehouse?.id) {
            return;
        }
        const countLines = [];
        for (const product of this.inventoryCountProducts) {
            for (const sku of product.skus || []) {
                const rawValue = this.state.inventoryViewer.countLines[sku.product_id];
                const countedQty = Number.parseFloat(rawValue ?? sku.qty ?? 0);
                if (Number.isNaN(countedQty)) {
                    continue;
                }
                countLines.push({
                    product_id: sku.product_id,
                    counted_qty: countedQty,
                });
            }
        }
        const result = await this.orm.call(
            "inventory.custom.dashboard",
            "action_apply_inventory_counts",
            [this.selectedWarehouse.id, countLines]
        );
        await this.loadDashboard(String(result.warehouse_id));
        this.state.inventoryViewer.open = true;
        this.syncInventoryViewer();
        this.notification.add(`Đã áp dụng kiểm kê cho ${result.applied_count} SKU.`, {
            type: "success",
        });
    }

    async setDefaultReorderRules() {
        if (!this.selectedWarehouse?.id) {
            return;
        }
        const result = await this.orm.call(
            "inventory.custom.dashboard",
            "action_set_default_reorder_rules",
            [this.selectedWarehouse.id]
        );
        await this.loadDashboard(String(result.warehouse_id));
        this.state.reorderViewer.open = true;
        this.syncReorderViewer();
        this.notification.add(`Đã tạo ${result.created_count} reorder rule mặc định chưa có cấu hình.`, {
            type: "success",
        });
    }

    async applySalesReorderRules() {
        if (!this.selectedWarehouse?.id) {
            return;
        }
        const result = await this.orm.call(
            "inventory.custom.dashboard",
            "action_apply_sales_reorder_rules",
            [this.selectedWarehouse.id]
        );
        await this.loadDashboard(String(result.warehouse_id));
        this.state.reorderViewer.open = true;
        this.syncReorderViewer();
        this.notification.add(`Đã cập nhật ${result.updated_count} reorder rule theo doanh số 7/30 ngày.`, {
            type: "success",
        });
    }

    openPendingTransferViewer() {
        if (!this.showPendingTransferCard) {
            return;
        }
        if (!this.pendingTransfers.length) {
            this.notification.add("Warehouse này hiện không có phiếu điều chuyển nội bộ đang chờ.", {
                type: "success",
            });
            return;
        }
        this.state.pendingTransferViewer.open = true;
        this.state.pendingTransferViewer.selectedPickingId = this.pendingTransfers[0].id;
        this.state.pendingTransferViewer.productQuery = "";
        this.state.pendingTransferViewer.skuQuery = "";
        this.state.pendingTransferViewer.selectedTemplateId = this.pendingTransfers[0].products[0]?.row_id || null;
        this.state.pendingTransferViewer.selectedVariantValues = [];
    }

    closePendingTransferViewer() {
        this.state.pendingTransferViewer.open = false;
        this.state.pendingTransferViewer.selectedPickingId = null;
        this.state.pendingTransferViewer.productQuery = "";
        this.state.pendingTransferViewer.skuQuery = "";
        this.state.pendingTransferViewer.selectedTemplateId = null;
        this.state.pendingTransferViewer.selectedVariantValues = [];
    }

    selectPendingTransfer(pickingId) {
        this.state.pendingTransferViewer.selectedPickingId = pickingId;
        this.state.pendingTransferViewer.productQuery = "";
        this.state.pendingTransferViewer.skuQuery = "";
        this.state.pendingTransferViewer.selectedVariantValues = [];
        this.state.pendingTransferViewer.selectedTemplateId = this.selectedPendingTransfer?.products?.[0]?.row_id || null;
    }

    updatePendingProductQuery(ev) {
        this.state.pendingTransferViewer.productQuery = ev.target.value;
        this.state.pendingTransferViewer.selectedTemplateId = this.filteredPendingProducts[0]?.row_id || null;
        this.state.pendingTransferViewer.selectedVariantValues = [];
    }

    updatePendingSkuQuery(ev) {
        this.state.pendingTransferViewer.skuQuery = ev.target.value;
    }

    selectPendingTemplate(rowId) {
        this.state.pendingTransferViewer.selectedTemplateId = this.state.pendingTransferViewer.selectedTemplateId === rowId
            ? null
            : rowId;
        this.state.pendingTransferViewer.skuQuery = "";
        this.state.pendingTransferViewer.selectedVariantValues = [];
    }

    togglePendingSkuBadgeFilter(value) {
        const selectedValues = this.state.pendingTransferViewer.selectedVariantValues;
        const index = selectedValues.indexOf(value);
        if (index >= 0) {
            selectedValues.splice(index, 1);
        } else {
            selectedValues.push(value);
        }
    }

    toggleCreatePanel() {
        this.state.createPanelOpen = !this.state.createPanelOpen;
        this.syncCreateFormWithWarehouse();
    }

    updateCreateType(ev) {
        this.state.createForm.createType = ev.target.value;
    }

    updateCreateShelfName(ev) {
        this.state.createForm.shelfName = ev.target.value;
    }

    updateCreateShelf(ev) {
        this.state.createForm.shelfId = ev.target.value;
    }

    updateCreateFloorCount(ev) {
        this.state.createForm.floorCount = ev.target.value;
    }

    async createStorageUnit() {
        const values = {
            warehouse_id: parseInt(this.state.createForm.warehouseId || this.state.selectedWarehouseId, 10),
            create_type: this.state.createForm.createType,
            shelf_name: (this.state.createForm.shelfName || "").trim(),
            shelf_id: parseInt(this.state.createForm.shelfId || 0, 10),
            floor_count: parseInt(this.state.createForm.floorCount || 0, 10),
        };
        const result = await this.orm.call(
            "inventory.custom.dashboard",
            "action_create_storage_unit",
            [values]
        );
        await this.loadDashboard(String(result.warehouse_id));
        this.state.createForm.shelfName = "";
        this.state.createForm.floorCount = "1";
        this.state.createPanelOpen = false;
        this.notification.add(
            result.create_type === "floor"
                ? `Đã tạo ${result.created_names.join(", ")} cho kệ ${result.shelf_name}.`
                : `Đã tạo kệ ${result.created_names.join(", ")}.`,
            {type: "success"}
        );
    }

    openAssignPanel(product) {
        const firstShelf = this.selectedWarehouse?.shelves?.[0] || null;
        if (!firstShelf) {
            this.notification.add("Warehouse này chưa có kệ. Hãy tạo kệ trước khi đưa sản phẩm vào vị trí lưu trữ.", {
                type: "warning",
            });
            return;
        }
        const firstFloor = firstShelf?.floors?.[0] || null;
        this.state.assignPanel.open = true;
        this.state.assignPanel.productId = product.product_id;
        this.state.assignPanel.productName = product.name;
        this.state.assignPanel.availableQty = product.qty;
        this.state.assignPanel.shelfId = firstShelf ? String(firstShelf.id) : "";
        this.state.assignPanel.floorId = firstFloor ? String(firstFloor.id) : "";
        this.state.assignPanel.quantity = String(product.qty || 1);
        this.syncAssignFormWithWarehouse();
    }

    closeAssignPanel() {
        this.state.assignPanel.open = false;
        this.state.assignPanel.productId = null;
        this.state.assignPanel.productName = "";
        this.state.assignPanel.availableQty = 0;
        this.state.assignPanel.shelfId = "";
        this.state.assignPanel.floorId = "";
        this.state.assignPanel.quantity = "1";
    }

    updateAssignShelf(ev) {
        this.state.assignPanel.shelfId = ev.target.value;
        const selectedShelf = this.selectedWarehouse?.shelves?.find(
            (shelf) => String(shelf.id) === String(this.state.assignPanel.shelfId)
        );
        this.state.assignPanel.floorId = selectedShelf?.floors?.[0] ? String(selectedShelf.floors[0].id) : "";
    }

    updateAssignFloor(ev) {
        this.state.assignPanel.floorId = ev.target.value;
    }

    updateAssignQty(ev) {
        this.state.assignPanel.quantity = ev.target.value;
    }

    get assignShelfOptions() {
        return this.selectedWarehouse?.shelves || [];
    }

    get assignFloorOptions() {
        const selectedShelf = this.assignShelfOptions.find(
            (shelf) => String(shelf.id) === String(this.state.assignPanel.shelfId)
        );
        return selectedShelf?.floors || [];
    }

    async assignProductToStorage() {
        const result = await this.orm.call(
            "inventory.custom.dashboard",
            "action_assign_product_to_storage",
            [{
                warehouse_id: parseInt(this.state.selectedWarehouseId || 0, 10),
                product_id: parseInt(this.state.assignPanel.productId || 0, 10),
                shelf_id: parseInt(this.state.assignPanel.shelfId || 0, 10),
                floor_id: parseInt(this.state.assignPanel.floorId || 0, 10),
                quantity: parseFloat(this.state.assignPanel.quantity || 0),
            }]
        );
        await this.loadDashboard(String(result.warehouse_id));
        this.closeAssignPanel();
        this.notification.add(`Đã đưa ${result.qty} ${result.product_name} vào ${result.target_name}.`, {
            type: "success",
        });
    }

    openShelfViewer(shelfId) {
        const shelf = this.selectedWarehouse?.shelves?.find((item) => item.id === shelfId);
        if (!shelf) {
            return;
        }
        this.state.shelfViewer.open = true;
        this.state.shelfViewer.shelfId = shelf.id;
        this.state.shelfViewer.selectedFloorId = "all";
        this.state.shelfViewer.productQuery = "";
        this.state.shelfViewer.skuQuery = "";
        this.state.shelfViewer.selectedTemplateId = shelf.products[0]?.row_id || null;
        this.state.shelfViewer.selectedVariantValues = [];
        this.state.shelfNotice.open = false;
        this.state.shelfNotice.shelfId = null;
    }

    requestOpenShelf(shelfId) {
        this.state.shelfNotice.open = true;
        this.state.shelfNotice.shelfId = shelfId;
    }

    confirmOpenShelf() {
        if (this.state.shelfNotice.shelfId) {
            this.openShelfViewer(this.state.shelfNotice.shelfId);
        }
    }

    closeShelfNotice() {
        this.state.shelfNotice.open = false;
        this.state.shelfNotice.shelfId = null;
    }

    closeShelfViewer() {
        this.state.shelfViewer.open = false;
        this.state.shelfViewer.shelfId = null;
        this.state.shelfViewer.selectedFloorId = "all";
        this.state.shelfViewer.productQuery = "";
        this.state.shelfViewer.skuQuery = "";
        this.state.shelfViewer.selectedTemplateId = null;
        this.state.shelfViewer.selectedVariantValues = [];
    }

    updateFloorFilter(ev) {
        this.state.shelfViewer.selectedFloorId = ev.target.value;
        this.state.shelfViewer.selectedTemplateId = this.filteredShelfProducts[0]?.row_id || null;
        this.state.shelfViewer.skuQuery = "";
        this.state.shelfViewer.selectedVariantValues = [];
    }

    updateProductQuery(ev) {
        this.state.shelfViewer.productQuery = ev.target.value;
        this.state.shelfViewer.selectedTemplateId = this.filteredShelfProducts[0]?.row_id || null;
        this.state.shelfViewer.selectedVariantValues = [];
    }

    updateSkuQuery(ev) {
        this.state.shelfViewer.skuQuery = ev.target.value;
    }

    updateUnassignedSkuQuery(ev) {
        this.state.unassignedViewer.skuQuery = ev.target.value;
    }

    selectUnassignedTemplate(rowId) {
        this.state.unassignedViewer.selectedTemplateId = this.state.unassignedViewer.selectedTemplateId === rowId
            ? null
            : rowId;
        this.state.unassignedViewer.skuQuery = "";
        this.state.unassignedViewer.selectedVariantValues = [];
    }

    selectTemplate(rowId) {
        this.state.shelfViewer.selectedTemplateId = this.state.shelfViewer.selectedTemplateId === rowId
            ? null
            : rowId;
        this.state.shelfViewer.skuQuery = "";
        this.state.shelfViewer.selectedVariantValues = [];
    }

    toggleSkuBadgeFilter(value) {
        const selectedValues = this.state.shelfViewer.selectedVariantValues;
        const index = selectedValues.indexOf(value);
        if (index >= 0) {
            selectedValues.splice(index, 1);
        } else {
            selectedValues.push(value);
        }
    }

    get shelfNoticeRecord() {
        return this.selectedWarehouse?.shelves?.find((shelf) => shelf.id === this.state.shelfNotice.shelfId) || null;
    }

    isSelectedSkuBadge(value) {
        return this.state.shelfViewer.selectedVariantValues.includes(value);
    }

    isSelectedUnassignedTemplate(templateId) {
        return this.state.unassignedViewer.selectedTemplateId === templateId;
    }

    isSelectedUnassignedSkuBadge(value) {
        return this.state.unassignedViewer.selectedVariantValues.includes(value);
    }

    isSelectedPendingTemplate(templateId) {
        return this.state.pendingTransferViewer.selectedTemplateId === templateId;
    }

    isSelectedPendingSkuBadge(value) {
        return this.state.pendingTransferViewer.selectedVariantValues.includes(value);
    }

    isSelectedReceivableTemplate(templateId) {
        return this.state.receivableTransferViewer.selectedTemplateId === templateId;
    }

    isSelectedReceivableSkuBadge(value) {
        return this.state.receivableTransferViewer.selectedVariantValues.includes(value);
    }

    toggleUnassignedSkuBadgeFilter(value) {
        const selectedValues = this.state.unassignedViewer.selectedVariantValues;
        const index = selectedValues.indexOf(value);
        if (index >= 0) {
            selectedValues.splice(index, 1);
        } else {
            selectedValues.push(value);
        }
    }

    destroyCharts() {
        for (const chart of Object.values(this.charts)) {
            if (chart) {
                chart.destroy();
            }
        }
        this.charts = {};
    }

    renderCharts() {
        if (this.state.loading || !this.state.data?.charts || !window.Chart) {
            return;
        }

        this.destroyCharts();
        const ChartLib = window.Chart;
        const shelfStock = this.state.data.charts.shelf_stock;
        const shelfOrders = this.state.data.charts.shelf_orders;

        if (this.stockChartRef.el && shelfStock?.labels?.length) {
            this.charts.stock = new ChartLib(this.stockChartRef.el, {
                type: "bar",
                data: {
                    labels: shelfStock.labels,
                    datasets: [
                        {
                            label: "On Hand",
                            data: shelfStock.on_hand,
                            backgroundColor: "rgba(14, 116, 144, 0.82)",
                            borderRadius: 8,
                        },
                        {
                            label: "Sản phẩm",
                            data: shelfStock.products,
                            backgroundColor: "rgba(20, 184, 166, 0.78)",
                            borderRadius: 8,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {position: "bottom"},
                    },
                    scales: {
                        y: {beginAtZero: true},
                    },
                },
            });
        }

        if (this.orderChartRef.el && shelfOrders?.labels?.length) {
            this.charts.orders = new ChartLib(this.orderChartRef.el, {
                type: "line",
                data: {
                    labels: shelfOrders.labels,
                    datasets: [
                        {
                            label: "Lượt dịch chuyển",
                            data: shelfOrders.moves,
                            borderColor: "#0f4c81",
                            backgroundColor: "rgba(15, 76, 129, 0.12)",
                            tension: 0.35,
                            fill: true,
                        },
                        {
                            label: "Đang chờ xử lý",
                            data: shelfOrders.pending,
                            borderColor: "#f59e0b",
                            backgroundColor: "rgba(245, 158, 11, 0.10)",
                            tension: 0.35,
                            fill: true,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {position: "bottom"},
                    },
                    scales: {
                        y: {beginAtZero: true},
                    },
                },
            });
        }
    }

    async openTransferClick(ev) {
        const warehouseId = parseInt(ev.currentTarget.dataset.warehouseId || 0, 10);
        if (!warehouseId) {
            return;
        }
        await this.openTransferToWarehouse(warehouseId);
    }

    async openTransferToWarehouse(warehouseId) {
        const action = await this.orm.call(
            "inventory.custom.dashboard",
            "action_open_transfer_to_warehouse",
            [warehouseId]
        );
        if (action) {
            this.action.doAction(action);
        } else {
            this.notification.add("Warehouse này chưa cấu hình supply from warehouse khác.", {
                type: "warning",
            });
        }
    }

    formatNumber(value) {
        const number = typeof value === "number" ? value : 0;
        return new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 2}).format(number);
    }

    indentStyle(depth) {
        return `padding-left: ${12 + ((depth || 0) * 18)}px;`;
    }

    isSelectedTemplate(templateId) {
        return this.state.shelfViewer.selectedTemplateId === templateId;
    }
}

InventoryCustomDashboard.template = "inventory_custom.InventoryCustomDashboard";
registry.category("actions").add("inventory_custom.dashboard", InventoryCustomDashboard);
