# -*- coding: utf-8 -*-
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class InventoryCustomDashboard(models.Model):
    _name = "inventory.custom.dashboard"
    _description = "Bảng điều khiển Inventory tùy chỉnh"
    _order = "id desc"

    name = fields.Char(default="Bảng điều khiển kho", readonly=True)
    total_products = fields.Integer(string="Tổng sản phẩm", compute="_compute_metrics")
    total_stock_moves = fields.Integer(string="Tổng dịch chuyển", compute="_compute_metrics")
    total_stock_quantity = fields.Float(
        string="Tổng lượng tồn",
        digits="Product Unit of Measure",
        compute="_compute_metrics",
    )
    low_stock_products = fields.Integer(string="Sản phẩm sắp hết hàng", compute="_compute_metrics")
    total_locations = fields.Integer(string="Vị trí kho", compute="_compute_metrics")
    incoming_moves = fields.Integer(string="Phiếu nhập chờ xử lý", compute="_compute_metrics")
    outgoing_moves = fields.Integer(string="Phiếu xuất chờ xử lý", compute="_compute_metrics")
    internal_moves = fields.Integer(string="Điều chuyển nội bộ", compute="_compute_metrics")
    refreshed_at = fields.Datetime(string="Cập nhật lúc", compute="_compute_metrics")

    def _compute_metrics(self):
        product_model = self.env["product.product"]
        move_model = self.env["stock.move"]
        quant_model = self.env["stock.quant"]
        location_model = self.env["stock.location"]

        total_products = product_model.search_count([])
        total_stock_moves = move_model.search_count([("state", "not in", ["cancel"])])
        quant_data = quant_model.read_group([], ["quantity"], [])
        total_stock_quantity = quant_data[0]["quantity"] if quant_data else 0.0
        low_stock_products = product_model.search_count([("qty_available", "<=", 5)])
        total_locations = location_model.search_count([("usage", "=", "internal")])
        incoming_moves = move_model.search_count([
            ("state", "in", ["confirmed", "assigned", "waiting", "partially_available"]),
            ("picking_code", "=", "incoming"),
        ])
        outgoing_moves = move_model.search_count([
            ("state", "in", ["confirmed", "assigned", "waiting", "partially_available"]),
            ("picking_code", "=", "outgoing"),
        ])
        internal_moves = move_model.search_count([
            ("state", "in", ["confirmed", "assigned", "waiting", "partially_available"]),
            ("picking_code", "=", "internal"),
        ])
        now = fields.Datetime.now()
        for record in self:
            record.total_products = total_products
            record.total_stock_moves = total_stock_moves
            record.total_stock_quantity = total_stock_quantity
            record.low_stock_products = low_stock_products
            record.total_locations = total_locations
            record.incoming_moves = incoming_moves
            record.outgoing_moves = outgoing_moves
            record.internal_moves = internal_moves
            record.refreshed_at = now

    def _build_action(self, name, res_model, domain=None, context=None):
        action = {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": res_model,
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [list(item) if isinstance(item, tuple) else item for item in (domain or [])],
            "target": "current",
        }
        if context:
            action["context"] = context
        return action

    def action_open_products(self):
        self.ensure_one()
        return self._build_action("Sản phẩm tồn kho", "product.product")

    def action_open_stock_moves(self):
        self.ensure_one()
        return self._build_action(
            "Dịch chuyển kho",
            "stock.move",
            [("state", "not in", ["cancel"])],
        )

    def action_open_low_stock_products(self):
        self.ensure_one()
        return self._build_action(
            "Sản phẩm sắp hết hàng",
            "product.product",
            [("qty_available", "<=", 5)],
        )

    def action_open_locations(self):
        self.ensure_one()
        return self._build_action(
            "Vị trí kho nội bộ",
            "stock.location",
            [("usage", "=", "internal")],
        )

    @api.model
    def action_open_warehouses(self):
        return self._build_action("Kho hàng", "stock.warehouse")

    @api.model
    def action_open_locations_by_warehouse(self, warehouse_id):
        warehouse = self.env["stock.warehouse"].browse(int(warehouse_id or 0)).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để mở locations.")
        root_location = warehouse.view_location_id or warehouse.lot_stock_id
        if not root_location:
            raise ValidationError("Warehouse chưa có root location hợp lệ.")
        return self._build_action(
            f"Locations {warehouse.name}",
            "stock.location",
            [("id", "child_of", root_location.id)],
        )

    @api.model
    def action_open_inventory_by_warehouse(self, warehouse_id):
        warehouse = self.env["stock.warehouse"].browse(int(warehouse_id or 0)).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để kiểm kê.")
        root_location = warehouse.lot_stock_id or warehouse.view_location_id
        if not root_location:
            raise ValidationError("Warehouse chưa có stock location hợp lệ để kiểm kê.")
        return self._build_action(
            f"Kiểm kê {warehouse.name}",
            "stock.quant",
            [("location_id", "child_of", root_location.id)],
            context={
                "inventory_mode": True,
                "default_location_id": root_location.id,
                "search_default_internal_loc": 1,
            },
        )

    def action_refresh_dashboard(self):
        self.ensure_one()
        return {"type": "ir.actions.client", "tag": "reload"}

    @api.model
    def _get_or_create_transfer_picking_type(self, source_warehouse, target_warehouse):
        picking_type = self.env["stock.picking.type"].search([
            ("code", "=", "internal"),
            ("default_location_src_id", "=", source_warehouse.lot_stock_id.id),
            ("default_location_dest_id", "=", target_warehouse.lot_stock_id.id),
        ], limit=1)
        if picking_type:
            return picking_type

        sequence = self.env["ir.sequence"].create({
            "name": f"Transfer {source_warehouse.code} to {target_warehouse.code}",
            "prefix": f"TR/{source_warehouse.code}/{target_warehouse.code}/",
            "padding": 5,
        })
        return self.env["stock.picking.type"].create({
            "name": f"Transfer {source_warehouse.name} -> {target_warehouse.name}",
            "code": "internal",
            "sequence_id": sequence.id,
            "sequence_code": f"TR.{source_warehouse.code}.{target_warehouse.code}",
            "default_location_src_id": source_warehouse.lot_stock_id.id,
            "default_location_dest_id": target_warehouse.lot_stock_id.id,
            "warehouse_id": source_warehouse.id,
        })

    @api.model
    def action_open_transfer_to_warehouse(self, target_warehouse_id):
        target_warehouse = self.env["stock.warehouse"].browse(target_warehouse_id).exists()
        if not target_warehouse:
            return False

        supplier_warehouse = target_warehouse.resupply_wh_ids[:1]
        if not supplier_warehouse:
            return False

        picking_type = self._get_or_create_transfer_picking_type(supplier_warehouse, target_warehouse)
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type.id,
            "location_id": supplier_warehouse.lot_stock_id.id,
            "location_dest_id": target_warehouse.lot_stock_id.id,
            "origin": f"Dashboard transfer {supplier_warehouse.code} -> {target_warehouse.code}",
        })
        return {
            "type": "ir.actions.act_window",
            "name": f"Vận chuyển {supplier_warehouse.name} -> {target_warehouse.name}",
            "res_model": "stock.picking",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
            "res_id": picking.id,
        }

    def _format_datetime_value(self, value):
        return fields.Datetime.to_string(value) if value else False

    def _summarize_values(self, values, empty_label="-", limit=3):
        ordered_values = [value for value in sorted(values) if value]
        if not ordered_values:
            return empty_label
        summary = ", ".join(ordered_values[:limit])
        if len(ordered_values) > limit:
            summary = f"{summary} +{len(ordered_values) - limit}"
        return summary

    def _extract_floor_number(self, name):
        match = re.search(r"(\d+)$", name or "")
        return int(match.group(1)) if match else 0

    def _get_warehouse_role(self, warehouse):
        supplier_names = [supplier.name for supplier in warehouse.resupply_wh_ids]
        role = "Kho POS" if supplier_names else "Kho tổng"
        if warehouse.code == "WH_Pi" or warehouse.name == "WH-pili":
            role = "Kho tổng Pili"
        return role, supplier_names

    def _get_default_warehouse(self, warehouses, warehouse_id=None):
        if warehouse_id:
            selected = warehouses.filtered(lambda warehouse: warehouse.id == int(warehouse_id))[:1]
            if selected:
                return selected
        preferred = warehouses.filtered(lambda warehouse: warehouse.code == "WH_Pi" or warehouse.name == "WH-pili")[:1]
        return preferred or warehouses[:1]

    def _get_location_usage_rows(self, location_model, root_location):
        location_domain = [("id", "child_of", root_location.id)] if root_location else []
        locations = location_model.search(location_domain)
        usage_map = {}
        for location in locations:
            usage_map[location.usage or "unknown"] = usage_map.get(location.usage or "unknown", 0) + 1
        total = sum(usage_map.values()) or 1
        rows = []
        for usage, count in usage_map.items():
            rows.append({
                "usage": usage,
                "count": count,
                "percent": round((count / total) * 100, 2),
            })
        return rows

    def _build_location_tree_rows(self, location_model, warehouse):
        rows = []
        if not warehouse.view_location_id:
            return rows
        warehouse_locations = location_model.search([
            ("id", "child_of", warehouse.view_location_id.id),
            ("id", "!=", warehouse.view_location_id.id),
        ], order="complete_name")
        root_depth = len((warehouse.view_location_id.complete_name or "").split("/"))
        for location in warehouse_locations:
            depth = len((location.complete_name or "").split("/")) - root_depth - 1
            rows.append({
                "id": location.id,
                "name": location.name,
                "complete_name": location.complete_name,
                "usage": location.usage,
                "active": location.active,
                "depth": max(depth, 0),
            })
        return rows

    def _resolve_floor_location(self, root_location, target_location, floor_mode=False):
        if not root_location or not target_location:
            return False
        if floor_mode:
            return root_location

        current = target_location
        direct_child = False
        while current and current != root_location:
            direct_child = current
            current = current.location_id
        return direct_child if current == root_location else False

    def _build_product_rows_for_location(self, location, quant_model, product_model, floor_mode=False):
        quants = quant_model.search([
            ("location_id", "child_of", location.id),
            ("quantity", "!=", 0),
        ])
        template_map = {}
        for quant in quants:
            product = quant.product_id
            if not product:
                continue
            template = product.product_tmpl_id
            floor_location = self._resolve_floor_location(location, quant.location_id, floor_mode=floor_mode)
            floor_key = floor_location.id if floor_location else "no-floor"
            template_entry = template_map.setdefault((template.id, floor_key), {
                "row_id": f"{template.id}:{floor_key}",
                "template_id": template.id,
                "name": template.display_name,
                "image_url": f"/web/image/product.template/{template.id}/image_128",
                "qty": 0.0,
                "skus": [],
                "sku_count": 0,
                "floor_names": set(),
                "location_names": set(),
                "in_dates": set(),
                "_variant_qty": {},
                "_variant_meta": {},
                "_template": template,
            })
            if floor_location:
                template_entry["floor_names"].add(floor_location.name)
            else:
                template_entry["floor_names"].add("Chưa gán tầng")
            template_entry["location_names"].add(quant.location_id.complete_name)
            if quant.in_date:
                template_entry["in_dates"].add(self._format_datetime_value(quant.in_date))
            template_entry["qty"] += quant.quantity or 0.0
            template_entry["_variant_qty"][product.id] = round(
                template_entry["_variant_qty"].get(product.id, 0.0) + (quant.quantity or 0.0),
                2,
            )
            variant_meta = template_entry["_variant_meta"].setdefault(product.id, {
                "locations": set(),
                "floors": set(),
                "in_dates": set(),
            })
            variant_meta["locations"].add(quant.location_id.complete_name)
            variant_meta["floors"].add(floor_location.name if floor_location else "Chưa gán tầng")
            if quant.in_date:
                variant_meta["in_dates"].add(self._format_datetime_value(quant.in_date))

        rows = []
        for template_entry in template_map.values():
            template = template_entry.pop("_template")
            variant_qty = template_entry.pop("_variant_qty")
            variant_meta_map = template_entry.pop("_variant_meta")
            sku_rows = []
            for variant in template.product_variant_ids.sorted(key=lambda record: record.display_name):
                qty = round(variant_qty.get(variant.id, 0.0), 2)
                if qty <= 0:
                    continue
                variant_values = [
                    f"{value.attribute_id.name}: {value.name}"
                    for value in variant.product_template_attribute_value_ids
                ] or ["Biến thể mặc định"]
                variant_meta = variant_meta_map.get(variant.id, {"locations": set(), "floors": set()})
                sku_rows.append({
                    "id": variant.id,
                    "name": variant.display_name,
                    "sku": variant.default_code or "-",
                    "qty": qty,
                    "variant_values": variant_values,
                    "location_summary": ", ".join(sorted(variant_meta["locations"])),
                    "floor_summary": ", ".join(sorted(variant_meta["floors"])),
                    "in_date_summary": self._summarize_values(variant_meta["in_dates"]),
                })
            if not sku_rows:
                continue
            template_entry["qty"] = round(template_entry["qty"], 2)
            template_entry["sku_count"] = len(sku_rows)
            floor_names = sorted(template_entry.pop("floor_names"))
            location_names = sorted(template_entry.pop("location_names"))
            in_dates = template_entry.pop("in_dates")
            template_entry["floor_names"] = floor_names
            template_entry["location_names"] = location_names
            template_entry["floor_summary"] = ", ".join(floor_names)
            template_entry["location_summary"] = ", ".join(location_names)
            template_entry["in_date_summary"] = self._summarize_values(in_dates)
            template_entry["skus"] = sku_rows
            rows.append(template_entry)
        return sorted(rows, key=lambda row: row["name"].lower())

    def _build_inventory_count_rows(self, warehouse, quant_model):
        stock_location = warehouse.lot_stock_id
        if not stock_location:
            return []

        template_map = {}
        quants = quant_model.search([
            ("location_id", "child_of", stock_location.id),
            ("quantity", "!=", 0),
        ], order="location_id, product_id")
        for quant in quants:
            product = quant.product_id
            if not product:
                continue
            template = product.product_tmpl_id
            template_entry = template_map.setdefault(template.id, {
                "row_id": f"inventory:{template.id}",
                "template_id": template.id,
                "name": template.display_name,
                "image_url": f"/web/image/product.template/{template.id}/image_128",
                "qty": 0.0,
                "sku_count": 0,
                "location_names": set(),
                "skus": [],
                "_variant_qty": {},
                "_variant_locations": {},
            })
            template_entry["qty"] += quant.quantity or 0.0
            template_entry["location_names"].add(quant.location_id.complete_name)
            template_entry["_variant_qty"][product.id] = round(
                template_entry["_variant_qty"].get(product.id, 0.0) + (quant.quantity or 0.0),
                2,
            )
            template_entry["_variant_locations"].setdefault(product.id, set()).add(
                quant.location_id.complete_name
            )

        rows = []
        for template_id, template_entry in template_map.items():
            template = self.env["product.template"].browse(template_id)
            variant_qty = template_entry.pop("_variant_qty")
            variant_locations = template_entry.pop("_variant_locations")
            sku_rows = []
            for variant in template.product_variant_ids.sorted(key=lambda record: record.display_name):
                qty = round(variant_qty.get(variant.id, 0.0), 2)
                if qty == 0:
                    continue
                variant_values = [
                    f"{value.attribute_id.name}: {value.name}"
                    for value in variant.product_template_attribute_value_ids
                ] or ["Biến thể mặc định"]
                sku_rows.append({
                    "id": variant.id,
                    "product_id": variant.id,
                    "name": variant.display_name,
                    "sku": variant.default_code or "-",
                    "qty": qty,
                    "counted_qty": qty,
                    "variant_values": variant_values,
                    "location_summary": self._summarize_values(variant_locations.get(variant.id, set())),
                })
            if not sku_rows:
                continue
            location_names = sorted(template_entry.pop("location_names"))
            template_entry["qty"] = round(template_entry["qty"], 2)
            template_entry["sku_count"] = len(sku_rows)
            template_entry["location_summary"] = self._summarize_values(location_names)
            template_entry["skus"] = sku_rows
            rows.append(template_entry)
        return sorted(rows, key=lambda row: row["name"].lower())

    def _get_reorder_candidate_products(self, warehouse, quant_model, move_model, orderpoint_model):
        stock_location = warehouse.lot_stock_id
        product_ids = set()
        if stock_location:
            product_ids.update(quant_model.search([
                ("location_id", "child_of", stock_location.id),
                ("quantity", "!=", 0),
            ]).mapped("product_id").ids)
        product_ids.update(orderpoint_model.search([
            ("warehouse_id", "=", warehouse.id),
        ]).mapped("product_id").ids)
        return self.env["product.product"].browse(list(product_ids)).exists()

    def _get_sales_qty_map(self, warehouse, product_ids, move_model, days=30):
        stock_location = warehouse.lot_stock_id
        sales_map = {product_id: 0.0 for product_id in product_ids}
        if not stock_location or not product_ids:
            return sales_map

        moves = move_model.search([
            ("state", "=", "done"),
            ("picking_code", "=", "outgoing"),
            ("location_id", "child_of", stock_location.id),
            ("product_id", "in", list(product_ids)),
            ("date", ">=", fields.Datetime.now() - timedelta(days=days)),
        ])
        for move in moves:
            sales_map[move.product_id.id] = round(
                sales_map.get(move.product_id.id, 0.0) + (move.product_uom_qty or 0.0),
                2,
            )
        return sales_map

    def _compute_reorder_quantities(self, sold_qty_7_days=0.0, sold_qty_30_days=0.0, default_when_empty=False):
        if sold_qty_7_days > 0 or sold_qty_30_days > 0:
            min_qty = round(sold_qty_7_days or 0.0, 2)
            max_qty = round(max(sold_qty_30_days or 0.0, min_qty), 2)
            return min_qty, max_qty
        if default_when_empty:
            return 10.0, 50.0
        return 0.0, 0.0

    def _get_product_sellers(self, product):
        template = product.product_tmpl_id
        if not template or "seller_ids" not in template._fields:
            return self.env["product.supplierinfo"]
        return template.seller_ids.filtered(
            lambda seller: not seller.product_id or seller.product_id == product
        ).sorted(lambda seller: (seller.sequence, seller.min_qty, seller.id))

    def _compute_replenishment_status(self, warehouse, product, on_hand, orderpoint, recommended_min, recommended_max):
        current_min = round(orderpoint.product_min_qty if orderpoint else 0.0, 2)
        current_max = round(orderpoint.product_max_qty if orderpoint else 0.0, 2)
        effective_min = current_min if current_min > 0 else (recommended_min if recommended_min > 0 else 5.0)
        effective_max = current_max if current_max > 0 else max(recommended_max, effective_min)
        if effective_max < effective_min:
            effective_max = effective_min

        shortage_qty = round(max(effective_min - on_hand, 0.0), 2)
        replenish_qty = round(max(effective_max - on_hand, 0.0), 2) if shortage_qty > 0 else 0.0
        supplier_warehouse = warehouse.resupply_wh_ids[:1]
        sellers = self._get_product_sellers(product)
        vendor_rows = []
        for seller in sellers:
            partner = seller.partner_id
            if not partner:
                continue
            vendor_rows.append({
                "id": partner.id,
                "name": partner.display_name,
                "delay": seller.delay or 0,
                "price": seller.price or 0.0,
            })

        if supplier_warehouse:
            replenishment_mode = "transfer"
            source_label = supplier_warehouse.name
        elif vendor_rows:
            replenishment_mode = "purchase"
            source_label = vendor_rows[0]["name"]
        else:
            replenishment_mode = "missing_vendor"
            source_label = "Chưa có nhà cung cấp"

        return {
            "needs_replenishment": shortage_qty > 0,
            "effective_min": effective_min,
            "effective_max": effective_max,
            "shortage_qty": shortage_qty,
            "replenish_qty": replenish_qty,
            "replenishment_mode": replenishment_mode,
            "source_label": source_label,
            "source_warehouse_id": supplier_warehouse.id if supplier_warehouse else False,
            "source_warehouse_name": supplier_warehouse.name if supplier_warehouse else False,
            "has_vendor": bool(vendor_rows),
            "vendor_options": vendor_rows,
            "default_vendor_id": vendor_rows[0]["id"] if vendor_rows else False,
        }

    def _build_replenishment_rows(self, reorder_rule_products):
        rows = []
        for product in reorder_rule_products:
            variants = [variant for variant in product["variants"] if variant.get("needs_replenishment")]
            if not variants:
                continue
            rows.append({
                "template_id": product["template_id"],
                "row_id": product["row_id"],
                "name": product["name"],
                "image_url": product["image_url"],
                "qty": round(product["on_hand"], 2),
                "sku_count": len(variants),
                "replenish_qty": round(sum(variant.get("replenish_qty", 0.0) for variant in variants), 2),
                "variants": variants,
            })
        return rows

    def _get_quant_qty_map(self, stock_location, product_ids, quant_model):
        qty_map = {product_id: 0.0 for product_id in product_ids}
        if not stock_location or not product_ids:
            return qty_map

        for quant in quant_model.search([
            ("location_id", "child_of", stock_location.id),
            ("product_id", "in", list(product_ids)),
            ("quantity", "!=", 0),
        ]):
            qty_map[quant.product_id.id] = round(
                qty_map.get(quant.product_id.id, 0.0) + (quant.quantity or 0.0),
                2,
            )
        return qty_map

    def _get_available_qty_in_warehouse(self, warehouse, product):
        stock_location = warehouse.lot_stock_id
        if not stock_location or not product:
            return 0.0
        quants = self.env["stock.quant"].search([
            ("location_id", "child_of", stock_location.id),
            ("product_id", "=", product.id),
            ("quantity", "!=", 0),
        ])
        return round(sum(quants.mapped("quantity")), 2)

    def _build_reorder_rule_products(self, warehouse, quant_model, move_model, orderpoint_model):
        stock_location = warehouse.lot_stock_id
        products = self._get_reorder_candidate_products(warehouse, quant_model, move_model, orderpoint_model)
        if not products:
            return []

        orderpoints = orderpoint_model.search([
            ("warehouse_id", "=", warehouse.id),
            ("product_id", "in", products.ids),
        ], order="product_id")
        qty_map = self._get_quant_qty_map(stock_location, products.ids, quant_model)
        sales_7_map = self._get_sales_qty_map(warehouse, products.ids, move_model, days=7)
        sales_30_map = self._get_sales_qty_map(warehouse, products.ids, move_model, days=30)
        orderpoint_map = {orderpoint.product_id.id: orderpoint for orderpoint in orderpoints}
        template_map = {}

        for product in products.sorted(key=lambda record: record.product_tmpl_id.display_name.lower()):
            orderpoint = orderpoint_map.get(product.id)
            sold_qty_7 = sales_7_map.get(product.id, 0.0)
            sold_qty_30 = sales_30_map.get(product.id, 0.0)
            recommended_min, recommended_max = self._compute_reorder_quantities(
                sold_qty_7,
                sold_qty_30,
                default_when_empty=not bool(orderpoint),
            )
            template = product.product_tmpl_id
            template_entry = template_map.setdefault(template.id, {
                "id": template.id,
                "row_id": f"reorder:{template.id}",
                "template_id": template.id,
                "name": template.display_name,
                "image_url": f"/web/image/product.template/{template.id}/image_128",
                "variant_count": 0,
                "on_hand": 0.0,
                "variants": [],
            })
            variant_row = {
                "id": product.id,
                "product_id": product.id,
                "name": product.display_name,
                "sku": product.default_code or "-",
                "variant_values": [
                    f"{value.attribute_id.name}: {value.name}"
                    for value in product.product_template_attribute_value_ids
                ] or ["Biến thể mặc định"],
                "on_hand": qty_map.get(product.id, 0.0),
                "sold_qty_7": sold_qty_7,
                "sold_qty_30": sold_qty_30,
                "current_min": orderpoint.product_min_qty if orderpoint else 0.0,
                "current_max": orderpoint.product_max_qty if orderpoint else 0.0,
                "recommended_min": recommended_min,
                "recommended_max": recommended_max,
                "location_name": orderpoint.location_id.display_name if orderpoint and orderpoint.location_id else (stock_location.display_name if stock_location else "-"),
                "trigger": getattr(orderpoint, "trigger", "auto") if orderpoint else "auto",
                "has_rule": bool(orderpoint),
            }
            variant_row.update(self._compute_replenishment_status(
                warehouse,
                product,
                variant_row["on_hand"],
                orderpoint,
                recommended_min,
                recommended_max,
            ))
            template_entry["variant_count"] += 1
            template_entry["on_hand"] = round(template_entry["on_hand"] + variant_row["on_hand"], 2)
            template_entry["variants"].append(variant_row)

        rows = list(template_map.values())
        for row in rows:
            row["variants"] = sorted(row["variants"], key=lambda variant: variant["name"].lower())
        return sorted(rows, key=lambda row: row["name"].lower())

    def _prepare_orderpoint_values(self, warehouse, stock_location, min_qty, max_qty):
        orderpoint_fields = self.env["stock.warehouse.orderpoint"]._fields
        values = {
            "product_min_qty": round(min_qty, 2),
            "product_max_qty": round(max_qty, 2),
            "location_id": stock_location.id,
            "warehouse_id": warehouse.id,
            "company_id": warehouse.company_id.id,
        }
        if "qty_multiple" in orderpoint_fields:
            values["qty_multiple"] = 1.0
        if "trigger" in orderpoint_fields:
            values["trigger"] = "manual"
        return values

    @api.model
    def action_apply_reorder_rules(self, warehouse_id, lines):
        warehouse = self.env["stock.warehouse"].browse(int(warehouse_id or 0)).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để cập nhật reorder rule.")

        stock_location = warehouse.lot_stock_id
        if not stock_location:
            raise ValidationError("Warehouse chưa có stock location hợp lệ.")

        orderpoint_model = self.env["stock.warehouse.orderpoint"]
        product_ids = [int(line.get("product_id") or 0) for line in (lines or []) if line.get("product_id")]
        orderpoints = orderpoint_model.search([
            ("warehouse_id", "=", warehouse.id),
            ("product_id", "in", product_ids),
        ])
        orderpoint_map = {orderpoint.product_id.id: orderpoint for orderpoint in orderpoints}

        updated_count = 0
        for line in lines or []:
            product = self.env["product.product"].browse(int(line.get("product_id") or 0)).exists()
            if not product:
                continue

            min_qty = round(float(line.get("min_qty") or 0.0), 2)
            max_qty = round(float(line.get("max_qty") or 0.0), 2)
            if min_qty < 0 or max_qty < 0:
                raise ValidationError("Min/Max không được nhỏ hơn 0.")
            if max_qty and max_qty < min_qty:
                raise ValidationError(f"Max phải lớn hơn hoặc bằng Min cho sản phẩm {product.display_name}.")

            values = self._prepare_orderpoint_values(warehouse, stock_location, min_qty, max_qty)
            orderpoint = orderpoint_map.get(product.id)
            if orderpoint:
                orderpoint.write(values)
            else:
                orderpoint_model.create({
                    **values,
                    "product_id": product.id,
                })
            updated_count += 1

        return {
            "warehouse_id": warehouse.id,
            "updated_count": updated_count,
        }

    def _build_single_form_action(self, name, res_model, res_id):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": res_model,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
            "res_id": res_id,
        }

    def _resolve_target_warehouse(self, warehouse, values=None):
        values = values or {}
        location_name = (values.get("location_name") or "").strip()
        if not location_name:
            return warehouse

        location = self.env["stock.location"].search([
            ("complete_name", "=", location_name),
        ], limit=1)
        if not location:
            return warehouse

        resolved_warehouse = self.env["stock.warehouse"].search([
            ("lot_stock_id", "=", location.id),
        ], limit=1)
        if resolved_warehouse:
            return resolved_warehouse

        resolved_warehouse = self.env["stock.warehouse"].search([
            ("view_location_id", "child_of", location.id),
        ], limit=1)
        return resolved_warehouse or warehouse

    def _create_purchase_replenishment(self, warehouse, product, quantity, vendor_id):
        if "purchase.order" not in self.env or "purchase.order.line" not in self.env:
            raise ValidationError("Cần cài module Purchase để tạo RFQ từ dashboard.")

        vendor = self.env["res.partner"].browse(int(vendor_id or 0)).exists()
        if not vendor:
            raise ValidationError("Vui lòng chọn nhà cung cấp trước khi tạo RFQ.")

        sellers = self._get_product_sellers(product).filtered(lambda seller: seller.partner_id == vendor)
        seller = sellers[:1]
        order = self.env["purchase.order"].create({
            "partner_id": vendor.id,
            "company_id": warehouse.company_id.id,
            "origin": f"Dashboard replenishment {warehouse.code}",
            "picking_type_id": warehouse.in_type_id.id if warehouse.in_type_id else False,
            "dest_address_id": warehouse.partner_id.id if warehouse.partner_id else False,
        })
        line = self.env["purchase.order.line"].create({
            "order_id": order.id,
            "product_id": product.id,
            "name": product.display_name,
            "product_qty": quantity,
            "product_uom_qty": quantity,
            "product_uom_id": product.uom_id.id,
            "price_unit": seller.price if seller else 0.0,
            "date_planned": fields.Datetime.now(),
        })
        order.write({
            "picking_type_id": warehouse.in_type_id.id if warehouse.in_type_id else False,
            "dest_address_id": warehouse.partner_id.id if warehouse.partner_id else False,
        })
        line.write({
            "product_qty": quantity,
            "product_uom_qty": quantity,
            "product_uom_id": product.uom_id.id,
        })
        return {
            "document_type": "purchase",
            "document_name": order.name,
            "action": self._build_single_form_action(f"RFQ {order.name}", "purchase.order", order.id),
        }

    def _create_transfer_replenishment(self, warehouse, product, quantity, vendor_id=False):
        supplier_warehouse = warehouse.resupply_wh_ids[:1]
        if not supplier_warehouse:
            raise ValidationError("Warehouse này chưa cấu hình kho cấp hàng để tạo điều chuyển tự động.")

        supplier_available_qty = self._get_available_qty_in_warehouse(supplier_warehouse, product)
        if supplier_available_qty < quantity:
            fallback_vendor_id = vendor_id
            if not fallback_vendor_id:
                fallback_vendor = self._get_product_sellers(product)[:1].partner_id
                fallback_vendor_id = fallback_vendor.id if fallback_vendor else False
            if not fallback_vendor_id:
                raise ValidationError(
                    f"Kho {supplier_warehouse.name} chỉ còn {supplier_available_qty}. Vui lòng chọn nhà cung cấp để tạo đơn nhập cho kho tổng."
                )
            return self._create_purchase_replenishment(supplier_warehouse, product, quantity, fallback_vendor_id)

        picking_type = self._get_or_create_transfer_picking_type(supplier_warehouse, warehouse)
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type.id,
            "location_id": supplier_warehouse.lot_stock_id.id,
            "location_dest_id": warehouse.lot_stock_id.id,
            "origin": f"Dashboard replenishment {supplier_warehouse.code} -> {warehouse.code}",
        })
        move = self.env["stock.move"].create({
            "product_id": product.id,
            "product_uom_qty": quantity,
            "product_uom": product.uom_id.id,
            "description_picking": product.display_name,
            "description_picking_manual": product.display_name,
            "picking_id": picking.id,
            "location_id": supplier_warehouse.lot_stock_id.id,
            "location_dest_id": warehouse.lot_stock_id.id,
            "company_id": warehouse.company_id.id,
            "reference": picking.origin,
        })
        move.write({
            "product_uom_qty": quantity,
            "product_uom": product.uom_id.id,
        })
        picking.action_confirm()
        picking.action_assign()
        return {
            "document_type": "transfer",
            "document_name": picking.name,
            "action": self._build_single_form_action(f"Điều chuyển {picking.name}", "stock.picking", picking.id),
        }

    @api.model
    def action_create_replenishment(self, warehouse_id, values):
        warehouse = self.env["stock.warehouse"].browse(int(warehouse_id or 0)).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để tạo chứng từ nhập hàng.")
        warehouse = self._resolve_target_warehouse(warehouse, values)

        product = self.env["product.product"].browse(int((values or {}).get("product_id") or 0)).exists()
        if not product:
            raise ValidationError("Không tìm thấy sản phẩm cần nhập hàng.")

        quantity = round(float((values or {}).get("quantity") or 0.0), 2)
        if quantity <= 0:
            raise ValidationError("Số lượng nhập hàng phải lớn hơn 0.")

        if warehouse.resupply_wh_ids:
            result = self._create_transfer_replenishment(warehouse, product, quantity, (values or {}).get("vendor_id"))
        else:
            result = self._create_purchase_replenishment(warehouse, product, quantity, (values or {}).get("vendor_id"))

        return {
            "warehouse_id": warehouse.id,
            "product_name": product.display_name,
            "qty": quantity,
            **result,
        }

    @api.model
    def action_apply_inventory_counts(self, warehouse_id, count_lines):
        warehouse = self.env["stock.warehouse"].browse(int(warehouse_id or 0)).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để áp dụng kiểm kê.")
        stock_location = warehouse.lot_stock_id
        if not stock_location:
            raise ValidationError("Warehouse chưa có stock location hợp lệ.")

        quant_model = self.env["stock.quant"]
        applied_count = 0
        for line in count_lines or []:
            product = self.env["product.product"].browse(int(line.get("product_id") or 0)).exists()
            if not product:
                continue
            counted_qty = float(line.get("counted_qty") or 0.0)
            quants = quant_model.search([
                ("location_id", "child_of", stock_location.id),
                ("product_id", "=", product.id),
                ("quantity", "!=", 0),
            ], order="in_date asc, id asc")
            current_qty = round(sum(quants.mapped("quantity")), 2)
            diff_qty = round(counted_qty - current_qty, 2)
            if abs(diff_qty) < 0.0001:
                continue

            if diff_qty > 0:
                quant_model._update_available_quantity(product, stock_location, diff_qty)
                applied_count += 1
                continue

            remaining_qty = abs(diff_qty)
            for quant in quants.filtered(lambda record: record.quantity > 0):
                if remaining_qty <= 0:
                    break
                decrement_qty = min(remaining_qty, quant.quantity)
                quant_model._update_available_quantity(product, quant.location_id, -decrement_qty)
                remaining_qty = round(remaining_qty - decrement_qty, 2)
            if remaining_qty > 0:
                quant_model._update_available_quantity(product, stock_location, -remaining_qty)
            applied_count += 1

        return {
            "warehouse_id": warehouse.id,
            "applied_count": applied_count,
        }

    @api.model
    def action_set_default_reorder_rules(self, warehouse_id):
        warehouse = self.env["stock.warehouse"].browse(int(warehouse_id or 0)).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để tạo reorder rule mặc định.")
        stock_location = warehouse.lot_stock_id
        if not stock_location:
            raise ValidationError("Warehouse chưa có stock location hợp lệ.")

        quant_model = self.env["stock.quant"]
        move_model = self.env["stock.move"]
        orderpoint_model = self.env["stock.warehouse.orderpoint"]
        products = self._get_reorder_candidate_products(warehouse, quant_model, move_model, orderpoint_model)
        orderpoints = orderpoint_model.search([("warehouse_id", "=", warehouse.id), ("product_id", "in", products.ids)])
        orderpoint_map = {orderpoint.product_id.id: orderpoint for orderpoint in orderpoints}

        created_count = 0
        for product in products:
            if orderpoint_map.get(product.id):
                continue
            min_qty, max_qty = self._compute_reorder_quantities(default_when_empty=True)
            orderpoint_model.create({
                **self._prepare_orderpoint_values(warehouse, stock_location, min_qty, max_qty),
                "product_id": product.id,
            })
            created_count += 1

        return {
            "warehouse_id": warehouse.id,
            "created_count": created_count,
        }

    @api.model
    def action_apply_sales_reorder_rules(self, warehouse_id):
        warehouse = self.env["stock.warehouse"].browse(int(warehouse_id or 0)).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để cập nhật reorder rule theo doanh số.")
        stock_location = warehouse.lot_stock_id
        if not stock_location:
            raise ValidationError("Warehouse chưa có stock location hợp lệ.")

        quant_model = self.env["stock.quant"]
        move_model = self.env["stock.move"]
        orderpoint_model = self.env["stock.warehouse.orderpoint"]

        products = self._get_reorder_candidate_products(warehouse, quant_model, move_model, orderpoint_model)
        if not products:
            return {
                "warehouse_id": warehouse.id,
                "updated_count": 0,
            }

        sales_7_map = self._get_sales_qty_map(warehouse, products.ids, move_model, days=7)
        sales_30_map = self._get_sales_qty_map(warehouse, products.ids, move_model, days=30)
        orderpoints = orderpoint_model.search([("warehouse_id", "=", warehouse.id), ("product_id", "in", products.ids)])
        orderpoint_map = {orderpoint.product_id.id: orderpoint for orderpoint in orderpoints}

        updated_count = 0
        for product in products:
            sold_qty_7 = sales_7_map.get(product.id, 0.0)
            sold_qty_30 = sales_30_map.get(product.id, 0.0)
            if sold_qty_7 <= 0 and sold_qty_30 <= 0:
                continue

            min_qty, max_qty = self._compute_reorder_quantities(sold_qty_7, sold_qty_30)
            values = self._prepare_orderpoint_values(warehouse, stock_location, min_qty, max_qty)
            orderpoint = orderpoint_map.get(product.id)
            if orderpoint:
                orderpoint.write(values)
            else:
                orderpoint_model.create({
                    **values,
                    "product_id": product.id,
                })
            updated_count += 1

        return {
            "warehouse_id": warehouse.id,
            "updated_count": updated_count,
        }

    def _build_unassigned_product_rows(self, warehouse, quant_model):
        stock_location = warehouse.lot_stock_id
        if not stock_location:
            return []

        rows_map = {}
        quants = quant_model.search([
            ("location_id", "=", stock_location.id),
            ("quantity", ">", 0),
        ])
        for quant in quants:
            product = quant.product_id
            if not product:
                continue
            template = product.product_tmpl_id
            row = rows_map.setdefault(template.id, {
                "row_id": f"unassigned:{template.id}",
                "template_id": template.id,
                "name": template.display_name,
                "image_url": f"/web/image/product.template/{template.id}/image_128",
                "qty": 0.0,
                "sku_count": 0,
                "location_summary": stock_location.complete_name,
                "in_dates": set(),
                "skus": [],
                "_variant_qty": {},
                "_variant_dates": {},
            })
            row["qty"] += quant.quantity or 0.0
            row["_variant_qty"][product.id] = round(
                row["_variant_qty"].get(product.id, 0.0) + (quant.quantity or 0.0),
                2,
            )
            if quant.in_date:
                row["in_dates"].add(self._format_datetime_value(quant.in_date))
                row["_variant_dates"].setdefault(product.id, set()).add(
                    self._format_datetime_value(quant.in_date)
                )

        rows = []
        for row in rows_map.values():
            in_dates = row.pop("in_dates")
            variant_qty = row.pop("_variant_qty")
            variant_dates = row.pop("_variant_dates")
            template = self.env["product.template"].browse(row["template_id"])
            sku_rows = []
            for variant in template.product_variant_ids.sorted(key=lambda record: record.display_name):
                qty = round(variant_qty.get(variant.id, 0.0), 2)
                if qty <= 0:
                    continue
                variant_values = [
                    f"{value.attribute_id.name}: {value.name}"
                    for value in variant.product_template_attribute_value_ids
                ] or ["Biến thể mặc định"]
                sku_rows.append({
                    "id": variant.id,
                    "product_id": variant.id,
                    "name": variant.display_name,
                    "sku": variant.default_code or "-",
                    "qty": qty,
                    "variant_values": variant_values,
                    "location_summary": stock_location.complete_name,
                    "in_date_summary": self._summarize_values(variant_dates.get(variant.id, set())),
                })
            row["qty"] = round(row["qty"], 2)
            row["sku_count"] = len(sku_rows)
            row["in_date_summary"] = self._summarize_values(in_dates)
            row["skus"] = sku_rows
            rows.append(row)
        return sorted(rows, key=lambda row: row["name"].lower())

    def _build_receivable_transfer_product_rows(self, moves, scheduled_date=False):
        template_map = {}
        for move in moves.filtered(lambda record: record.state not in ["done", "cancel"] and record.product_uom_qty > 0):
            product = move.product_id
            if not product:
                continue
            template = product.product_tmpl_id
            template_entry = template_map.setdefault(template.id, {
                "row_id": f"receipt:{move.picking_id.id}:{template.id}",
                "template_id": template.id,
                "name": template.display_name,
                "image_url": f"/web/image/product.template/{template.id}/image_128",
                "qty": 0.0,
                "sku_count": 0,
                "source_locations": set(),
                "dest_locations": set(),
                "scheduled_dates": set(),
                "skus": [],
                "_variant_qty": {},
                "_variant_meta": {},
                "_template": template,
            })
            quantity = move.product_uom_qty or 0.0
            template_entry["qty"] += quantity
            template_entry["source_locations"].add(move.location_id.complete_name)
            template_entry["dest_locations"].add(move.location_dest_id.complete_name)
            if scheduled_date:
                template_entry["scheduled_dates"].add(self._format_datetime_value(scheduled_date))
            template_entry["_variant_qty"][product.id] = round(
                template_entry["_variant_qty"].get(product.id, 0.0) + quantity,
                2,
            )
            variant_meta = template_entry["_variant_meta"].setdefault(product.id, {
                "source_locations": set(),
                "dest_locations": set(),
                "scheduled_dates": set(),
            })
            variant_meta["source_locations"].add(move.location_id.complete_name)
            variant_meta["dest_locations"].add(move.location_dest_id.complete_name)
            if scheduled_date:
                variant_meta["scheduled_dates"].add(self._format_datetime_value(scheduled_date))

        product_rows = []
        for template_entry in template_map.values():
            template = template_entry.pop("_template")
            variant_qty = template_entry.pop("_variant_qty")
            variant_meta_map = template_entry.pop("_variant_meta")
            sku_rows = []
            for variant in template.product_variant_ids.sorted(key=lambda record: record.display_name):
                qty = round(variant_qty.get(variant.id, 0.0), 2)
                if qty <= 0:
                    continue
                variant_values = [
                    f"{value.attribute_id.name}: {value.name}"
                    for value in variant.product_template_attribute_value_ids
                ] or ["Biến thể mặc định"]
                variant_meta = variant_meta_map.get(variant.id, {
                    "source_locations": set(),
                    "dest_locations": set(),
                    "scheduled_dates": set(),
                })
                sku_rows.append({
                    "id": variant.id,
                    "product_id": variant.id,
                    "name": variant.display_name,
                    "sku": variant.default_code or "-",
                    "qty": qty,
                    "variant_values": variant_values,
                    "source_location_summary": ", ".join(sorted(variant_meta["source_locations"])),
                    "dest_location_summary": ", ".join(sorted(variant_meta["dest_locations"])),
                    "scheduled_date_summary": self._summarize_values(variant_meta["scheduled_dates"]),
                })
            if not sku_rows:
                continue
            source_locations = sorted(template_entry.pop("source_locations"))
            dest_locations = sorted(template_entry.pop("dest_locations"))
            scheduled_dates = template_entry.pop("scheduled_dates")
            template_entry["qty"] = round(template_entry["qty"], 2)
            template_entry["sku_count"] = len(sku_rows)
            template_entry["source_location_summary"] = ", ".join(source_locations)
            template_entry["dest_location_summary"] = ", ".join(dest_locations)
            template_entry["scheduled_date_summary"] = self._summarize_values(scheduled_dates)
            template_entry["skus"] = sku_rows
            product_rows.append(template_entry)
        return sorted(product_rows, key=lambda row: row["name"].lower())

    def _build_pending_transfer_rows(self, warehouse, picking_model):
        pending_states = ["confirmed", "assigned", "waiting", "partially_available"]
        pickings = picking_model.search([
            ("state", "in", pending_states),
            ("picking_type_code", "=", "internal"),
            ("picking_type_id.warehouse_id", "=", warehouse.id),
        ], order="scheduled_date desc, create_date desc, id desc")

        rows = []
        for picking in pickings:
            template_map = {}
            for move in picking.move_ids.filtered(lambda record: record.state != "cancel" and record.product_uom_qty > 0):
                product = move.product_id
                if not product:
                    continue
                template = product.product_tmpl_id
                template_entry = template_map.setdefault(template.id, {
                    "row_id": f"{picking.id}:{template.id}",
                    "template_id": template.id,
                    "name": template.display_name,
                    "image_url": f"/web/image/product.template/{template.id}/image_128",
                    "qty": 0.0,
                    "sku_count": 0,
                    "source_locations": set(),
                    "dest_locations": set(),
                    "scheduled_dates": set(),
                    "skus": [],
                    "_variant_qty": {},
                    "_variant_meta": {},
                    "_template": template,
                })
                quantity = move.product_uom_qty or 0.0
                template_entry["qty"] += quantity
                template_entry["source_locations"].add(move.location_id.complete_name)
                template_entry["dest_locations"].add(move.location_dest_id.complete_name)
                if picking.scheduled_date:
                    template_entry["scheduled_dates"].add(self._format_datetime_value(picking.scheduled_date))
                template_entry["_variant_qty"][product.id] = round(
                    template_entry["_variant_qty"].get(product.id, 0.0) + quantity,
                    2,
                )
                variant_meta = template_entry["_variant_meta"].setdefault(product.id, {
                    "source_locations": set(),
                    "dest_locations": set(),
                    "scheduled_dates": set(),
                })
                variant_meta["source_locations"].add(move.location_id.complete_name)
                variant_meta["dest_locations"].add(move.location_dest_id.complete_name)
                if picking.scheduled_date:
                    variant_meta["scheduled_dates"].add(self._format_datetime_value(picking.scheduled_date))

            product_rows = []
            for template_entry in template_map.values():
                template = template_entry.pop("_template")
                variant_qty = template_entry.pop("_variant_qty")
                variant_meta_map = template_entry.pop("_variant_meta")
                sku_rows = []
                for variant in template.product_variant_ids.sorted(key=lambda record: record.display_name):
                    qty = round(variant_qty.get(variant.id, 0.0), 2)
                    if qty <= 0:
                        continue
                    variant_values = [
                        f"{value.attribute_id.name}: {value.name}"
                        for value in variant.product_template_attribute_value_ids
                    ] or ["Biến thể mặc định"]
                    variant_meta = variant_meta_map.get(variant.id, {
                        "source_locations": set(),
                        "dest_locations": set(),
                        "scheduled_dates": set(),
                    })
                    sku_rows.append({
                        "id": variant.id,
                        "name": variant.display_name,
                        "sku": variant.default_code or "-",
                        "qty": qty,
                        "variant_values": variant_values,
                        "source_location_summary": ", ".join(sorted(variant_meta["source_locations"])),
                        "dest_location_summary": ", ".join(sorted(variant_meta["dest_locations"])),
                        "scheduled_date_summary": self._summarize_values(variant_meta["scheduled_dates"]),
                    })
                if not sku_rows:
                    continue
                source_locations = sorted(template_entry.pop("source_locations"))
                dest_locations = sorted(template_entry.pop("dest_locations"))
                scheduled_dates = template_entry.pop("scheduled_dates")
                template_entry["qty"] = round(template_entry["qty"], 2)
                template_entry["sku_count"] = len(sku_rows)
                template_entry["source_location_summary"] = ", ".join(source_locations)
                template_entry["dest_location_summary"] = ", ".join(dest_locations)
                template_entry["scheduled_date_summary"] = self._summarize_values(scheduled_dates)
                template_entry["skus"] = sku_rows
                product_rows.append(template_entry)

            rows.append({
                "id": picking.id,
                "name": picking.name,
                "origin": picking.origin or "-",
                "source_location": picking.location_id.complete_name,
                "dest_location": picking.location_dest_id.complete_name,
                "scheduled_date": self._format_datetime_value(picking.scheduled_date),
                "scheduled_date_summary": self._summarize_values({self._format_datetime_value(picking.scheduled_date)} if picking.scheduled_date else set()),
                "product_count": len(product_rows),
                "move_count": len(picking.move_ids.filtered(lambda record: record.state != "cancel" and record.product_uom_qty > 0)),
                "qty": round(sum(product["qty"] for product in product_rows), 2),
                "products": sorted(product_rows, key=lambda row: row["name"].lower()),
            })
        return rows

    def _build_receivable_transfer_rows(self, warehouse, picking_model):
        stock_location = warehouse.lot_stock_id
        if not stock_location:
            return []

        pending_states = ["confirmed", "assigned", "waiting", "partially_available"]
        pickings = picking_model.search([
            ("state", "in", pending_states),
            ("picking_type_code", "in", ["internal", "incoming"]),
            ("location_dest_id", "child_of", stock_location.id),
        ], order="scheduled_date asc, create_date asc, id asc")

        rows = []
        for picking in pickings:
            active_moves = picking.move_ids.filtered(
                lambda move: move.state not in ["done", "cancel"] and move.product_uom_qty > 0
            )
            if not active_moves:
                continue
            product_rows = self._build_receivable_transfer_product_rows(active_moves, scheduled_date=picking.scheduled_date)
            if not product_rows:
                continue
            rows.append({
                "id": picking.id,
                "name": picking.name,
                "origin": picking.origin or "-",
                "picking_type_code": picking.picking_type_code,
                "source_location": picking.location_id.complete_name,
                "dest_location": picking.location_dest_id.complete_name,
                "scheduled_date": self._format_datetime_value(picking.scheduled_date),
                "scheduled_date_summary": self._summarize_values(
                    {self._format_datetime_value(picking.scheduled_date)} if picking.scheduled_date else set()
                ),
                "source_name": picking.picking_type_id.warehouse_id.name or picking.partner_id.display_name or picking.location_id.display_name,
                "product_count": len(product_rows),
                "qty": round(sum(product["qty"] for product in product_rows), 2),
                "products_summary": self._summarize_values([product["name"] for product in product_rows]),
                "products": product_rows,
            })
        return rows

    @api.model
    def action_receive_transfer_to_warehouse(self, warehouse_id, picking_id):
        warehouse = self.env["stock.warehouse"].browse(int(warehouse_id or 0)).exists()
        picking = self.env["stock.picking"].browse(int(picking_id or 0)).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để nhận hàng.")
        if not picking:
            raise ValidationError("Không tìm thấy phiếu điều chuyển cần nhận.")
        if picking.picking_type_code not in ["internal", "incoming"]:
            raise ValidationError("Chỉ hỗ trợ nhận phiếu nhập hoặc điều chuyển đến kho.")
        if picking.state in ["done", "cancel"]:
            raise ValidationError("Phiếu này không còn ở trạng thái có thể nhận hàng.")

        stock_location = warehouse.lot_stock_id
        if not stock_location:
            raise ValidationError("Warehouse này chưa có stock location hợp lệ.")
        if not self.env["stock.location"].search_count([
            ("id", "=", picking.location_dest_id.id),
            ("id", "child_of", stock_location.id),
        ]):
            raise ValidationError("Phiếu này không đi đến warehouse đang chọn.")

        moves = picking.move_ids.filtered(
            lambda move: move.state not in ["done", "cancel"] and move.product_uom_qty > 0
        )
        if not moves:
            raise ValidationError("Phiếu này không có dòng sản phẩm hợp lệ để nhận hàng.")

        if picking.state == "draft":
            picking.action_confirm()
        picking.action_assign()
        moves.move_line_ids.unlink()
        move_line_values = []
        for move in moves:
            move_line_values.append({
                "picking_id": picking.id,
                "move_id": move.id,
                "product_id": move.product_id.id,
                "product_uom_id": move.product_uom.id,
                "quantity": move.product_uom_qty,
                "picked": True,
                "location_id": move.location_id.id,
                "location_dest_id": move.location_dest_id.id,
            })
        self.env["stock.move.line"].create(move_line_values)
        picking.with_context(skip_backorder=True, cancel_backorder=True).button_validate()

        return {
            "warehouse_id": warehouse.id,
            "picking_id": picking.id,
            "picking_name": picking.name,
        }

    def _get_internal_picking_type(self, warehouse, source_location, dest_location=None):
        domain = [
            ("code", "=", "internal"),
            ("warehouse_id", "=", warehouse.id),
        ]
        if source_location:
            domain.append(("default_location_src_id", "=", source_location.id))
        if dest_location:
            picking_type = self.env["stock.picking.type"].search(
                domain + [("default_location_dest_id", "=", dest_location.id)],
                limit=1,
            )
            if picking_type:
                return picking_type
        return self.env["stock.picking.type"].search(domain, limit=1)

    def _build_shelf_rows(self, warehouse, location_model, quant_model, product_model, move_model):
        shelf_rows = []
        stock_location = warehouse.lot_stock_id
        if not stock_location:
            return shelf_rows

        shelves = location_model.search([
            ("location_id", "=", stock_location.id),
            ("usage", "=", "internal"),
        ], order="name")
        for shelf in shelves:
            floor_rows = []
            floors = location_model.search([
                ("location_id", "=", shelf.id),
                ("usage", "=", "internal"),
            ], order="name")
            for floor in floors:
                floor_products = self._build_product_rows_for_location(
                    floor,
                    quant_model,
                    product_model,
                    floor_mode=True,
                )
                floor_rows.append({
                    "id": floor.id,
                    "name": floor.name,
                    "complete_name": floor.complete_name,
                    "qty": round(sum(product["qty"] for product in floor_products), 2),
                    "product_count": len(floor_products),
                    "products": floor_products,
                })

            shelf_products = self._build_product_rows_for_location(shelf, quant_model, product_model)
            related_moves = move_model.search_count([
                ("location_id", "child_of", shelf.id),
                ("state", "not in", ["cancel"]),
            ])
            pending_moves = move_model.search_count([
                ("location_id", "child_of", shelf.id),
                ("state", "in", ["confirmed", "assigned", "waiting", "partially_available"]),
            ])
            shelf_rows.append({
                "id": shelf.id,
                "name": shelf.name,
                "complete_name": shelf.complete_name,
                "active": shelf.active,
                "floor_count": len(floor_rows),
                "floors": floor_rows,
                "qty": round(sum(product["qty"] for product in shelf_products), 2),
                "product_count": len(shelf_products),
                "move_count": related_moves,
                "pending_move_count": pending_moves,
                "products": shelf_products,
            })
        return shelf_rows

    @api.model
    def action_create_storage_unit(self, values):
        values = values or {}
        warehouse = self.env["stock.warehouse"].browse(int(values.get("warehouse_id", 0))).exists()
        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để tạo kệ hoặc tầng.")

        location_model = self.env["stock.location"].with_context(active_test=False)
        stock_location = warehouse.lot_stock_id or warehouse.view_location_id
        if not stock_location:
            raise ValidationError("Warehouse chưa có stock location hợp lệ.")

        create_type = values.get("create_type")
        if create_type == "shelf":
            shelf_name = (values.get("shelf_name") or "").strip()
            if not shelf_name:
                raise ValidationError("Bạn cần nhập tên kệ.")

            existing_shelf = location_model.search([
                ("location_id", "=", stock_location.id),
                ("name", "=", shelf_name),
                ("usage", "=", "internal"),
            ], limit=1)
            if existing_shelf:
                raise ValidationError("Tên kệ đã tồn tại trong warehouse này. Vui lòng dùng tên khác.")

            shelf = location_model.create({
                "name": shelf_name,
                "location_id": stock_location.id,
                "usage": "internal",
                "company_id": warehouse.company_id.id,
                "active": True,
            })
            return {
                "warehouse_id": warehouse.id,
                "create_type": "shelf",
                "created_names": [shelf.name],
            }

        if create_type == "floor":
            shelf = location_model.browse(int(values.get("shelf_id", 0))).exists()
            floor_count = int(values.get("floor_count") or 0)
            if not shelf:
                raise ValidationError("Bạn cần chọn kệ trước khi tạo tầng.")
            if shelf.location_id.id != stock_location.id:
                raise ValidationError("Kệ được chọn không thuộc warehouse hiện tại.")
            if floor_count <= 0:
                raise ValidationError("Số tầng cần tạo phải lớn hơn 0.")

            existing_floors = location_model.search([
                ("location_id", "=", shelf.id),
                ("usage", "=", "internal"),
            ], order="name")
            start_number = max((self._extract_floor_number(floor.name) for floor in existing_floors), default=0) + 1
            created_names = []
            for floor_number in range(start_number, start_number + floor_count):
                floor_name = f"Tầng {floor_number}"
                if location_model.search_count([
                    ("location_id", "=", shelf.id),
                    ("name", "=", floor_name),
                    ("usage", "=", "internal"),
                ]):
                    continue
                location_model.create({
                    "name": floor_name,
                    "location_id": shelf.id,
                    "usage": "internal",
                    "company_id": warehouse.company_id.id,
                    "active": True,
                })
                created_names.append(floor_name)

            if not created_names:
                raise ValidationError("Không tạo được tầng mới. Vui lòng kiểm tra dữ liệu kệ.")
            return {
                "warehouse_id": warehouse.id,
                "create_type": "floor",
                "created_names": created_names,
                "shelf_name": shelf.name,
            }

        raise ValidationError("Loại tạo không hợp lệ. Chỉ hỗ trợ tạo kệ hoặc tạo tầng.")

    @api.model
    def action_assign_product_to_storage(self, values):
        values = values or {}
        warehouse = self.env["stock.warehouse"].browse(int(values.get("warehouse_id", 0))).exists()
        product = self.env["product.product"].browse(int(values.get("product_id", 0))).exists()
        shelf = self.env["stock.location"].browse(int(values.get("shelf_id", 0))).exists()
        floor = self.env["stock.location"].browse(int(values.get("floor_id", 0))).exists()
        quantity = float(values.get("quantity") or 0.0)

        if not warehouse:
            raise ValidationError("Không tìm thấy warehouse để đưa hàng vào kệ.")
        if not product:
            raise ValidationError("Không tìm thấy sản phẩm cần đưa vào kệ.")
        if product.tracking != "none":
            raise ValidationError("Dashboard hiện chỉ hỗ trợ sản phẩm không dùng lot/serial cho thao tác đưa vào kệ.")
        if quantity <= 0:
            raise ValidationError("Số lượng cần đưa vào kệ phải lớn hơn 0.")

        stock_location = warehouse.lot_stock_id
        target_location = floor or shelf
        if not stock_location or not target_location:
            raise ValidationError("Bạn cần chọn shelf hoặc floor đích.")
        if target_location.id == stock_location.id:
            raise ValidationError("Vị trí đích phải là shelf hoặc floor, không phải stock root.")
        if target_location.id not in self.env["stock.location"].search([
            ("id", "child_of", stock_location.id),
        ]).ids:
            raise ValidationError("Vị trí đích không thuộc warehouse đang chọn.")

        source_quants = self.env["stock.quant"].search([
            ("location_id", "=", stock_location.id),
            ("product_id", "=", product.id),
            ("quantity", ">", 0),
        ])
        available_qty = round(sum(source_quants.mapped("quantity")), 2)
        if quantity > available_qty:
            raise ValidationError(
                f"Số lượng khả dụng tại kho gốc chỉ còn {available_qty}. Không thể chuyển {quantity}."
            )

        picking_type = self._get_internal_picking_type(warehouse, stock_location, target_location)
        if not picking_type:
            raise ValidationError("Không tìm thấy picking type nội bộ phù hợp cho warehouse này.")

        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type.id,
            "location_id": stock_location.id,
            "location_dest_id": target_location.id,
            "origin": f"Dashboard putaway {product.display_name}",
        })
        move = self.env["stock.move"].create({
            "product_id": product.id,
            "product_uom": product.uom_id.id,
            "product_uom_qty": quantity,
            "location_id": stock_location.id,
            "location_dest_id": target_location.id,
            "picking_id": picking.id,
            "picking_type_id": picking_type.id,
            "company_id": warehouse.company_id.id,
            "origin": picking.origin,
            "reference": picking.name,
            "description_picking_manual": product.display_name,
        })
        move._action_confirm()
        move._action_assign()
        move.move_line_ids.unlink()
        self.env["stock.move.line"].create({
            "picking_id": picking.id,
            "move_id": move.id,
            "product_id": product.id,
            "product_uom_id": product.uom_id.id,
            "quantity": quantity,
            "picked": True,
            "location_id": stock_location.id,
            "location_dest_id": target_location.id,
        })
        picking.button_validate()

        return {
            "warehouse_id": warehouse.id,
            "picking_id": picking.id,
            "product_name": product.display_name,
            "qty": quantity,
            "target_name": target_location.complete_name,
        }

    @api.model
    def get_dashboard_data(self, warehouse_id=False):
        warehouse_model = self.env["stock.warehouse"]
        location_model = self.env["stock.location"]
        template_model = self.env["product.template"]
        product_model = self.env["product.product"]
        route_model = self.env["stock.route"]
        quant_model = self.env["stock.quant"]
        picking_model = self.env["stock.picking"]
        move_model = self.env["stock.move"]
        orderpoint_model = self.env["stock.warehouse.orderpoint"]
        module_model = self.env["ir.module.module"].sudo()
        category_model = self.env["product.category"]

        is_admin = self.env.user.has_group("base.group_system") or self.env.user.has_group("pili_inventory.group_pili_warehouse_all")
        allowed_warehouse_ids = self.env.user.group_ids.pili_warehouse_id.ids
        if is_admin:
            warehouse_domain = []
        elif allowed_warehouse_ids:
            warehouse_domain = [("id", "in", allowed_warehouse_ids)]
        else:
            warehouse_domain = [("id", "=", False)]
        warehouses = warehouse_model.search(warehouse_domain, order="name")
        selected_warehouse = self._get_default_warehouse(warehouses, warehouse_id)
        if not selected_warehouse:
            return {
                "generated_at": fields.Datetime.now(),
                "warehouse_options": [],
                "selected_warehouse_id": False,
            }

        stock_location = selected_warehouse.lot_stock_id
        role, supplier_names = self._get_warehouse_role(selected_warehouse)
        warehouse_domain = [("location_id", "child_of", stock_location.id)] if stock_location else []
        warehouse_quants = quant_model.search(warehouse_domain) if warehouse_domain else self.env["stock.quant"]
        total_on_hand = sum(warehouse_quants.mapped("quantity")) if warehouse_domain else 0.0
        total_reserved = sum(warehouse_quants.mapped("reserved_quantity")) if warehouse_domain else 0.0
        warehouse_products = self._build_product_rows_for_location(stock_location, quant_model, product_model) if stock_location else []
        inventory_count_rows = self._build_inventory_count_rows(selected_warehouse, quant_model)
        shelf_rows = self._build_shelf_rows(selected_warehouse, location_model, quant_model, product_model, move_model)
        unassigned_products = self._build_unassigned_product_rows(selected_warehouse, quant_model)
        pending_transfer_rows = self._build_pending_transfer_rows(selected_warehouse, picking_model)
        receivable_transfer_rows = self._build_receivable_transfer_rows(selected_warehouse, picking_model)
        reorder_rule_products = self._build_reorder_rule_products(selected_warehouse, quant_model, move_model, orderpoint_model)
        replenishment_rows = self._build_replenishment_rows(reorder_rule_products)
        low_stock_rows = replenishment_rows[:12] or [product for product in warehouse_products if product["qty"] <= 5][:12]
        total_floors = sum(shelf["floor_count"] for shelf in shelf_rows)

        pending_states = ["confirmed", "assigned", "waiting", "partially_available"]
        incoming_pickings = picking_model.search_count([
            ("state", "in", pending_states),
            ("picking_type_code", "=", "incoming"),
            ("picking_type_id.warehouse_id", "=", selected_warehouse.id),
        ])
        outgoing_pickings = picking_model.search_count([
            ("state", "in", pending_states),
            ("picking_type_code", "=", "outgoing"),
            ("picking_type_id.warehouse_id", "=", selected_warehouse.id),
        ])
        internal_pickings = picking_model.search_count([
            ("state", "in", pending_states),
            ("picking_type_code", "=", "internal"),
            ("picking_type_id.warehouse_id", "=", selected_warehouse.id),
        ])
        reordering_rules = orderpoint_model.search_count([("warehouse_id", "=", selected_warehouse.id)])
        location_count = location_model.search_count([
            ("id", "child_of", selected_warehouse.view_location_id.id),
            ("usage", "=", "internal"),
        ]) if selected_warehouse.view_location_id else 0

        route_rows = []
        product_template_ids = [row["template_id"] for row in warehouse_products]
        routes = route_model.search([], limit=8)
        for route in routes:
            route_rows.append({
                "id": route.id,
                "name": route.name,
                "product_count": template_model.search_count([
                    ("id", "in", product_template_ids),
                    ("route_ids", "in", route.id),
                ]) if product_template_ids else 0,
            })

        cost_method_rows = []
        cost_method_map = {}
        for category in category_model.search([]):
            if 'property_cost_method' in category._fields:
                method = category.property_cost_method or "unspecified"
            else:
                method = "unspecified"
            cost_method_map[method] = cost_method_map.get(method, 0) + 1
        for method, count in cost_method_map.items():
            cost_method_rows.append({
                "method": method,
                "count": count,
            })

        module_names = {
            "website_sale": "Website / Ecommerce",
            "point_of_sale": "POS",
            "odoo_shopee_connector": "Shopee",
            "tiktok_shop_integration": "TikTok Shop",
        }
        module_states = module_model.search_read(
            [("name", "in", list(module_names.keys()))],
            ["name", "state"],
        )
        state_map = {item["name"]: item["state"] for item in module_states}
        shopee_backends = self.env["shopee.backend"].search_count([]) if "shopee.backend" in self.env else 0
        tiktok_shops = self.env["tiktok.shop"].search_count([]) if "tiktok.shop" in self.env else 0
        connector_counts = {
            "website_sale": 1 if state_map.get("website_sale") == "installed" else 0,
            "point_of_sale": 1 if state_map.get("point_of_sale") == "installed" else 0,
            "odoo_shopee_connector": shopee_backends,
            "tiktok_shop_integration": tiktok_shops,
        }
        channel_rows = []
        for module_name, label in module_names.items():
            installed = state_map.get(module_name) == "installed"
            channel_rows.append({
                "name": label,
                "installed": installed,
                "status": "Đã cài" if installed else "Chưa cài",
                "configured": connector_counts.get(module_name, 0),
            })

        sale_orders = self.env["sale.order"].search_count([("state", "not in", ["cancel"])]) if "sale.order" in self.env else 0
        purchase_orders = self.env["purchase.order"].search_count([("state", "not in", ["cancel"])]) if "purchase.order" in self.env else 0
        checklist_rows = [
            {
                "step": "Nhập hàng PO -> Receive",
                "status": "Sẵn sàng" if purchase_orders else "Cần dữ liệu mẫu",
                "note": "Kiểm tra purchase order, phiếu nhận và cập nhật tồn thực tế.",
            },
            {
                "step": "Xuất bán đa kênh",
                "status": "Sẵn sàng" if sale_orders else "Cần dữ liệu mẫu",
                "note": "Bao gồm SO, ecommerce, POS và kết nối sàn.",
            },
            {
                "step": "Chuyển kho nội bộ",
                "status": "Sẵn sàng" if internal_pickings else "Chưa có giao dịch",
                "note": "Test điều chuyển giữa kho tổng và cửa hàng.",
            },
            {
                "step": "Kiểm kê tồn kho",
                "status": "Cấu hình được" if location_count else "Thiếu location nội bộ",
                "note": "Đảm bảo đội kho có thể kiểm kê và điều chỉnh chênh lệch.",
            },
            {
                "step": "Đồng bộ tồn đa kênh",
                "status": "Sẵn sàng" if any(channel["installed"] for channel in channel_rows) else "Thiếu kết nối",
                "note": "Theo dõi trạng thái website, POS, Shopee, TikTok Shop.",
            },
        ]

        warehouse_info = {
            "id": selected_warehouse.id,
            "name": selected_warehouse.name,
            "code": selected_warehouse.code,
            "active": selected_warehouse.active,
            "role": role,
            "stock_location_id": stock_location.id if stock_location else False,
            "stock_location": stock_location.display_name if stock_location else "-",
            "supplied_by": supplier_names,
            "can_transfer": bool(supplier_names),
            "on_hand": round(total_on_hand, 2),
            "reserved": round(total_reserved, 2),
            "shelf_count": len(shelf_rows),
            "floor_count": total_floors,
            "locations": self._build_location_tree_rows(location_model, selected_warehouse),
            "shelves": shelf_rows,
            "default_shelf_id": shelf_rows[0]["id"] if shelf_rows else False,
            "unassigned_products": unassigned_products,
            "unassigned_count": len(unassigned_products),
            "unassigned_qty": round(sum(row["qty"] for row in unassigned_products), 2),
            "pending_transfers": pending_transfer_rows,
            "pending_transfer_count": len(pending_transfer_rows),
            "receivable_transfers": receivable_transfer_rows,
            "receivable_transfer_count": len(receivable_transfer_rows),
            "inventory_count_products": inventory_count_rows,
            "inventory_count_product_count": len(inventory_count_rows),
            "reorder_rule_products": reorder_rule_products,
            "reorder_rule_product_count": len(reorder_rule_products),
            "replenishment_products": replenishment_rows,
            "replenishment_product_count": len(replenishment_rows),
        }

        return {
            "generated_at": fields.Datetime.now(),
            "warehouse_options": [
                {
                    "id": warehouse.id,
                    "name": warehouse.name,
                    "code": warehouse.code,
                    "role": self._get_warehouse_role(warehouse)[0],
                }
                for warehouse in warehouses
            ],
            "selected_warehouse_id": selected_warehouse.id,
            "selected_warehouse": warehouse_info,
            "summary": {
                "warehouse_count": len(warehouses),
                "location_count": location_count,
                "shelf_count": len(shelf_rows),
                "floor_count": total_floors,
                "template_count": len(warehouse_products),
                "variant_count": sum(product["sku_count"] for product in warehouse_products),
                "low_stock_count": len(low_stock_rows),
                "replenishment_needed_count": len(replenishment_rows),
                "incoming_count": incoming_pickings,
                "outgoing_count": outgoing_pickings,
                "internal_count": internal_pickings,
                "reordering_rule_count": reordering_rules,
                "total_on_hand": round(total_on_hand, 2),
                "total_reserved": round(total_reserved, 2),
                "unassigned_product_count": len(unassigned_products),
                "unassigned_qty": round(sum(row["qty"] for row in unassigned_products), 2),
            },
            "step_1": {
                "title": "Cấu trúc kho thực tế",
                "description": f"Đang hiển thị riêng warehouse {selected_warehouse.name}. Phần kệ/tầng được tạo qua panel thao tác thay vì hiện form trực tiếp trên dashboard.",
                "warehouse": warehouse_info,
            },
            "step_2": {
                "title": "Bước 2: Thiết kế cấu trúc kho",
                "warehouses": [{
                    "id": selected_warehouse.id,
                    "name": selected_warehouse.name,
                    "code": selected_warehouse.code,
                    "stock_location_id": stock_location.id if stock_location else False,
                    "stock_location": stock_location.display_name if stock_location else "-",
                    "on_hand": round(total_on_hand, 2),
                    "reserved": round(total_reserved, 2),
                }],
                "location_usage": self._get_location_usage_rows(location_model, selected_warehouse.view_location_id),
            },
            "step_3": {
                "title": "Bước 3: Quản lý sản phẩm và SKU",
                "routes": route_rows,
                "low_stock": low_stock_rows,
            },
            "step_4": {
                "title": "Bước 4: Cấu hình tồn kho và vận hành",
                "operations": [
                    {"label": "Phiếu nhập chờ xử lý", "value": incoming_pickings},
                    {"label": "Phiếu xuất chờ xử lý", "value": outgoing_pickings},
                    {"label": "Điều chuyển nội bộ", "value": internal_pickings},
                    {"label": "Reordering Rules", "value": reordering_rules},
                    {"label": "Tổng số kệ", "value": len(shelf_rows)},
                    {"label": "Tổng số tầng", "value": total_floors},
                ],
                "cost_methods": cost_method_rows,
            },
            "step_5": {
                "title": "Bước 5: Tích hợp bán hàng đa kênh",
                "channels": channel_rows,
            },
            "step_6": {
                "title": "Báo cáo và phân tích kho",
                "warehouse_rows": [{
                    "id": selected_warehouse.id,
                    "name": selected_warehouse.name,
                    "on_hand": round(total_on_hand, 2),
                    "reserved": round(total_reserved, 2),
                }],
                "low_stock_rows": low_stock_rows,
            },
            "step_7": {
                "title": "Bước 7: UAT và đào tạo người dùng",
                "checklist": checklist_rows,
            },
            "charts": {
                "shelf_stock": {
                    "labels": [shelf["name"] for shelf in shelf_rows],
                    "on_hand": [shelf["qty"] for shelf in shelf_rows],
                    "products": [shelf["product_count"] for shelf in shelf_rows],
                },
                "shelf_orders": {
                    "labels": [shelf["name"] for shelf in shelf_rows],
                    "moves": [shelf["move_count"] for shelf in shelf_rows],
                    "pending": [shelf["pending_move_count"] for shelf in shelf_rows],
                },
            },
        }
