# -*- coding: utf-8 -*-
from urllib.parse import urlencode

from odoo import _, fields
from odoo.exceptions import UserError

from .tiktok_client import TikTokAPIClient


class TikTokService:
    """Service-layer facade for TikTok connector operations."""

    AUTHORIZE_BASE_URL = "https://services.tiktokshop.com/open/authorize"

    def __init__(self, env, config, shop=None):
        self.env = env
        self.config = config
        self.shop = shop

    def get_client(self):
        return TikTokAPIClient.from_config(
            self.env,
            self.config,
            shop=self.shop,
        )

    def generate_authorization_url(self):
        state = self.config._build_oauth_state_value()
        if not self.config.app_key or not self.config.callback_url or not state:
            return False
        query = urlencode(
            {
                "app_key": self.config.app_key,
                "redirect_uri": self.config.callback_url,
                "state": state,
            }
        )
        return "%s?%s" % (self.AUTHORIZE_BASE_URL, query)

    def get_authorized_shops(self, params=None):
        response = self.get_client().request(
            "GET",
            "/authorization/202309/shops",
            params=params,
        )
        return response.get("data", {}).get("shops", [])

    def sync_authorized_shops(self):
        shops_payload = self.get_authorized_shops()
        created_count = 0
        updated_count = 0
        synced_shops = self.env["tiktok.shop"]
        for shop_payload in shops_payload:
            shop, was_created = self._upsert_shop_from_authorized_payload(shop_payload)
            synced_shops |= shop
            if was_created:
                created_count += 1
            else:
                updated_count += 1
        result = {
            "created": created_count,
            "updated": updated_count,
            "shops": synced_shops,
        }
        self._log_shop_sync_result(result, shops_payload)
        return result

    def search_products(self, body=None, params=None):
        response = self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=self.shop).get_client().request(
                "POST",
                "/product/202309/products/search",
                params=params,
                body=body or {},
            ),
            shop=self.shop,
        )
        data = response.get("data", {})
        return {
            "products": data.get("products", []),
            "next_page_token": data.get("next_page_token", ""),
            "raw_response": response,
        }

    def get_product(self, product_id, params=None):
        params = dict(params or {})
        response = self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=self.shop).get_client().request(
                "GET",
                "/product/202309/products/%s" % product_id,
                params=dict({"shop_cipher": self.shop.shop_cipher}, **params),
            ),
            shop=self.shop,
        )
        return {
            "product": response.get("data", {}),
            "raw_response": response,
        }

    def upload_product_image(self, shop, image_binary, filename=None, mimetype=None):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().upload_product_image(
                image_binary=image_binary,
                filename=filename,
                mimetype=mimetype,
            ),
            shop=shop,
        )

    def create_product(self, shop, payload, save_as_draft=True, listing_mode=None):
        normalized_payload = dict(payload or {})
        if listing_mode:
            save_as_draft = listing_mode == "draft"
        if save_as_draft:
            normalized_payload["save_mode"] = "AS_DRAFT"
        else:
            normalized_payload.pop("save_mode", None)
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().create_product(normalized_payload),
            shop=shop,
        )

    def edit_product(self, shop, product_id, payload):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().edit_product(product_id, payload),
            shop=shop,
        )

    def partial_edit_product(self, shop, product_id, payload):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().partial_edit_product(product_id, payload),
            shop=shop,
        )

    def activate_product(self, shop, product_id):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().activate_product(product_id),
            shop=shop,
        )

    def deactivate_product(self, shop, product_id):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().deactivate_product(product_id),
            shop=shop,
        )

    def delete_product(self, shop, product_id):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().delete_product(product_id),
            shop=shop,
        )

    def recover_product(self, shop, product_id):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().recover_product(product_id),
            shop=shop,
        )

    def update_inventory(self, shop, product_id, payload):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().update_inventory(product_id, payload),
            shop=shop,
        )

    def update_price(self, shop, product_id, payload):
        return self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=shop).get_client().update_price(product_id, payload),
            shop=shop,
        )

    def parse_product_status(self, response):
        product_data = response.get("product", {}) if isinstance(response, dict) else {}
        raw_status = self._extract_product_status(product_data) or False
        audit_status = self._extract_audit_status(product_data) or False
        reject_reason = self._extract_reject_reason(product_data)
        normalized_state = self._map_tiktok_product_state(raw_status, audit_status, reject_reason)
        return {
            "state": normalized_state,
            "raw_status": raw_status,
            "audit_status": audit_status,
            "reject_reason": reject_reason,
            "product_data": product_data,
        }

    def sync_category_tree(self, shop):
        response = TikTokService(self.env, self.config, shop=shop).get_client().request(
            "GET",
            "/product/202309/categories",
            params={"shop_cipher": shop.shop_cipher},
        )
        categories = response.get("data", {}).get("categories", [])
        categories_by_tiktok_id = {}
        for payload in categories:
            category = self._upsert_category(shop, payload)
            categories_by_tiktok_id[str(payload.get("id"))] = category
        for payload in categories:
            parent_id = str(payload.get("parent_id") or "")
            if parent_id and parent_id in categories_by_tiktok_id:
                categories_by_tiktok_id[str(payload.get("id"))].parent_id = categories_by_tiktok_id[parent_id]
        return {
            "count": len(categories_by_tiktok_id),
            "categories": self.env["tiktok.category"].browse([cat.id for cat in categories_by_tiktok_id.values()]),
        }

    def sync_category_attributes(self, category):
        return self.sync_attributes_for_category(category.shop_id, category)

    def check_listing_prerequisites(self, category):
        rule = self.sync_category_rules_for_category(category.shop_id, category)
        if rule:
            return self._deserialize_json_payload(rule.raw_data)
        return {}

    def sync_attributes_for_category(self, shop, category):
        if not category.is_leaf or not category.is_available:
            return self.env["tiktok.attribute"]
        response = TikTokService(self.env, self.config, shop=shop).get_client().request(
            "GET",
            "/product/202309/categories/%s/attributes" % category.tiktok_category_id,
            params={"shop_cipher": shop.shop_cipher},
        )
        attributes = response.get("data", {}).get("attributes", [])
        synced_attributes = self.env["tiktok.attribute"]
        synced_attribute_ids = []
        for payload in attributes:
            attribute = self._upsert_category_attribute(category, payload)
            synced_attributes |= attribute
            synced_attribute_ids.append(attribute.id)
        stale_attributes = category.attribute_ids.filtered(lambda item: item.id not in synced_attribute_ids)
        if stale_attributes:
            stale_attributes.write({"active": False})
            stale_attributes.mapped("value_ids").write({"active": False})
        category.write({"last_attribute_sync_at": fields.Datetime.now()})
        return synced_attributes

    def sync_attributes_for_categories(self, shop, categories=None):
        categories = categories or self._get_syncable_categories(shop)
        synced_categories = 0
        synced_attributes = self.env["tiktok.attribute"]
        errors = []
        for category in categories:
            try:
                synced_attributes |= self.sync_attributes_for_category(shop, category)
                synced_categories += 1
            except UserError as err:
                errors.append(
                    {
                        "category_id": category.id,
                        "tiktok_category_id": category.tiktok_category_id,
                        "message": str(err),
                    }
                )
                self._log_business_error(
                    name="Sync Category Attributes",
                    endpoint="/product/202309/categories/%s/attributes" % category.tiktok_category_id,
                    shop=shop,
                    request_payload={
                        "shop_cipher": shop.shop_cipher,
                        "category_id": category.tiktok_category_id,
                    },
                    error_message=str(err),
                )
        return {
            "synced_categories": synced_categories,
            "error_count": len(errors),
            "errors": errors,
            "attributes": synced_attributes,
        }

    def sync_category_rules_for_category(self, shop, category):
        if not category.is_leaf or not category.is_available:
            return self.env["tiktok.category.rule"]
        response = TikTokService(self.env, self.config, shop=shop).get_client().request(
            "GET",
            "/product/202309/categories/%s/rules" % category.tiktok_category_id,
            params={"shop_cipher": shop.shop_cipher},
        )
        rule_payload = response.get("data", {})
        rule = self._upsert_category_rule(category, rule_payload)
        category.write({"last_rule_sync_at": fields.Datetime.now()})
        return rule

    def sync_category_rules_for_categories(self, shop, categories=None):
        categories = categories or self._get_syncable_categories(shop)
        synced_categories = 0
        synced_rules = self.env["tiktok.category.rule"]
        errors = []
        for category in categories:
            try:
                synced_rules |= self.sync_category_rules_for_category(shop, category)
                synced_categories += 1
            except UserError as err:
                errors.append(
                    {
                        "category_id": category.id,
                        "tiktok_category_id": category.tiktok_category_id,
                        "message": str(err),
                    }
                )
                self._log_business_error(
                    name="Sync Category Rules",
                    endpoint="/product/202309/categories/%s/rules" % category.tiktok_category_id,
                    shop=shop,
                    request_payload={
                        "shop_cipher": shop.shop_cipher,
                        "category_id": category.tiktok_category_id,
                    },
                    error_message=str(err),
                )
        return {
            "synced_categories": synced_categories,
            "error_count": len(errors),
            "errors": errors,
            "rules": synced_rules,
        }

    def sync_warehouses(self, shop):
        response = TikTokService(self.env, self.config, shop=shop).get_client().request(
            "GET",
            "/logistics/202309/warehouses",
            params={"shop_cipher": shop.shop_cipher},
        )
        warehouses_payload = response.get("data", {}).get("warehouses") or response.get("data", {}).get(
            "warehouse_list", []
        )
        synced_warehouses = self.env["tiktok.warehouse"]
        synced_ids = []
        for payload in warehouses_payload:
            warehouse = self._upsert_warehouse(shop, payload)
            synced_warehouses |= warehouse
            synced_ids.append(warehouse.id)
        stale_warehouses = shop.warehouse_ids.filtered(lambda item: item.id not in synced_ids)
        if stale_warehouses:
            stale_warehouses.write({"active": False})
        return {
            "count": len(synced_ids),
            "warehouses": synced_warehouses,
        }

    def search_orders(self, body=None, params=None):
        request_params = dict(params or {})
        if self.shop and self.shop.shop_cipher:
            request_params.setdefault("shop_cipher", self.shop.shop_cipher)
        response = self._call_with_token_retry(
            lambda: TikTokService(self.env, self.config, shop=self.shop).get_client().request(
                "POST",
                "/order/202309/orders/search",
                params=request_params,
                body=body or {},
            ),
            shop=self.shop,
        )
        return self.parse_order_list_response(response)

    def get_order_detail(self, shop, order_ids):
        order_ids = [str(order_id) for order_id in (order_ids or []) if order_id]
        if not order_ids:
            return {"orders": [], "raw_response": {}}

        def _request_with(param_name):
            return self._call_with_token_retry(
                lambda: TikTokService(self.env, self.config, shop=shop).get_client().request(
                    "GET",
                    "/order/202309/orders",
                    params={
                        "shop_cipher": shop.shop_cipher,
                        param_name: ",".join(order_ids),
                    },
                ),
                shop=shop,
            )

        try:
            response = _request_with("ids")
        except UserError:
            response = _request_with("order_ids")
        return self.parse_order_detail_response(response)

    def parse_order_list_response(self, response):
        data = response.get("data", {}) if isinstance(response, dict) else {}
        return {
            "orders": data.get("orders", []) or data.get("order_list", []) or [],
            "next_page_token": data.get("next_page_token", "") or data.get("cursor", "") or "",
            "raw_response": response,
        }

    def parse_order_detail_response(self, response):
        data = response.get("data", {}) if isinstance(response, dict) else {}
        orders = data.get("orders") or data.get("order_list") or []
        if not orders and any(key in data for key in ("id", "order_id")):
            orders = [data]
        return {
            "orders": orders,
            "raw_response": response,
        }

    def map_tiktok_order_status(self, status):
        normalized = str(status or "").upper()
        mapping = {
            "UNPAID": "unpaid",
            "ON_HOLD": "on_hold",
            "AWAITING_SHIPMENT": "awaiting_shipment",
            "AWAITING_COLLECTION": "awaiting_shipment",
            "PARTIALLY_SHIPPING": "partially_shipping",
            "PARTIALLY_DELIVERED": "partially_shipping",
            "IN_TRANSIT": "in_transit",
            "DELIVERED": "delivered",
            "COMPLETED": "completed",
            "CANCELLED": "cancelled",
            "CANCELED": "cancelled",
        }
        return mapping.get(normalized, "error")

    def build_order_search_params(self, shop, since, cursor=None, until=None, status=None, page_size=None):
        del shop
        payload = {
            "sort_field": "update_time",
            "page_size": max(1, int(page_size or 50)),
        }
        if since:
            payload["update_time_ge"] = self._format_tiktok_datetime(since)
        if until:
            payload["update_time_lt"] = self._format_tiktok_datetime(until)
        if cursor:
            payload["page_token"] = cursor
        if status:
            payload["order_status"] = status
        return payload

    def mask_sensitive_order_data(self, data):
        return self.get_client()._mask_sensitive_data(data)

    def sync_orders_for_shop(
        self,
        shop,
        since=None,
        until=None,
        status=None,
        limit=None,
        force_update_existing=False,
        create_missing_orders=True,
        manual=False,
    ):
        summary = {"created": 0, "updated": 0, "skipped": 0, "errors": 0}
        if shop.state != "authorized":
            raise UserError(_("TikTok shop %s is not authorized.") % shop.display_name)
        since_value = since or self._compute_order_sync_since(shop)
        batch_size = max(1, int(limit or shop.order_sync_batch_size or 50))
        page_token = False if manual else (shop.last_order_cursor or False)
        processed = 0
        latest_sync_anchor = since_value
        while True:
            body = self.build_order_search_params(
                shop,
                since=since_value,
                cursor=page_token,
                until=until,
                status=status or shop.order_sync_status_filter or False,
                page_size=min(batch_size, max(1, batch_size - processed) if batch_size else 50),
            )
            search_result = self.search_orders(body=body)
            order_rows = search_result["orders"]
            page_token = search_result["next_page_token"] or False
            order_ids = [self._extract_order_id(order_row) for order_row in order_rows if self._extract_order_id(order_row)]
            if order_ids:
                detail_result = self.get_order_detail(shop, order_ids)
                order_details = detail_result["orders"]
            else:
                order_details = []
            for order_data in order_details:
                processed += 1
                try:
                    result = self._process_tiktok_order(
                        shop,
                        order_data,
                        force_update_existing=force_update_existing,
                        create_missing_orders=create_missing_orders,
                    )
                    summary[result] += 1
                except UserError as err:
                    summary["errors"] += 1
                    self._log_order_processing_error(shop, order_data, str(err))
                latest_update_time = self._extract_order_update_time(order_data) or self._extract_order_create_time(order_data)
                if latest_update_time:
                    latest_sync_anchor = max(filter(None, [latest_sync_anchor, latest_update_time]))
                if processed >= batch_size:
                    page_token = False
                    break
            if not page_token or processed >= batch_size:
                break
        shop.write(
            {
                "last_order_sync_at": latest_sync_anchor or fields.Datetime.now(),
                "last_order_cursor": page_token or False,
            }
        )
        return summary

    def sync_existing_order_binding(self, binding):
        binding.ensure_one()
        detail_result = self.get_order_detail(binding.shop_id, [binding.tiktok_order_id])
        if not detail_result["orders"]:
            raise UserError(_("TikTok order %s was not returned by Get Order Detail.") % binding.tiktok_order_id)
        self._process_tiktok_order(binding.shop_id, detail_result["orders"][0], force_update_existing=True)
        return binding

    def reprocess_order_binding(self, binding):
        binding.ensure_one()
        raw_payload = self._deserialize_json_payload(binding.raw_order_json)
        if not raw_payload:
            raise UserError(_("Raw order JSON is missing on this binding."))
        self._process_tiktok_order(binding.shop_id, raw_payload, force_update_existing=True)
        return binding

    def create_sale_order_for_binding(self, binding):
        binding.ensure_one()
        raw_payload = self._deserialize_json_payload(binding.raw_order_json)
        if not raw_payload:
            raise UserError(_("Raw order JSON is missing on this binding."))
        self._create_or_update_sale_order_from_tiktok(binding.shop_id, binding, raw_payload, force_update_existing=True)
        return binding.sale_order_id

    def ship_package(self, package_id, body=None, params=None):
        if not package_id:
            raise UserError("TikTok package ID is required.")
        response = self.get_client().request(
            "POST",
            "/fulfillment/202309/packages/%s/ship" % package_id,
            params=params,
            body=body or {},
        )
        return response.get("data", {})

    def import_products_for_shop(self, shop, filters=None):
        Batch = self.env["tiktok.product.import.batch"]
        batch = Batch.create(
            {
                "shop_id": shop.id,
                "state": "running",
                "started_at": fields.Datetime.now(),
            }
        )
        response_pages = []
        stats = {
            "products": 0,
            "created_bindings": 0,
            "updated_bindings": 0,
            "matched_skus": 0,
            "unmatched_skus": 0,
            "errors": 0,
        }
        try:
            products = self._search_tiktok_products(shop, filters=filters, response_pages=response_pages)
            batch.raw_response = self._serialize_payload_for_business_log(response_pages)
            for product_row in products:
                stats["products"] += 1
                try:
                    product_data = self._get_tiktok_product_detail(shop, self._extract_product_id(product_row))
                    result = self._process_tiktok_product(shop, product_data, batch)
                    stats["created_bindings"] += result.get("created_bindings", 0)
                    stats["updated_bindings"] += result.get("updated_bindings", 0)
                    stats["matched_skus"] += result.get("matched_skus", 0)
                    stats["unmatched_skus"] += result.get("unmatched_skus", 0)
                except Exception as err:
                    stats["errors"] += 1
                    self._append_batch_log(
                        batch,
                        _("Product %(product)s import failed: %(error)s")
                        % {"product": self._extract_product_id(product_row), "error": err},
                    )
            batch.write(
                {
                    "state": "done" if not stats["errors"] else "error",
                    "finished_at": fields.Datetime.now(),
                    "total_products": stats["products"],
                    "created_bindings": stats["created_bindings"],
                    "updated_bindings": stats["updated_bindings"],
                    "matched_skus": stats["matched_skus"],
                    "unmatched_skus": stats["unmatched_skus"],
                    "error_count": stats["errors"],
                }
            )
        except Exception as err:
            batch.write(
                {
                    "state": "error",
                    "finished_at": fields.Datetime.now(),
                    "error_count": batch.error_count + 1,
                    "log": self._append_log_message(batch.log, _("Batch failed: %s") % err),
                }
            )
        return batch

    def _search_tiktok_products(self, shop, filters=None, response_pages=None):
        products = []
        page_token = ""
        filters = dict(filters or {})
        response_pages = response_pages if response_pages is not None else []
        while True:
            body = dict(filters)
            body.setdefault("page_size", 50)
            if page_token:
                body["page_token"] = page_token
            payload = self.search_products(body=body)
            response_pages.append(payload.get("raw_response"))
            products.extend(payload.get("products", []))
            page_token = payload.get("next_page_token")
            if not page_token:
                break
        return products

    def _get_tiktok_product_detail(self, shop, product_id):
        del shop
        return self.get_product(product_id).get("product", {})

    def _process_tiktok_product(self, shop, product_data, batch):
        binding = self._find_existing_product_binding(shop, product_data)
        if binding:
            return self._update_existing_binding_from_import(binding, product_data, batch)
        match_result = self._match_product_by_skus(shop, product_data)
        if not match_result.get("matched_template"):
            unmatched_skus = 0
            for sku_result in match_result.get("sku_matches", []):
                self._create_import_line(
                    batch,
                    product_data,
                    sku_result["sku_data"],
                    state="need_mapping",
                    error=sku_result.get("error"),
                    matched_product=sku_result.get("matched_product"),
                    match_method=sku_result.get("match_method") or "none",
                    match_confidence=sku_result.get("match_confidence", 0.0),
                )
                unmatched_skus += 1
            return {
                "created_bindings": 0,
                "updated_bindings": 0,
                "matched_skus": 0,
                "unmatched_skus": unmatched_skus,
            }
        binding, was_created = self._create_or_update_product_binding(shop, product_data, match_result["matched_template"])
        matched_skus = 0
        unmatched_skus = 0
        for sku_result in match_result.get("sku_matches", []):
            matched_product = sku_result.get("matched_product")
            if not matched_product:
                self._create_import_line(
                    batch,
                    product_data,
                    sku_result["sku_data"],
                    state="need_mapping",
                    error=sku_result.get("error"),
                    matched_product=sku_result.get("matched_product"),
                    match_method=sku_result.get("match_method") or "none",
                    match_confidence=sku_result.get("match_confidence", 0.0),
                    product_binding=binding,
                )
                unmatched_skus += 1
                continue
            sku_binding = self._create_or_update_sku_binding(binding, sku_result["sku_data"], matched_product)
            self._create_import_line(
                batch,
                product_data,
                sku_result["sku_data"],
                state="imported",
                matched_product=matched_product,
                match_method=sku_result.get("match_method") or "seller_sku",
                match_confidence=sku_result.get("match_confidence", 1.0),
                product_binding=binding,
                sku_binding=sku_binding,
            )
            matched_skus += 1
        return {
            "created_bindings": 1 if was_created else 0,
            "updated_bindings": 0 if was_created else 1,
            "matched_skus": matched_skus,
            "unmatched_skus": unmatched_skus,
        }

    def _find_existing_product_binding(self, shop, product_data):
        product_id = self._extract_product_id(product_data)
        if not product_id:
            return self.env["tiktok.product.binding"]
        return self.env["tiktok.product.binding"].search(
            [("shop_id", "=", shop.id), ("tiktok_product_id", "=", product_id)],
            limit=1,
        )

    def _match_product_by_skus(self, shop, product_data):
        sku_matches = []
        matched_templates = set()
        for sku_data in self._extract_product_skus(product_data):
            sku_match = self._match_tiktok_sku_to_odoo_product(shop, sku_data)
            sku_matches.append(sku_match)
            if sku_match.get("matched_product"):
                matched_templates.add(sku_match["matched_product"].product_tmpl_id.id)
        if not sku_matches:
            return {"matched_template": False, "sku_matches": []}
        if any(not item.get("matched_product") for item in sku_matches):
            return {"matched_template": False, "sku_matches": sku_matches}
        if len(matched_templates) != 1:
            error = _("TikTok product SKUs matched multiple Odoo templates.")
            for item in sku_matches:
                item["error"] = error
            return {"matched_template": False, "sku_matches": sku_matches}
        matched_template = self.env["product.template"].browse(list(matched_templates)[0])
        return {"matched_template": matched_template, "sku_matches": sku_matches}

    def _match_tiktok_sku_to_odoo_product(self, shop, sku_data):
        sku_id = self._extract_tiktok_sku_id(sku_data)
        if sku_id:
            existing_sku = self.env["tiktok.sku.binding"].search(
                [("shop_id", "=", shop.id), ("tiktok_sku_id", "=", sku_id)],
                limit=1,
            )
            if existing_sku:
                return {
                    "sku_data": sku_data,
                    "matched_product": existing_sku.product_id,
                    "match_method": "existing_binding",
                    "match_confidence": 1.0,
                }
        seller_sku = self._extract_seller_sku(sku_data)
        if seller_sku:
            seller_matches = self.env["product.product"].search([("default_code", "=", seller_sku)])
            if len(seller_matches) == 1:
                return {
                    "sku_data": sku_data,
                    "matched_product": seller_matches[:1],
                    "match_method": "seller_sku",
                    "match_confidence": 1.0,
                }
            if len(seller_matches) > 1:
                return {
                    "sku_data": sku_data,
                    "matched_product": False,
                    "match_method": "none",
                    "match_confidence": 0.0,
                    "error": _("Seller SKU %s matched multiple Odoo variants.") % seller_sku,
                }
        barcode = self._extract_barcode(sku_data)
        if barcode:
            barcode_matches = self.env["product.product"].search([("barcode", "=", barcode)])
            if len(barcode_matches) == 1:
                return {
                    "sku_data": sku_data,
                    "matched_product": barcode_matches[:1],
                    "match_method": "barcode",
                    "match_confidence": 0.8,
                }
            if len(barcode_matches) > 1:
                return {
                    "sku_data": sku_data,
                    "matched_product": False,
                    "match_method": "none",
                    "match_confidence": 0.0,
                    "error": _("Barcode %s matched multiple Odoo variants.") % barcode,
                }
        return {
            "sku_data": sku_data,
            "matched_product": False,
            "match_method": "none",
            "match_confidence": 0.0,
            "error": _("No confident Odoo variant match was found for TikTok SKU %s.") % (seller_sku or sku_id or ""),
        }

    def _create_or_update_product_binding(self, shop, product_data, matched_template):
        product_id = self._extract_product_id(product_data)
        category_external_id = self._extract_category_external_id(product_data)
        category = self.env["tiktok.category"].search(
            [("shop_id", "=", shop.id), ("tiktok_category_id", "=", category_external_id)],
            limit=1,
        )
        binding = self._find_existing_product_binding(shop, product_data)
        was_created = False
        if not binding:
            binding = self.env["tiktok.product.binding"].search(
                [("shop_id", "=", shop.id), ("product_tmpl_id", "=", matched_template.id)],
                limit=1,
            )
            if binding and binding.tiktok_product_id and binding.tiktok_product_id != product_id:
                raise UserError(
                    _("Odoo product %s is already linked to another TikTok product.")
                    % matched_template.display_name
                )
        values = {
            "shop_id": shop.id,
            "product_tmpl_id": matched_template.id,
            "tiktok_product_id": product_id,
            "tiktok_category_id": category.id if category else False,
            "tiktok_title": self._extract_product_title(product_data),
            "tiktok_status": self._extract_product_status(product_data),
            "audit_status": self._extract_audit_status(product_data),
            "state": self._map_tiktok_product_state(
                self._extract_product_status(product_data),
                self._extract_audit_status(product_data),
                self._extract_reject_reason(product_data),
            ),
            "sync_status": "synced",
            "last_tiktok_product_data": self._serialize_payload_for_business_log(product_data),
            "last_import_at": fields.Datetime.now(),
            "last_status_sync_at": fields.Datetime.now(),
            "last_import_error": False,
            "tiktok_raw_status": self._extract_product_status(product_data),
            "tiktok_audit_status": self._extract_audit_status(product_data),
            "tiktok_reject_reason": self._extract_reject_reason(product_data),
            "import_state": "imported",
            "sync_state": "synced",
        }
        if binding:
            if binding.shop_id.id == values["shop_id"]:
                values.pop("shop_id")
            if binding.product_tmpl_id.id == values["product_tmpl_id"]:
                values.pop("product_tmpl_id")
            if binding.tiktok_category_id.id == (category.id if category else False):
                values.pop("tiktok_category_id")
            binding.write(values)
        else:
            binding = self.env["tiktok.product.binding"].create(values)
            was_created = True
        return binding, was_created

    def _create_or_update_sku_binding(self, binding, sku_data, matched_product):
        sku_id = self._extract_tiktok_sku_id(sku_data)
        existing_by_sku = (
            self.env["tiktok.sku.binding"].search(
                [("shop_id", "=", binding.shop_id.id), ("tiktok_sku_id", "=", sku_id)],
                limit=1,
            )
            if sku_id
            else self.env["tiktok.sku.binding"]
        )
        if existing_by_sku and existing_by_sku.product_id != matched_product:
            raise UserError(_("TikTok SKU %s is already linked to another Odoo variant.") % sku_id)
        sku_binding = existing_by_sku or self.env["tiktok.sku.binding"].search(
            [("product_binding_id", "=", binding.id), ("product_id", "=", matched_product.id)],
            limit=1,
        )
        values = {
            "product_binding_id": binding.id,
            "product_id": matched_product.id,
            "tiktok_sku_id": sku_id,
            "seller_sku": self._extract_seller_sku(sku_data),
            "barcode": self._extract_barcode(sku_data),
            "last_tiktok_sku_data": self._serialize_payload_for_business_log(sku_data),
            "import_state": "imported",
            "last_import_error": False,
            "last_error_message": False,
            "last_sync_at": fields.Datetime.now(),
        }
        price_amount = self._extract_price_amount(sku_data)
        qty = self._extract_inventory_qty(sku_data)
        if price_amount is not None:
            values["last_synced_price"] = price_amount
        if qty is not None:
            values["last_synced_qty"] = qty
        if sku_binding:
            sku_binding.write(values)
        else:
            sku_binding = self.env["tiktok.sku.binding"].create(values)
        return sku_binding

    def _create_import_line(
        self,
        batch,
        product_data,
        sku_data,
        state,
        error=None,
        matched_product=None,
        match_method="none",
        match_confidence=0.0,
        product_binding=None,
        sku_binding=None,
    ):
        product_id = self._extract_product_id(product_data)
        sku_id = self._extract_tiktok_sku_id(sku_data)
        line_domain = [("batch_id", "=", batch.id), ("tiktok_product_id", "=", product_id)]
        line_domain.append(("tiktok_sku_id", "=", sku_id or False))
        line = self.env["tiktok.product.import.line"].search(line_domain, limit=1)
        values = {
            "batch_id": batch.id,
            "shop_id": batch.shop_id.id,
            "tiktok_product_id": product_id,
            "tiktok_sku_id": sku_id or False,
            "seller_sku": self._extract_seller_sku(sku_data),
            "barcode": self._extract_barcode(sku_data),
            "tiktok_title": self._extract_product_title(product_data),
            "tiktok_variant_name": self._extract_variant_name(sku_data),
            "matched_product_tmpl_id": matched_product.product_tmpl_id.id if matched_product else False,
            "matched_product_id": matched_product.id if matched_product else False,
            "product_binding_id": product_binding.id if product_binding else False,
            "sku_binding_id": sku_binding.id if sku_binding else False,
            "match_method": match_method or "none",
            "match_confidence": match_confidence,
            "state": state,
            "raw_product_data": self._serialize_payload_for_business_log(product_data),
            "raw_sku_data": self._serialize_payload_for_business_log(sku_data),
            "error": error,
        }
        if line:
            line.write(values)
        else:
            line = self.env["tiktok.product.import.line"].create(values)
        return line

    def _apply_manual_mapping(self, import_line):
        import_line.ensure_one()
        matched_product = import_line.matched_product_id
        product_data = self._deserialize_json_payload(import_line.raw_product_data)
        sku_data = self._deserialize_json_payload(import_line.raw_sku_data)
        binding = import_line.product_binding_id or self._find_existing_product_binding(import_line.shop_id, product_data)
        if not binding:
            binding, _was_created = self._create_or_update_product_binding(
                import_line.shop_id,
                product_data,
                matched_product.product_tmpl_id,
            )
        sku_binding = self._create_or_update_sku_binding(binding, sku_data, matched_product)
        import_line.write(
            {
                "matched_product_tmpl_id": matched_product.product_tmpl_id.id,
                "product_binding_id": binding.id,
                "sku_binding_id": sku_binding.id,
                "match_method": "manual",
                "match_confidence": 1.0,
                "state": "imported",
                "error": False,
            }
        )
        return sku_binding

    def _update_existing_binding_from_import(self, binding, product_data, batch):
        binding, _was_created = self._create_or_update_product_binding(
            binding.shop_id,
            product_data,
            binding.product_tmpl_id,
        )
        matched_skus = 0
        unmatched_skus = 0
        for sku_data in self._extract_product_skus(product_data):
            sku_binding = self.env["tiktok.sku.binding"].search(
                [("product_binding_id", "=", binding.id), ("tiktok_sku_id", "=", self._extract_tiktok_sku_id(sku_data))],
                limit=1,
            )
            matched_product = sku_binding.product_id if sku_binding else False
            if not matched_product:
                matched_product = self._match_tiktok_sku_to_odoo_product(binding.shop_id, sku_data).get("matched_product")
            if not matched_product or matched_product.product_tmpl_id != binding.product_tmpl_id:
                self._create_import_line(
                    batch,
                    product_data,
                    sku_data,
                    state="need_mapping",
                    error=_("SKU could not be safely matched to an Odoo variant in the existing binding."),
                    product_binding=binding,
                )
                unmatched_skus += 1
                continue
            sku_binding = self._create_or_update_sku_binding(binding, sku_data, matched_product)
            self._create_import_line(
                batch,
                product_data,
                sku_data,
                state="imported",
                matched_product=matched_product,
                match_method="existing_binding",
                match_confidence=1.0,
                product_binding=binding,
                sku_binding=sku_binding,
            )
            matched_skus += 1
        return {
            "created_bindings": 0,
            "updated_bindings": 1,
            "matched_skus": matched_skus,
            "unmatched_skus": unmatched_skus,
        }

    def validate_product_listing(self, product_tmpl):
        if not product_tmpl.tiktok_shop_id:
            raise UserError(_("Select a TikTok shop before validating listing rules."))
        if not product_tmpl.tiktok_category_id:
            raise UserError(_("Select a TikTok leaf category before pushing the product."))
        if not product_tmpl.tiktok_category_id.is_leaf:
            raise UserError(_("Product cannot be pushed until a TikTok leaf category is selected."))
        if not product_tmpl.tiktok_category_id.attribute_ids:
            self.sync_category_attributes(product_tmpl.tiktok_category_id)
        self.check_listing_prerequisites(product_tmpl.tiktok_category_id)
        required_product_attributes = product_tmpl.tiktok_category_id.attribute_ids.filtered(
            lambda attr: attr.required and attr.attribute_scope == "product"
        )
        missing_attributes = []
        for attribute in required_product_attributes:
            line = product_tmpl.tiktok_attribute_line_ids.filtered(
                lambda item: item.attribute_id == attribute
            )[:1]
            if not line:
                missing_attributes.append(attribute.name)
                continue
            if attribute.input_type == "enum" and not line.attribute_value_id:
                missing_attributes.append(attribute.name)
            elif attribute.input_type == "text" and not line.value_text:
                missing_attributes.append(attribute.name)
            elif attribute.input_type == "number" and line.value_number in (False, None):
                missing_attributes.append(attribute.name)
            elif attribute.input_type == "image" and not line.value_image_url:
                missing_attributes.append(attribute.name)
        if missing_attributes:
            raise UserError(
                _("Product cannot be pushed because required TikTok attributes are missing: %s")
                % ", ".join(missing_attributes)
            )
        self._validate_required_sales_attributes(product_tmpl)
        return True

    def process_callback(self, callback_params):
        if callback_params.get("error"):
            self.config.write(
                {
                    "auth_message": callback_params.get("message")
                    or callback_params.get("error_description")
                    or callback_params.get("error"),
                }
            )
            raise UserError("TikTok authorization was denied by the seller.")
        auth_code = callback_params.get("code") or callback_params.get("auth_code")
        if not auth_code:
            self.config.write({"auth_message": "Missing authorization code in callback."})
            raise UserError("TikTok callback is missing the authorization code.")
        token_data = self.exchange_token(auth_code)
        shop = self._upsert_authorized_shop(token_data)
        self.config.write({"auth_message": "Authorization completed successfully."})
        return shop

    def authorize_mock(self):
        token_data = self.exchange_token("mock-auth-code")
        shop = self._upsert_authorized_shop(token_data)
        self.config.write({"auth_message": "Mock authorization completed successfully."})
        return shop

    def exchange_token(self, auth_code):
        response = self.get_client().request(
            "POST",
            "/authorization/202309/shops/auth",
            body={
                "auth_code": auth_code,
                "grant_type": "authorized_code",
            },
        )
        return self._normalize_token_payload(response.get("data", {}))

    def refresh_token(self):
        if not self.shop or not self.shop.refresh_token:
            raise UserError("TikTok refresh token is missing.")
        response = self.get_client().request(
            "POST",
            "/authorization/202309/token/refresh",
            body={
                "refresh_token": self.shop.refresh_token,
                "grant_type": "refresh_token",
            },
        )
        token_data = self._normalize_token_payload(response.get("data", {}))
        self._apply_token_data(self.shop, token_data)
        return self.shop

    def _normalize_token_payload(self, payload):
        access_expire_in = int(payload.get("access_token_expire_in") or 0)
        refresh_expire_in = int(payload.get("refresh_token_expire_in") or 0)
        now = fields.Datetime.now()
        return {
            "access_token": payload.get("access_token"),
            "refresh_token": payload.get("refresh_token"),
            "access_token_expire_at": fields.Datetime.add(now, seconds=access_expire_in)
            if access_expire_in
            else False,
            "refresh_token_expire_at": fields.Datetime.add(now, seconds=refresh_expire_in)
            if refresh_expire_in
            else False,
            "seller_name": payload.get("seller_name"),
        }

    def _upsert_authorized_shop(self, token_data):
        existing_shop = self.config.shop_ids[:1]
        service_for_shop = TikTokService(self.env, self.config, shop=existing_shop or None)
        authorized_shops = service_for_shop.get_authorized_shops()
        shop_payload = authorized_shops[:1] if authorized_shops else []
        shop_values = {
            "name": token_data.get("seller_name") or "TikTok Shop",
            "config_id": self.config.id,
            "state": "authorized",
        }
        if shop_payload:
            shop_values.update(
                {
                    "name": shop_payload[0].get("seller_name") or shop_values["name"],
                    "shop_id": shop_payload[0].get("shop_id"),
                    "shop_cipher": shop_payload[0].get("shop_cipher"),
                    "seller_name": shop_payload[0].get("seller_name"),
                    "region": shop_payload[0].get("region"),
                }
            )
        shop_model = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True)
        shop = existing_shop or shop_model.create(shop_values)
        if not existing_shop:
            shop = self.env["tiktok.shop"].browse(shop.id)
        self._apply_token_data(shop, token_data)
        return shop

    def _upsert_shop_from_authorized_payload(self, shop_payload):
        if not shop_payload.get("shop_cipher"):
            raise UserError(_("TikTok authorized shop response is missing shop_cipher."))
        if not shop_payload.get("shop_id"):
            raise UserError(_("TikTok authorized shop response is missing shop_id."))
        values = self._prepare_authorized_shop_values(shop_payload)
        shop = self.env["tiktok.shop"].search(
            [
                ("config_id", "=", self.config.id),
                "|",
                ("shop_id", "=", values["shop_id"]),
                ("shop_cipher", "=", values["shop_cipher"]),
            ],
            limit=1,
        )
        was_created = not bool(shop)
        if shop:
            shop.with_context(allow_tiktok_shop_sync=True).write(values)
        else:
            shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(values)
        return shop, was_created

    def _prepare_authorized_shop_values(self, shop_payload):
        return {
            "name": shop_payload.get("seller_name") or shop_payload.get("shop_id"),
            "config_id": self.config.id,
            "shop_id": str(shop_payload.get("shop_id")),
            "shop_cipher": shop_payload.get("shop_cipher"),
            "seller_name": shop_payload.get("seller_name"),
            "region": shop_payload.get("region"),
            "state": "authorized",
        }

    def _apply_token_data(self, shop, token_data):
        values = {
            "access_token": token_data.get("access_token"),
            "refresh_token": token_data.get("refresh_token"),
            "access_token_expire_at": token_data.get("access_token_expire_at"),
            "refresh_token_expire_at": token_data.get("refresh_token_expire_at"),
            "token_last_refreshed_at": fields.Datetime.now(),
            "state": "authorized" if token_data.get("access_token") else "error",
        }
        if token_data.get("seller_name"):
            values["seller_name"] = token_data["seller_name"]
            values["name"] = token_data["seller_name"]
        shop.write(values)

    def _upsert_category(self, shop, payload):
        Category = self.env["tiktok.category"].with_context(allow_tiktok_shop_sync=True)
        category = Category.search(
            [
                ("shop_id", "=", shop.id),
                ("tiktok_category_id", "=", str(payload.get("id"))),
            ],
            limit=1,
        )
        values = {
            "shop_id": shop.id,
            "name": payload.get("name"),
            "tiktok_category_id": str(payload.get("id")),
            "is_leaf": bool(payload.get("is_leaf")),
            "is_available": self._is_category_available(payload),
            "category_status": payload.get("status") or payload.get("local_display_status"),
            "raw_data": self._serialize_payload_for_business_log(payload),
        }
        if category:
            category.write(values)
        else:
            category = Category.create(values)
        return category

    def _upsert_category_attribute(self, category, payload):
        Attribute = self.env["tiktok.attribute"]
        attribute = Attribute.search(
            [
                ("category_id", "=", category.id),
                ("tiktok_attribute_id", "=", str(payload.get("id"))),
            ],
            limit=1,
        )
        values = {
            "category_id": category.id,
            "name": payload.get("name"),
            "tiktok_attribute_id": str(payload.get("id")),
            "description": payload.get("description"),
            "required": bool(payload.get("is_required")),
            "attribute_scope": self._map_attribute_scope(payload),
            "input_type": self._map_attribute_input_type(payload.get("input_type")),
            "value_type": payload.get("value_type"),
            "is_multiple_selection": bool(
                payload.get("is_multiple_selection") or payload.get("support_multiple_values")
            ),
            "allow_custom_value": bool(
                payload.get("allow_custom_value") or payload.get("is_customizable")
            ),
            "unit_supported": bool(
                payload.get("unit_supported") or payload.get("support_unit")
            ),
            "active": True,
            "raw_data": self._serialize_payload_for_business_log(payload),
        }
        if attribute:
            attribute.write(values)
        else:
            attribute = Attribute.create(values)
        self._sync_attribute_values(attribute, self._extract_attribute_values(payload))
        return attribute

    def _sync_attribute_values(self, attribute, values_payload):
        Value = self.env["tiktok.attribute.value"]
        synced_ids = []
        for sequence, payload in enumerate(values_payload, start=1):
            value = Value.search(
                [
                    ("attribute_id", "=", attribute.id),
                    ("tiktok_attribute_value_id", "=", str(payload.get("id"))),
                ],
                limit=1,
            )
            vals = {
                "attribute_id": attribute.id,
                "name": payload.get("name") or payload.get("display_name") or str(payload.get("id")),
                "display_name": payload.get("display_name"),
                "tiktok_attribute_value_id": str(payload.get("id")),
                "sequence": sequence * 10,
                "active": True,
                "raw_data": self._serialize_payload_for_business_log(payload),
            }
            if value:
                value.write(vals)
            else:
                value = Value.create(vals)
            synced_ids.append(value.id)
        stale_values = attribute.value_ids.filtered(lambda item: item.id not in synced_ids)
        if stale_values:
            stale_values.write({"active": False})

    def _upsert_category_rule(self, category, payload):
        Rule = self.env["tiktok.category.rule"]
        rule = Rule.search(
            [
                ("shop_id", "=", category.shop_id.id),
                ("category_id", "=", category.id),
            ],
            limit=1,
        )
        values = {
            "shop_id": category.shop_id.id,
            "category_id": category.id,
            "requires_brand": self._extract_rule_flag(
                payload, ["brand", "is_required"], fallback_keys=["brand_required", "requires_brand"]
            ),
            "requires_package_weight": self._extract_rule_flag(
                payload,
                ["package_weight", "is_required"],
                fallback_keys=["package_weight_required", "requires_package_weight"],
            ),
            "requires_package_dimension": self._extract_rule_flag(
                payload,
                ["package_dimension", "is_required"],
                fallback_keys=["package_dimension_required", "requires_package_dimension"],
            ),
            "requires_certification": self._extract_rule_flag(
                payload,
                ["certification", "is_required"],
                fallback_keys=["certification_required", "requires_certification"],
            ),
            "requires_size_chart": self._extract_rule_flag(
                payload,
                ["size_chart", "is_required"],
                fallback_keys=["size_chart_required", "requires_size_chart"],
            ),
            "raw_data": self._serialize_payload_for_business_log(payload),
            "last_sync_at": fields.Datetime.now(),
            "active": True,
        }
        if rule:
            rule.write(values)
        else:
            rule = Rule.create(values)
        return rule

    def _upsert_warehouse(self, shop, payload):
        Warehouse = self.env["tiktok.warehouse"]
        tiktok_warehouse_id = str(
            payload.get("id") or payload.get("warehouse_id") or payload.get("warehouse_id_str")
        )
        warehouse = Warehouse.search(
            [
                ("shop_id", "=", shop.id),
                ("tiktok_warehouse_id", "=", tiktok_warehouse_id),
            ],
            limit=1,
        )
        values = {
            "shop_id": shop.id,
            "tiktok_warehouse_id": tiktok_warehouse_id,
            "name": payload.get("name") or payload.get("warehouse_name") or tiktok_warehouse_id,
            "warehouse_type": payload.get("warehouse_type") or payload.get("type"),
            "sub_type": payload.get("sub_type"),
            "region": payload.get("region") or payload.get("country"),
            "address": self._serialize_payload_for_business_log(payload.get("address") or {}),
            "raw_data": self._serialize_payload_for_business_log(payload),
            "active": True,
            "last_sync_at": fields.Datetime.now(),
        }
        if warehouse:
            warehouse.write(values)
        else:
            warehouse = Warehouse.create(values)
        return warehouse

    def _map_attribute_input_type(self, raw_input_type):
        mapping = {
            "enum": "enum",
            "number": "number",
            "numeric": "number",
            "image": "image",
            "bool": "boolean",
            "boolean": "boolean",
            "text": "text",
            "string": "text",
        }
        return mapping.get((raw_input_type or "text").lower(), "text")

    def _map_attribute_scope(self, payload):
        raw_scope = payload.get("attribute_scope") or payload.get("scope") or payload.get("attribute_type")
        if raw_scope:
            normalized_scope = str(raw_scope).lower()
            if normalized_scope in ("sales", "sale", "sku", "variant"):
                return "sales"
            if normalized_scope in ("product", "item"):
                return "product"
            return "unknown"
        if payload.get("is_sale_prop") or payload.get("is_sales_attribute"):
            return "sales"
        return "product"

    def _extract_attribute_values(self, payload):
        return payload.get("values") or payload.get("attribute_values") or payload.get("options") or []

    def _is_category_available(self, payload):
        status = (
            payload.get("status")
            or payload.get("local_display_status")
            or payload.get("listing_status")
            or ""
        )
        if not status:
            return True
        return str(status).upper() in ("AVAILABLE", "NORMAL", "ENABLED", "ACTIVE", "ACTIVATE")

    def _extract_rule_flag(self, payload, nested_path, fallback_keys=None):
        fallback_keys = fallback_keys or []
        current = payload
        for key in nested_path:
            if not isinstance(current, dict):
                current = None
                break
            current = current.get(key)
        if current is not None:
            return bool(current)
        for key in fallback_keys:
            if key in payload:
                return bool(payload.get(key))
        return False

    def _get_syncable_categories(self, shop):
        return shop.category_ids.filtered(lambda category: category.is_leaf and category.is_available)

    def _deserialize_json_payload(self, payload):
        if not payload:
            return {}
        try:
            import json

            return json.loads(payload)
        except Exception:
            return {}

    def _log_business_error(self, name, endpoint, shop, request_payload, error_message):
        self.env["tiktok.api.log"].sudo().create(
            {
                "name": name,
                "config_id": self.config.id,
                "shop_id": shop.id if shop else False,
                "endpoint": endpoint,
                "method": "SYNC",
                "request_payload": self._serialize_payload_for_business_log(request_payload),
                "response_payload": False,
                "status_code": 0,
                "error_message": error_message,
                "duration_ms": 0,
            }
        )

    def _validate_required_sales_attributes(self, product_tmpl):
        required_sales_attributes = product_tmpl.tiktok_category_id.attribute_ids.filtered(
            lambda attr: attr.required and attr.attribute_scope == "sales"
        )
        if not required_sales_attributes:
            return True
        mappings = self.env["tiktok.attribute.mapping"].search(
            [
                ("shop_id", "=", product_tmpl.tiktok_shop_id.id),
                ("tiktok_attribute_id", "in", required_sales_attributes.ids),
            ]
        )
        mapping_by_tiktok_attribute = {mapping.tiktok_attribute_id.id: mapping for mapping in mappings}
        missing_mapping_names = []
        missing_variant_names = []
        product_variant_attribute_ids = set(product_tmpl.attribute_line_ids.mapped("attribute_id").ids)
        for attribute in required_sales_attributes:
            mapping = mapping_by_tiktok_attribute.get(attribute.id)
            if not mapping:
                missing_mapping_names.append(attribute.name)
                continue
            if mapping.odoo_attribute_id.id not in product_variant_attribute_ids:
                missing_variant_names.append(attribute.name)
        if missing_mapping_names:
            raise UserError(
                _("Configure Odoo attribute mappings for required TikTok sales attributes: %s")
                % ", ".join(missing_mapping_names)
            )
        if missing_variant_names:
            raise UserError(
                _("Add Odoo variant attributes for required TikTok sales attributes: %s")
                % ", ".join(missing_variant_names)
            )
        return True

    def _log_shop_sync_result(self, result, shops_payload):
        shop_rows = []
        for shop in result["shops"]:
            shop_rows.append(
                {
                    "id": shop.id,
                    "shop_id": shop.shop_id,
                    "shop_cipher": shop.shop_cipher,
                    "seller_name": shop.seller_name,
                    "region": shop.region,
                    "state": shop.state,
                }
            )
        self.env["tiktok.api.log"].sudo().create(
            {
                "name": "Sync Authorized Shops",
                "config_id": self.config.id,
                "endpoint": "/authorization/202309/shops",
                "method": "SYNC",
                "request_payload": self._serialize_payload_for_business_log(
                    {
                        "client_mode": self.config.client_mode,
                        "config_id": self.config.id,
                    }
                ),
                "response_payload": self._serialize_payload_for_business_log(
                    {
                        "created": result["created"],
                        "updated": result["updated"],
                        "shop_count": len(shops_payload),
                        "shops": shop_rows,
                    }
                ),
                "status_code": 200,
                "duration_ms": 0,
            }
        )

    def _serialize_payload_for_business_log(self, payload):
        return self.env["tiktok.api.log"]._serialize_log_payload(payload)

    def _extract_product_id(self, product_data):
        return str(product_data.get("id") or product_data.get("product_id") or "")

    def _extract_order_id(self, order_data):
        return str(order_data.get("id") or order_data.get("order_id") or "")

    def _extract_order_status(self, order_data):
        return (
            order_data.get("order_status")
            or order_data.get("status")
            or order_data.get("order_state")
            or False
        )

    def _extract_order_create_time(self, order_data):
        return self._parse_tiktok_datetime(
            order_data.get("create_time")
            or order_data.get("create_time_utc")
            or order_data.get("order_create_time")
        )

    def _extract_order_update_time(self, order_data):
        return self._parse_tiktok_datetime(
            order_data.get("update_time")
            or order_data.get("update_time_utc")
            or order_data.get("modified_time")
        )

    def _extract_order_currency(self, order_data):
        return (
            order_data.get("currency")
            or order_data.get("payment", {}).get("currency")
            or order_data.get("price", {}).get("currency")
            or order_data.get("payment_info", {}).get("currency")
            or False
        )

    def _extract_order_lines(self, order_data):
        return (
            order_data.get("line_items")
            or order_data.get("order_lines")
            or order_data.get("items")
            or order_data.get("skus")
            or []
        )

    def _extract_order_line_id(self, line_data):
        return str(line_data.get("id") or line_data.get("order_line_id") or line_data.get("line_item_id") or "")

    def _extract_order_line_qty(self, line_data):
        quantity = line_data.get("quantity") or line_data.get("qty") or line_data.get("product_quantity") or 0
        try:
            return float(quantity or 0.0)
        except Exception:
            return 0.0

    def _extract_order_line_unit_price(self, line_data):
        price = (
            line_data.get("sale_price")
            or line_data.get("unit_price")
            or line_data.get("price", {}).get("amount")
            or line_data.get("price", {}).get("value")
            or 0.0
        )
        try:
            return float(price or 0.0)
        except Exception:
            return 0.0

    def _extract_order_line_subtotal(self, line_data):
        subtotal = (
            line_data.get("subtotal")
            or line_data.get("line_amount")
            or line_data.get("price", {}).get("sub_total")
            or 0.0
        )
        try:
            return float(subtotal or 0.0)
        except Exception:
            return 0.0

    def _extract_order_line_discount(self, line_data):
        discount = line_data.get("discount_amount") or line_data.get("seller_discount") or 0.0
        try:
            return float(discount or 0.0)
        except Exception:
            return 0.0

    def _extract_order_line_tax(self, line_data):
        tax = line_data.get("tax_amount") or line_data.get("tax") or line_data.get("tax_rate_amount") or 0.0
        try:
            return float(tax or 0.0)
        except Exception:
            return 0.0

    def _extract_order_payment_payload(self, order_data):
        return order_data.get("payment") or order_data.get("payment_info") or {}

    def _extract_order_price_payload(self, order_data):
        return order_data.get("price") or order_data.get("price_info") or {}

    def _extract_order_package_payload(self, order_data):
        packages = order_data.get("packages") or order_data.get("package_list") or order_data.get("package_info")
        return packages or {}

    def _extract_shipping_address(self, order_data):
        address = order_data.get("recipient_address") or order_data.get("shipping_address") or {}
        if not address and order_data.get("recipient_info"):
            address = order_data.get("recipient_info")
        return address or {}

    def _extract_buyer_message(self, order_data):
        return order_data.get("buyer_message") or order_data.get("message_to_seller") or False

    def _extract_seller_note(self, order_data):
        return order_data.get("seller_note") or order_data.get("remark") or False

    def _extract_recipient_name(self, order_data):
        address = self._extract_shipping_address(order_data)
        return (
            address.get("name")
            or address.get("recipient_name")
            or order_data.get("recipient_name")
            or False
        )

    def _extract_recipient_phone(self, order_data):
        address = self._extract_shipping_address(order_data)
        return (
            address.get("phone_number")
            or address.get("phone")
            or address.get("recipient_phone")
            or order_data.get("recipient_phone")
            or False
        )

    def _extract_shipping_amount(self, order_data):
        payload = self._extract_order_price_payload(order_data)
        amount = (
            payload.get("shipping_fee")
            or payload.get("shipping")
            or payload.get("delivery_fee")
            or order_data.get("shipping_fee")
            or 0.0
        )
        try:
            return float(amount or 0.0)
        except Exception:
            return 0.0

    def _extract_discount_amount(self, order_data):
        payload = self._extract_order_price_payload(order_data)
        amount = (
            payload.get("seller_discount")
            or payload.get("platform_discount")
            or payload.get("discount")
            or order_data.get("discount_amount")
            or 0.0
        )
        try:
            return float(amount or 0.0)
        except Exception:
            return 0.0

    def _extract_tax_amount(self, order_data):
        payload = self._extract_order_price_payload(order_data)
        amount = payload.get("tax") or payload.get("tax_amount") or order_data.get("tax_amount") or 0.0
        try:
            return float(amount or 0.0)
        except Exception:
            return 0.0

    def _extract_total_amount(self, order_data):
        payment = self._extract_order_payment_payload(order_data)
        price_payload = self._extract_order_price_payload(order_data)
        amount = (
            payment.get("total")
            or payment.get("paid_amount")
            or payment.get("buyer_paid_amount")
            or price_payload.get("total_amount")
            or price_payload.get("total")
            or order_data.get("total_amount")
            or 0.0
        )
        try:
            return float(amount or 0.0)
        except Exception:
            return 0.0

    def _process_tiktok_order(self, shop, order_data, force_update_existing=False, create_missing_orders=True):
        order_id = self._extract_order_id(order_data)
        if not order_id:
            raise UserError(_("TikTok order detail response is missing order_id."))
        binding = self.env["tiktok.order.binding"].search(
            [("shop_id", "=", shop.id), ("tiktok_order_id", "=", order_id)],
            limit=1,
        )
        if not binding:
            binding = self._create_order_binding_stub(shop, order_data)
            action = "created"
        else:
            action = "updated"
        self._apply_order_binding_values(binding, order_data)
        if create_missing_orders or binding.sale_order_id:
            self._create_or_update_sale_order_from_tiktok(
                shop,
                binding,
                order_data,
                force_update_existing=force_update_existing,
            )
        else:
            binding.write({"sync_status": "ignored"})
            action = "skipped"
        self._apply_order_status_to_sale_order(binding, order_data)
        if binding.sync_status == "error":
            return "errors"
        return action

    def _create_order_binding_stub(self, shop, order_data):
        return self.env["tiktok.order.binding"].create(
            {
                "shop_id": shop.id,
                "company_id": shop.company_id.id,
                "tiktok_order_id": self._extract_order_id(order_data),
                "tiktok_order_status": self._extract_order_status(order_data),
                "state": self.map_tiktok_order_status(self._extract_order_status(order_data)),
                "sync_status": "draft",
                "currency": self._extract_order_currency(order_data),
            }
        )

    def _apply_order_binding_values(self, binding, order_data):
        currency = self._extract_order_currency(order_data)
        currency_record = self._find_currency(currency) if currency else self.env["res.currency"]
        values = {
            "tiktok_order_status": self._extract_order_status(order_data),
            "state": self.map_tiktok_order_status(self._extract_order_status(order_data)),
            "sync_status": "updated" if binding.sale_order_id else "synced",
            "fulfillment_type": order_data.get("fulfillment_type") or order_data.get("shipping_type") or False,
            "delivery_type": order_data.get("delivery_type") or order_data.get("delivery_method") or False,
            "payment_method": self._extract_order_payment_payload(order_data).get("payment_method") or order_data.get("payment_method") or False,
            "currency": currency or False,
            "currency_id": currency_record.id if currency_record else False,
            "amount_total": self._extract_total_amount(order_data),
            "shipping_amount": self._extract_shipping_amount(order_data),
            "discount_amount": self._extract_discount_amount(order_data),
            "tax_amount": self._extract_tax_amount(order_data),
            "buyer_message": self._extract_buyer_message(order_data),
            "seller_note": self._extract_seller_note(order_data),
            "recipient_name": self._extract_recipient_name(order_data),
            "recipient_phone": self._extract_recipient_phone(order_data),
            "shipping_address_json": self._serialize_payload_for_business_log(self._extract_shipping_address(order_data)),
            "payment_json": self._serialize_payload_for_business_log(self._extract_order_payment_payload(order_data)),
            "price_json": self._serialize_payload_for_business_log(self._extract_order_price_payload(order_data)),
            "package_json": self._serialize_payload_for_business_log(self._extract_order_package_payload(order_data)),
            "raw_order_json": self._serialize_payload_for_business_log(order_data),
            "last_sync_at": fields.Datetime.now(),
            "last_status_sync_at": fields.Datetime.now(),
            "last_error_code": False,
            "last_error_message": False,
            "warning_message": False,
        }
        binding._update_from_tiktok_payload(values)

    def _create_or_update_sale_order_from_tiktok(self, shop, binding, order_data, force_update_existing=False):
        line_payloads = self._extract_order_lines(order_data)
        line_results = [self._resolve_order_line_product(shop, line_data) for line_data in line_payloads]
        missing = [item for item in line_results if not item.get("product")]
        if missing:
            missing_line = missing[0]
            binding._set_error(
                _(
                    "Unable to map TikTok SKU for order %(order)s. SKU ID: %(sku_id)s, seller SKU: %(seller_sku)s"
                )
                % {
                    "order": binding.tiktok_order_id,
                    "sku_id": missing_line.get("tiktok_sku_id") or "",
                    "seller_sku": missing_line.get("seller_sku") or "",
                }
            )
            raise UserError(binding.last_error_message)
        partner, shipping_partner = self._resolve_order_partners(shop, binding, order_data)
        warehouse = self._resolve_order_warehouse(shop)
        currency = self._resolve_order_currency(binding)
        pricelist = self._resolve_order_pricelist(shop, currency)
        sale_order = binding.sale_order_id
        order_vals = {
            "partner_id": partner.id,
            "partner_shipping_id": shipping_partner.id if shipping_partner else partner.id,
            "company_id": shop.company_id.id,
            "warehouse_id": warehouse.id,
            "origin": binding.tiktok_order_id,
            "client_order_ref": binding.tiktok_order_id,
            "date_order": self._extract_order_create_time(order_data) or fields.Datetime.now(),
            "currency_id": currency.id,
            "pricelist_id": pricelist.id,
            "tiktok_order_binding_id": binding.id,
            "tiktok_order_id": binding.tiktok_order_id,
            "tiktok_shop_id": shop.id,
            "note": self._extract_buyer_message(order_data) or False,
        }
        if sale_order:
            if sale_order.state not in ("draft", "sent") and not force_update_existing:
                self._flag_confirmed_order_difference(binding, sale_order, order_data)
                return sale_order
            sale_order.write(order_vals)
            self._replace_sale_order_lines(binding, sale_order, line_results, currency)
            binding.write({"sync_status": "updated"})
            self._log_order_business_event("update_sale_order", shop, binding, sale_order, order_data)
        else:
            sale_order = self.env["sale.order"].create(order_vals)
            self._replace_sale_order_lines(binding, sale_order, line_results, currency)
            binding.write({"sale_order_id": sale_order.id, "sync_status": "synced"})
            self._log_order_business_event("create_sale_order", shop, binding, sale_order, order_data)
        return sale_order

    def _replace_sale_order_lines(self, binding, sale_order, line_results, currency):
        existing_lines = self.env["sale.order.line"].search([("order_id", "=", sale_order.id)])
        if existing_lines:
            existing_lines.unlink()
        binding.line_binding_ids.unlink()
        for line_result in line_results:
            product = line_result["product"]
            line_data = line_result["line_data"]
            quantity = self._extract_order_line_qty(line_data)
            unit_price = self._extract_order_line_unit_price(line_data)
            line = self.env["sale.order.line"].create(
                self._prepare_sale_order_line_vals(
                    sale_order=sale_order,
                    product=product,
                    name=product.display_name,
                    quantity=quantity,
                    price_unit=unit_price,
                )
            )
            self.env["tiktok.order.line.binding"].create(
                {
                    "order_binding_id": binding.id,
                    "sale_order_line_id": line.id,
                    "tiktok_order_id": binding.tiktok_order_id,
                    "tiktok_order_line_id": self._extract_order_line_id(line_data) or "%s-%s" % (binding.tiktok_order_id, product.id),
                    "tiktok_product_id": self._extract_product_id(line_data),
                    "tiktok_sku_id": line_result.get("tiktok_sku_id"),
                    "seller_sku": line_result.get("seller_sku"),
                    "product_id": product.id,
                    "quantity": quantity,
                    "currency": currency.name,
                    "currency_id": currency.id,
                    "unit_price": unit_price,
                    "subtotal": self._extract_order_line_subtotal(line_data) or (quantity * unit_price),
                    "discount_amount": self._extract_order_line_discount(line_data),
                    "tax_amount": self._extract_order_line_tax(line_data),
                    "raw_line_json": self._serialize_payload_for_business_log(line_data),
                }
            )
        self._add_auxiliary_order_lines(binding, sale_order, currency)

    def _add_auxiliary_order_lines(self, binding, sale_order, currency):
        if binding.shipping_amount and binding.shop_id.order_import_shipping_product_id:
            self.env["sale.order.line"].create(
                self._prepare_sale_order_line_vals(
                    sale_order=sale_order,
                    product=binding.shop_id.order_import_shipping_product_id,
                    name=binding.shop_id.order_import_shipping_product_id.display_name,
                    quantity=1.0,
                    price_unit=binding.shipping_amount,
                )
            )
        if binding.discount_amount and binding.shop_id.order_import_discount_product_id:
            self.env["sale.order.line"].create(
                self._prepare_sale_order_line_vals(
                    sale_order=sale_order,
                    product=binding.shop_id.order_import_discount_product_id,
                    name=binding.shop_id.order_import_discount_product_id.display_name,
                    quantity=1.0,
                    price_unit=-abs(binding.discount_amount),
                )
            )

    def _prepare_sale_order_line_vals(self, sale_order, product, name, quantity, price_unit):
        vals = {
            "order_id": sale_order.id,
            "product_id": product.id,
            "name": name,
            "product_uom_qty": quantity,
            "price_unit": price_unit,
        }
        line_fields = self.env["sale.order.line"]._fields
        if "tax_id" in line_fields:
            vals["tax_id"] = [(5, 0, 0)]
        if "tax_ids" in line_fields:
            vals["tax_ids"] = [(5, 0, 0)]
        return vals

    def _apply_order_status_to_sale_order(self, binding, order_data):
        sale_order = binding.sale_order_id
        normalized_state = self.map_tiktok_order_status(self._extract_order_status(order_data))
        if not sale_order:
            return
        if normalized_state == "cancelled":
            if sale_order.state in ("draft", "sent"):
                sale_order.action_cancel()
            else:
                binding.write(
                    {
                        "warning_message": self._append_log_message(
                            binding.warning_message,
                            _("TikTok order %s is cancelled but the Odoo sale order needs manual action.") % binding.tiktok_order_id,
                        )
                    }
                )
            return
        auto_confirm_states = {"partially_shipping", "in_transit", "delivered", "completed"}
        config_confirm_states = {"awaiting_shipment"}
        if normalized_state in (auto_confirm_states | config_confirm_states) and sale_order.state in ("draft", "sent"):
            if normalized_state in auto_confirm_states or binding.shop_id.auto_confirm_sale_order:
                sale_order.action_confirm()

    def _flag_confirmed_order_difference(self, binding, sale_order, order_data):
        binding.write(
            {
                "warning_message": self._append_log_message(
                    binding.warning_message,
                    _(
                        "TikTok order %(order)s was updated after Odoo sale order %(sale)s left draft. Manual review required."
                    )
                    % {"order": binding.tiktok_order_id, "sale": sale_order.name},
                ),
                "raw_order_json": self._serialize_payload_for_business_log(order_data),
                "last_sync_at": fields.Datetime.now(),
                "last_status_sync_at": fields.Datetime.now(),
                "sync_status": "updated",
            }
        )
        self._log_order_business_event("sync_order_status", binding.shop_id, binding, sale_order, order_data)

    def _resolve_order_line_product(self, shop, line_data):
        sku_id = self._extract_tiktok_sku_id(line_data)
        seller_sku = self._extract_seller_sku(line_data)
        sku_binding = self.env["tiktok.sku.binding"]
        if sku_id:
            sku_binding = self.env["tiktok.sku.binding"].search(
                [("shop_id", "=", shop.id), ("tiktok_sku_id", "=", sku_id)],
                limit=1,
            )
        if not sku_binding and seller_sku:
            sku_binding = self.env["tiktok.sku.binding"].search(
                [("shop_id", "=", shop.id), ("seller_sku", "=", seller_sku)],
                limit=1,
            )
        product = sku_binding.product_id if sku_binding else self.env["product.product"]
        return {
            "line_data": line_data,
            "product": product,
            "sku_binding": sku_binding,
            "tiktok_sku_id": sku_id,
            "seller_sku": seller_sku,
        }

    def _resolve_order_partners(self, shop, binding, order_data):
        if not shop.create_customer_from_tiktok_order:
            if not shop.default_customer_id:
                raise UserError(_("Default customer is required when create_customer_from_tiktok_order is disabled."))
            return shop.default_customer_id, shop.default_customer_id
        partner_fields = self.env["res.partner"]._fields
        address = self._extract_shipping_address(order_data)
        email = order_data.get("buyer_email") or address.get("email")
        phone = self._extract_recipient_phone(order_data)
        name = self._extract_recipient_name(order_data) or _("TikTok Customer %s") % binding.tiktok_order_id
        partner = self.env["res.partner"]
        if email:
            partner = self.env["res.partner"].search(
                [("email", "=", email), ("company_id", "in", [False, shop.company_id.id])],
                limit=1,
            )
        if not partner and phone:
            phone_domain = [("phone", "=", phone)]
            if "mobile" in partner_fields:
                phone_domain = ["|", ("phone", "=", phone), ("mobile", "=", phone)]
            partner = self.env["res.partner"].search(
                [("company_id", "in", [False, shop.company_id.id]), *phone_domain],
                limit=1,
            )
        partner_vals = {
            "name": name,
            "phone": phone or False,
            "email": email or False,
            "company_id": False,
        }
        if "mobile" in partner_fields:
            partner_vals["mobile"] = phone or False
        if partner:
            partner.write({k: v for k, v in partner_vals.items() if v and not partner[k]})
        else:
            partner = self.env["res.partner"].create(partner_vals)
        shipping_partner = partner
        address_vals = self._prepare_partner_address_vals(address, binding, shop)
        if address_vals:
            existing_shipping = self.env["res.partner"].search(
                [("parent_id", "=", partner.id), ("type", "=", "delivery"), ("name", "=", address_vals["name"])],
                limit=1,
            )
            if existing_shipping:
                existing_shipping.write(address_vals)
                shipping_partner = existing_shipping
            else:
                shipping_partner = self.env["res.partner"].create(dict(address_vals, parent_id=partner.id, type="delivery"))
        return partner, shipping_partner

    def _prepare_partner_address_vals(self, address, binding, shop):
        if not address:
            return {}
        country_code = address.get("country") or address.get("country_code")
        country = self.env["res.country"].search([("code", "=", country_code)], limit=1) if country_code else self.env["res.country"]
        state_name = address.get("state") or address.get("province") or False
        state = self.env["res.country.state"].search(
            [("name", "ilike", state_name), ("country_id", "=", country.id)],
            limit=1,
        ) if state_name and country else self.env["res.country.state"]
        return {
            "name": address.get("name") or binding.recipient_name or _("TikTok Shipping %s") % binding.tiktok_order_id,
            "phone": self._extract_recipient_phone({"recipient_address": address}) or False,
            "street": address.get("address_line1") or address.get("full_address") or address.get("street") or False,
            "street2": address.get("address_line2") or False,
            "city": address.get("city") or address.get("district") or False,
            "zip": address.get("postal_code") or address.get("zipcode") or False,
            "country_id": country.id if country else False,
            "state_id": state.id if state else False,
            "company_id": False,
        }

    def _resolve_order_warehouse(self, shop):
        warehouse = shop.default_order_warehouse_id or self.env["stock.warehouse"].search(
            [("company_id", "=", shop.company_id.id)],
            limit=1,
        )
        if not warehouse:
            raise UserError(_("No warehouse is configured for TikTok shop %s.") % shop.display_name)
        return warehouse

    def _resolve_order_currency(self, binding):
        if binding.currency_id:
            return binding.currency_id
        currency = self._find_currency(binding.currency)
        if not currency:
            raise UserError(_("Currency %s is not available in Odoo.") % (binding.currency or ""))
        return currency

    def _resolve_order_pricelist(self, shop, currency):
        pricelist = self.env["product.pricelist"].search(
            [
                ("currency_id", "=", currency.id),
                ("company_id", "in", [False, shop.company_id.id]),
            ],
            limit=1,
        )
        if not pricelist:
            pricelist = self.env["product.pricelist"].create(
                {
                    "name": _("TikTok %s") % currency.name,
                    "currency_id": currency.id,
                    "company_id": shop.company_id.id,
                }
            )
        return pricelist

    def _find_currency(self, currency_code):
        if not currency_code:
            return self.env["res.currency"]
        return self.env["res.currency"].search([("name", "=", str(currency_code).upper()), ("active", "=", True)], limit=1)

    def _compute_order_sync_since(self, shop):
        if shop.last_order_sync_at:
            return fields.Datetime.subtract(shop.last_order_sync_at, minutes=10)
        return shop.order_sync_from_date or fields.Datetime.subtract(fields.Datetime.now(), days=1)

    def _parse_tiktok_datetime(self, value):
        if not value:
            return False
        if isinstance(value, str):
            parsed = fields.Datetime.to_datetime(value)
            if parsed:
                return parsed
        try:
            from datetime import datetime

            timestamp = int(value)
            if timestamp > 10**12:
                timestamp = timestamp / 1000.0
            return datetime.fromtimestamp(timestamp)
        except Exception:
            return False

    def _format_tiktok_datetime(self, value):
        datetime_value = self._parse_tiktok_datetime(value) if not isinstance(value, str) else value
        if isinstance(datetime_value, str):
            return datetime_value
        return fields.Datetime.to_string(datetime_value) if datetime_value else False

    def _log_order_processing_error(self, shop, order_data, message):
        order_id = self._extract_order_id(order_data)
        binding = self.env["tiktok.order.binding"].search(
            [("shop_id", "=", shop.id), ("tiktok_order_id", "=", order_id)],
            limit=1,
        )
        if binding:
            binding._set_error(message)
        self._log_business_error(
            name="sync_order_status",
            endpoint="/order/202309/orders",
            shop=shop,
            request_payload={"order_id": order_id},
            error_message=message,
        )

    def _log_order_business_event(self, operation, shop, binding, sale_order, payload):
        self.env["tiktok.api.log"].sudo().create(
            {
                "name": operation,
                "config_id": self.config.id,
                "shop_id": shop.id if shop else False,
                "endpoint": "/order/202309/orders",
                "method": "SYNC",
                "request_payload": self._serialize_payload_for_business_log(
                    {
                        "operation": operation,
                        "tiktok_order_id": binding.tiktok_order_id if binding else False,
                        "sale_order": sale_order.name if sale_order else False,
                    }
                ),
                "response_payload": self._serialize_payload_for_business_log(self.mask_sensitive_order_data(payload)),
                "status_code": 200,
                "duration_ms": 0,
            }
        )

    def _extract_product_skus(self, product_data):
        return product_data.get("skus") or product_data.get("sku_list") or []

    def _extract_product_title(self, product_data):
        return product_data.get("title") or product_data.get("product_name") or product_data.get("name") or False

    def _extract_product_status(self, product_data):
        return product_data.get("status") or product_data.get("product_status") or False

    def _extract_audit_status(self, product_data):
        return product_data.get("audit_status") or product_data.get("review_status") or False

    def _extract_reject_reason(self, product_data):
        reject_reason = product_data.get("reject_reason") or product_data.get("reject_message") or False
        if reject_reason:
            return reject_reason
        reasons = product_data.get("failure_reasons") or product_data.get("reject_reasons") or []
        if isinstance(reasons, list):
            messages = []
            for reason in reasons:
                if isinstance(reason, dict):
                    message = reason.get("message") or reason.get("reason") or reason.get("description")
                else:
                    message = str(reason)
                if message:
                    messages.append(message)
            if messages:
                return "\n".join(messages)
        return False

    def _extract_category_external_id(self, product_data):
        category_id = product_data.get("category_id") or product_data.get("category", {}).get("id")
        return str(category_id or "")

    def _extract_tiktok_sku_id(self, sku_data):
        sku_id = sku_data.get("id") or sku_data.get("sku_id")
        return str(sku_id or "") or False

    def _extract_seller_sku(self, sku_data):
        return sku_data.get("seller_sku") or sku_data.get("sellerSku") or False

    def _extract_barcode(self, sku_data):
        return sku_data.get("barcode") or sku_data.get("identifier_code") or sku_data.get("gtin") or False

    def _extract_variant_name(self, sku_data):
        return sku_data.get("sku_name") or sku_data.get("name") or sku_data.get("variant_name") or False

    def _extract_price_amount(self, sku_data):
        price_data = sku_data.get("price")
        if isinstance(price_data, dict):
            amount = price_data.get("amount") or price_data.get("value")
            if amount not in (False, None, ""):
                return float(amount)
        amount = sku_data.get("price_amount") or sku_data.get("sale_price")
        return float(amount) if amount not in (False, None, "") else None

    def _extract_inventory_qty(self, sku_data):
        inventory = sku_data.get("inventory")
        if isinstance(inventory, list):
            total = 0
            found = False
            for row in inventory:
                qty = row.get("quantity")
                if qty in (False, None, ""):
                    continue
                total += int(float(qty))
                found = True
            return total if found else None
        qty = sku_data.get("quantity") or sku_data.get("available_stock")
        return int(float(qty)) if qty not in (False, None, "") else None

    def _append_batch_log(self, batch, message):
        batch.log = self._append_log_message(batch.log, message)
        return batch.log

    def _append_log_message(self, current_log, message):
        if not current_log:
            return str(message)
        return "%s\n%s" % (current_log, message)

    def _map_tiktok_product_state(self, raw_status, audit_status, reject_reason=False):
        normalized_status = str(raw_status or "").upper()
        normalized_audit = str(audit_status or "").upper()
        if normalized_status in ("DRAFT",):
            return "draft"
        if normalized_audit in ("REJECT", "REJECTED", "FAILED") or reject_reason:
            return "rejected"
        if normalized_audit in ("PENDING", "UNDER_REVIEW", "AUDITING", "IN_REVIEW"):
            return "pending_review"
        if normalized_status in ("ACTIVATE", "ACTIVE", "AVAILABLE"):
            return "active"
        if normalized_status in ("SELLER_DEACTIVATED", "INACTIVE", "DEACTIVATED"):
            return "seller_deactivated"
        if normalized_status in ("FREEZE", "PLATFORM_DEACTIVATED", "FORBIDDEN"):
            return "platform_deactivated"
        if normalized_status in ("DELETED",):
            return "deleted"
        return "sync_error"

    def _call_with_token_retry(self, operation, shop):
        if shop:
            shop._refresh_token_if_needed()
        try:
            return operation()
        except UserError as err:
            if not shop or not self._is_token_error(str(err)):
                raise
            TikTokService(self.env, self.config, shop=shop).refresh_token()
            return operation()

    def _is_token_error(self, message):
        normalized = (message or "").lower()
        return "token" in normalized and ("expired" in normalized or "invalid" in normalized or "authorize" in normalized)
