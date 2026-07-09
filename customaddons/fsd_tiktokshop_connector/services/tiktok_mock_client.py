# -*- coding: utf-8 -*-
import hashlib
import time

from .tiktok_client import TikTokAPIClient


class TikTokMockClient(TikTokAPIClient):
    """Fixture-backed mock client for connector development and tests."""

    def build_url(self, path):
        normalized_path = "/" + (path or "").lstrip("/")
        return "mock://tiktok%s" % normalized_path

    def _perform_request(self, method, url, path, params=None, body=None, headers=None):
        del url
        del headers
        attempts = [
            {"method": method, "params": params or {}, "body": body or {}},
            {"params": params or {}, "body": body or {}},
            {"body": body or {}},
            {},
        ]
        last_error = None
        for kwargs in attempts:
            try:
                payload = self._mock_response_for_path(path, **kwargs)
                break
            except TypeError as err:
                if "unexpected keyword argument" not in str(err):
                    raise
                last_error = err
        else:
            raise last_error
        return 200, payload

    def upload_product_image(self, image_binary, filename=None, mimetype=None):
        path = "/product/202309/images/upload"
        started_at = time.time()
        response = {
            "code": 0,
            "message": "success",
            "data": {
                "uri": "tos-%s-%s" % (
                    (self.shop.region or "mock").lower() if self.shop else "mock",
                    hashlib.sha1(image_binary).hexdigest(),
                ),
                "image_id": "img_%s" % hashlib.sha1(image_binary).hexdigest()[:12],
            },
            "request_id": "mock-upload-product-image",
        }
        self._log_manual_api_call(
            method="POST",
            path=path,
            request_payload={
                "url": self.build_url(path),
                "params": {"shop_cipher": self.shop.shop_cipher if self.shop else False},
                "file": {
                    "filename": filename,
                    "mimetype": mimetype,
                    "size": len(image_binary or b""),
                },
            },
            response_status=200,
            response_data=response,
            duration_ms=int((time.time() - started_at) * 1000),
        )
        return response

    def _mock_order_fixtures(self):
        return [
            {
                "id": "order_001",
                "order_id": "order_001",
                "status": "AWAITING_SHIPMENT",
                "payment_method": "COD",
                "buyer_email": "buyer1@example.com",
                "buyer_message": "Please deliver fast",
                "create_time": "2026-06-29 09:00:00",
                "update_time": "2026-06-29 10:00:00",
                "recipient_address": {
                    "name": "Mock Buyer 1",
                    "phone_number": "0909000001",
                    "address_line1": "123 Nguyen Hue",
                    "city": "Ho Chi Minh City",
                    "district": "District 1",
                    "country": "VN",
                },
                "payment": {
                    "currency": "VND",
                    "total": "1100000.00",
                    "payment_method": "COD",
                },
                "price": {
                    "currency": "VND",
                    "total_amount": "1100000.00",
                    "shipping_fee": "30000.00",
                    "discount": "50000.00",
                    "tax_amount": "0.00",
                },
                "packages": [{"package_id": "pkg_001", "status": "AWAITING_SHIPMENT"}],
                "line_items": [
                    {
                        "id": "order_line_001",
                        "product_id": "prod_001",
                        "sku_id": "sku_prod_001_navy_l",
                        "seller_sku": "PKP049SKWW25NAWHL",
                        "quantity": 2,
                        "sale_price": "550000.00",
                        "subtotal": "1100000.00",
                        "discount_amount": "0.00",
                        "tax_amount": "0.00",
                    }
                ],
            },
            {
                "id": "order_002",
                "order_id": "order_002",
                "status": "UNPAID",
                "payment_method": "BANK_TRANSFER",
                "buyer_email": "buyer2@example.com",
                "buyer_message": "Will pay later",
                "create_time": "2026-06-29 08:00:00",
                "update_time": "2026-06-29 08:15:00",
                "recipient_address": {
                    "name": "Mock Buyer 2",
                    "phone_number": "0909000002",
                    "address_line1": "45 Le Loi",
                    "city": "Ho Chi Minh City",
                    "district": "District 3",
                    "country": "VN",
                },
                "payment": {
                    "currency": "VND",
                    "total": "550000.00",
                    "payment_method": "BANK_TRANSFER",
                },
                "price": {
                    "currency": "VND",
                    "total_amount": "550000.00",
                    "shipping_fee": "0.00",
                    "discount": "0.00",
                    "tax_amount": "0.00",
                },
                "packages": [],
                "line_items": [
                    {
                        "id": "order_line_002",
                        "product_id": "prod_001",
                        "sku_id": "sku_prod_001_navy_m",
                        "seller_sku": "PKP049SKWW25NAWHM",
                        "quantity": 1,
                        "sale_price": "550000.00",
                        "subtotal": "550000.00",
                        "discount_amount": "0.00",
                        "tax_amount": "0.00",
                    }
                ],
            },
            {
                "id": "order_003",
                "order_id": "order_003",
                "status": "ON_HOLD",
                "payment_method": "CARD",
                "buyer_email": "buyer3@example.com",
                "buyer_message": "Need invoice",
                "create_time": "2026-06-29 07:30:00",
                "update_time": "2026-06-29 09:30:00",
                "recipient_address": {
                    "name": "Mock Buyer 3",
                    "phone_number": "",
                    "address_line1": "88 Hai Ba Trung",
                    "city": "Ho Chi Minh City",
                    "district": "District 1",
                    "country": "VN",
                },
                "payment": {
                    "currency": "VND",
                    "total": "550000.00",
                    "payment_method": "CARD",
                },
                "price": {
                    "currency": "VND",
                    "total_amount": "550000.00",
                    "shipping_fee": "20000.00",
                    "discount": "20000.00",
                    "tax_amount": "0.00",
                },
                "packages": [{"package_id": "pkg_003", "status": "ON_HOLD"}],
                "line_items": [
                    {
                        "id": "order_line_003",
                        "product_id": "prod_001",
                        "sku_id": "sku_prod_001_navy_s",
                        "seller_sku": "PKP049SKWW25NAWHS",
                        "quantity": 1,
                        "sale_price": "550000.00",
                        "subtotal": "550000.00",
                        "discount_amount": "0.00",
                        "tax_amount": "0.00",
                    }
                ],
            },
            {
                "id": "order_004",
                "order_id": "order_004",
                "status": "IN_TRANSIT",
                "payment_method": "COD",
                "buyer_email": "buyer4@example.com",
                "buyer_message": "Call before arrival",
                "create_time": "2026-06-28 16:00:00",
                "update_time": "2026-06-29 11:00:00",
                "recipient_address": {
                    "name": "Mock Buyer 4",
                    "phone_number": "0909000004",
                    "address_line1": "12 Tran Hung Dao",
                    "city": "Da Nang",
                    "district": "Hai Chau",
                    "country": "VN",
                },
                "payment": {
                    "currency": "VND",
                    "total": "550000.00",
                    "payment_method": "COD",
                },
                "price": {
                    "currency": "VND",
                    "total_amount": "550000.00",
                    "shipping_fee": "25000.00",
                    "discount": "0.00",
                    "tax_amount": "0.00",
                },
                "packages": [{"package_id": "pkg_004", "status": "IN_TRANSIT"}],
                "line_items": [
                    {
                        "id": "order_line_004",
                        "product_id": "prod_001",
                        "sku_id": "sku_prod_001_navy_xl",
                        "seller_sku": "PKP049SKWW25NAWHXL",
                        "quantity": 1,
                        "sale_price": "550000.00",
                        "subtotal": "550000.00",
                        "discount_amount": "0.00",
                        "tax_amount": "0.00",
                    }
                ],
            },
            {
                "id": "order_005",
                "order_id": "order_005",
                "status": "DELIVERED",
                "payment_method": "CARD",
                "buyer_email": "buyer5@example.com",
                "buyer_message": "",
                "create_time": "2026-06-27 10:00:00",
                "update_time": "2026-06-29 12:00:00",
                "recipient_address": {
                    "name": "Mock Buyer 5",
                    "phone_number": "0909000005",
                    "address_line1": "99 Bach Dang",
                    "city": "Ha Noi",
                    "district": "Hoan Kiem",
                    "country": "VN",
                },
                "payment": {
                    "currency": "VND",
                    "total": "550000.00",
                    "payment_method": "CARD",
                },
                "price": {
                    "currency": "VND",
                    "total_amount": "550000.00",
                    "shipping_fee": "30000.00",
                    "discount": "10000.00",
                    "tax_amount": "0.00",
                },
                "packages": [{"package_id": "pkg_005", "status": "DELIVERED"}],
                "line_items": [
                    {
                        "id": "order_line_005",
                        "product_id": "prod_001",
                        "sku_id": "sku_prod_001_wb_l",
                        "seller_sku": "PKP049SKWW25WHBLL",
                        "quantity": 1,
                        "sale_price": "550000.00",
                        "subtotal": "550000.00",
                        "discount_amount": "0.00",
                        "tax_amount": "0.00",
                    }
                ],
            },
            {
                "id": "order_006",
                "order_id": "order_006",
                "status": "COMPLETED",
                "payment_method": "CARD",
                "buyer_email": "buyer6@example.com",
                "buyer_message": "Completed smoothly",
                "create_time": "2026-06-26 14:00:00",
                "update_time": "2026-06-29 12:30:00",
                "recipient_address": {
                    "name": "Mock Buyer 6",
                    "phone_number": "0909000006",
                    "address_line1": "77 Vo Van Tan",
                    "city": "Can Tho",
                    "district": "Ninh Kieu",
                    "country": "VN",
                },
                "payment": {
                    "currency": "VND",
                    "total": "550000.00",
                    "payment_method": "CARD",
                },
                "price": {
                    "currency": "VND",
                    "total_amount": "550000.00",
                    "shipping_fee": "20000.00",
                    "discount": "0.00",
                    "tax_amount": "0.00",
                },
                "packages": [{"package_id": "pkg_006", "status": "DELIVERED"}],
                "line_items": [
                    {
                        "id": "order_line_006",
                        "product_id": "prod_001",
                        "sku_id": "sku_prod_001_wb_m",
                        "seller_sku": "PKP049SKWW25WHBLM",
                        "quantity": 1,
                        "sale_price": "550000.00",
                        "subtotal": "550000.00",
                        "discount_amount": "0.00",
                        "tax_amount": "0.00",
                    }
                ],
            },
            {
                "id": "order_007",
                "order_id": "order_007",
                "status": "CANCELLED",
                "payment_method": "COD",
                "buyer_email": "buyer7@example.com",
                "buyer_message": "Please cancel",
                "create_time": "2026-06-29 06:00:00",
                "update_time": "2026-06-29 06:30:00",
                "recipient_address": {
                    "name": "Mock Buyer 7",
                    "phone_number": "0909000007",
                    "address_line1": "15 Pasteur",
                    "city": "Ho Chi Minh City",
                    "district": "District 3",
                    "country": "VN",
                },
                "payment": {
                    "currency": "VND",
                    "total": "550000.00",
                    "payment_method": "COD",
                },
                "price": {
                    "currency": "VND",
                    "total_amount": "550000.00",
                    "shipping_fee": "0.00",
                    "discount": "0.00",
                    "tax_amount": "0.00",
                },
                "packages": [],
                "line_items": [
                    {
                        "id": "order_line_007",
                        "product_id": "prod_001",
                        "sku_id": "sku_prod_001_wb_s",
                        "seller_sku": "PKP049SKWW25WHBLS",
                        "quantity": 1,
                        "sale_price": "550000.00",
                        "subtotal": "550000.00",
                        "discount_amount": "0.00",
                        "tax_amount": "0.00",
                    }
                ],
            },
        ]

    def _mock_order_search_response(self, body=None):
        body = body or {}
        orders = self._mock_order_fixtures()
        requested_status = body.get("status") or body.get("order_status")
        if requested_status:
            if isinstance(requested_status, str):
                requested_statuses = {requested_status}
            else:
                requested_statuses = set(requested_status)
            orders = [order for order in orders if order.get("status") in requested_statuses]
        limit = int(body.get("page_size") or body.get("size") or body.get("limit") or len(orders) or 1)
        page_token = body.get("page_token") or body.get("cursor") or ""
        start_index = int(str(page_token).replace("page_", "") or 0) if page_token else 0
        paged_orders = orders[start_index : start_index + limit]
        next_index = start_index + limit
        next_page_token = "page_%s" % next_index if next_index < len(orders) else ""
        return {
            "code": 0,
            "message": "success",
            "data": {
                "orders": [
                    {
                        "id": order["id"],
                        "order_id": order["order_id"],
                        "status": order["status"],
                        "buyer_email": order.get("buyer_email"),
                        "update_time": order.get("update_time"),
                    }
                    for order in paged_orders
                ],
                "next_page_token": next_page_token,
            },
            "request_id": "mock-order-search",
        }

    def _mock_order_detail_response(self, params=None):
        params = params or {}
        raw_ids = params.get("ids") or params.get("order_ids") or ""
        requested_ids = {item.strip() for item in str(raw_ids).split(",") if item.strip()}
        orders = self._mock_order_fixtures()
        if requested_ids:
            orders = [order for order in orders if order["order_id"] in requested_ids or order["id"] in requested_ids]
        return {
            "code": 0,
            "message": "success",
            "data": {
                "orders": orders,
            },
            "request_id": "mock-order-detail",
        }

    def _mock_response_for_path(self, path, method=None, params=None, body=None):
        shop_cipher = self.shop.shop_cipher if self.shop else "mock-shop-cipher"
        params = params or {}
        body = body or {}
        fixtures = {
            "/authorization/202309/shops/auth": {
                "code": 0,
                "message": "success",
                "data": {
                    "access_token": "mock-access-token",
                    "refresh_token": "mock-refresh-token",
                    "access_token_expire_in": 7200,
                    "refresh_token_expire_in": 2592000,
                    "seller_name": "Mock Seller",
                },
                "request_id": "mock-token-exchange",
            },
            "/authorization/202309/token/refresh": {
                "code": 0,
                "message": "success",
                "data": {
                    "access_token": "mock-access-token-refreshed",
                    "refresh_token": "mock-refresh-token-refreshed",
                    "access_token_expire_in": 7200,
                    "refresh_token_expire_in": 2592000,
                },
                "request_id": "mock-token-refresh",
            },
            "/authorization/202309/shops": {
                "code": 0,
                "message": "success",
                "data": {
                    "shops": [
                        {
                            "shop_id": "1001",
                            "shop_cipher": shop_cipher,
                            "seller_name": "Mock Seller 1",
                            "region": "VN",
                        },
                        {
                            "shop_id": "1002",
                            "shop_cipher": "mock-shop-cipher-2",
                            "seller_name": "Mock Seller 2",
                            "region": "SG",
                        }
                    ]
                },
                "request_id": "mock-authorized-shops",
            },
            "/product/202309/categories": {
                "code": 0,
                "message": "success",
                "data": {
                    "categories": [
                        {
                            "id": "100",
                            "name": "Fashion",
                            "parent_id": "",
                            "is_leaf": False,
                        },
                        {
                            "id": "110",
                            "name": "Shirts",
                            "parent_id": "100",
                            "is_leaf": True,
                            "status": "AVAILABLE",
                        },
                        {
                            "id": "120",
                            "name": "Shoes",
                            "parent_id": "100",
                            "is_leaf": True,
                            "status": "AVAILABLE",
                        },
                    ]
                },
                "request_id": "mock-categories",
            },
            "/product/202309/categories/110/attributes": {
                "code": 0,
                "message": "success",
                "data": {
                    "attributes": [
                        {
                            "id": "A100",
                            "name": "Brand",
                            "description": "Brand displayed on the PDP.",
                            "is_required": True,
                            "attribute_scope": "product",
                            "input_type": "text",
                            "value_type": "string",
                            "values": [],
                        },
                        {
                            "id": "A110",
                            "name": "Color",
                            "description": "Main color variant.",
                            "is_required": True,
                            "attribute_scope": "sales",
                            "input_type": "enum",
                            "value_type": "string",
                            "is_multiple_selection": False,
                            "values": [
                                {"id": "RED", "name": "Red", "display_name": "Red"},
                                {"id": "BLUE", "name": "Blue", "display_name": "Blue"},
                            ],
                        },
                        {
                            "id": "A120",
                            "name": "Size",
                            "description": "Apparel size variant.",
                            "is_required": False,
                            "attribute_scope": "sales",
                            "input_type": "enum",
                            "value_type": "string",
                            "is_multiple_selection": False,
                            "values": [
                                {"id": "SIZE_S", "name": "S", "display_name": "S"},
                                {"id": "SIZE_M", "name": "M", "display_name": "M"},
                            ],
                        },
                    ]
                },
                "request_id": "mock-category-110-attributes",
            },
            "/product/202309/categories/120/attributes": {
                "code": 0,
                "message": "success",
                "data": {
                    "attributes": [
                        {
                            "id": "A200",
                            "name": "Shoe Size",
                            "is_required": True,
                            "attribute_scope": "sales",
                            "input_type": "number",
                            "value_type": "number",
                            "values": [],
                        },
                        {
                            "id": "A210",
                            "name": "Waterproof",
                            "is_required": False,
                            "attribute_scope": "product",
                            "input_type": "boolean",
                            "value_type": "boolean",
                            "values": [],
                        },
                    ]
                },
                "request_id": "mock-category-120-attributes",
            },
            "/product/202309/categories/110/rules": {
                "code": 0,
                "message": "success",
                "data": {
                    "category_id": "110",
                    "requires_leaf_category": True,
                    "brand": {"is_required": True},
                    "package_weight": {"is_required": True},
                    "package_dimension": {"is_required": False},
                    "certification": {"is_required": False},
                    "size_chart": {"is_required": False},
                    "image_min_count": 3,
                    "image_max_count": 9,
                    "title_max_length": 255,
                    "description_required": True,
                    "allowed_media": ["image"],
                    "required_attribute_ids": ["A100", "A110"],
                    "warnings": [
                        "Mock rule: product title should stay under 255 characters.",
                    ],
                },
                "request_id": "mock-category-110-rules",
            },
            "/product/202309/categories/120/rules": {
                "code": 0,
                "message": "success",
                "data": {
                    "category_id": "120",
                    "requires_leaf_category": True,
                    "brand": {"is_required": False},
                    "package_weight": {"is_required": True},
                    "package_dimension": {"is_required": True},
                    "certification": {"is_required": False},
                    "size_chart": {"is_required": True},
                    "image_min_count": 3,
                    "image_max_count": 9,
                    "title_max_length": 255,
                    "description_required": True,
                    "allowed_media": ["image"],
                    "required_attribute_ids": ["A200"],
                    "warnings": [
                        "Mock rule: size chart is recommended for footwear.",
                    ],
                },
                "request_id": "mock-category-120-rules",
            },
            "/logistics/202309/warehouses": {
                "code": 0,
                "message": "success",
                "data": {
                    "warehouses": [
                        {
                            "id": "W1",
                            "name": "Main Warehouse",
                            "warehouse_type": "SELLER_WAREHOUSE",
                            "sub_type": "DOMESTIC",
                            "region": "VN",
                            "address": {
                                "full_address": "123 Nguyen Hue, District 1, Ho Chi Minh City",
                                "city": "Ho Chi Minh City",
                                "district": "District 1",
                                "country": "VN",
                            },
                        },
                        {
                            "id": "W2",
                            "name": "Overflow Warehouse",
                            "warehouse_type": "SELLER_WAREHOUSE",
                            "sub_type": "DOMESTIC",
                            "region": "VN",
                            "address": {
                                "full_address": "456 Tran Hung Dao, District 5, Ho Chi Minh City",
                                "city": "Ho Chi Minh City",
                                "district": "District 5",
                                "country": "VN",
                            },
                        },
                    ]
                },
                "request_id": "mock-warehouses",
            },
            "/product/202309/products/search": {
                "code": 0,
                "message": "success",
                "data": {
                    "products": [
                        {
                            "id": "prod_001",
                            "status": "ACTIVATE",
                            "title": "Chân váy xẻ tà, 2 lớp - Mock Import",
                        }
                    ],
                    "next_page_token": "",
                },
                "request_id": "mock-product-search",
            },
            "/product/202309/products/prod_001": {
                "code": 0,
                "message": "success",
                "data": {
                    "id": "prod_001",
                    "title": "Chân váy xẻ tà, 2 lớp - Mock Import",
                    "status": "ACTIVATE",
                    "audit_status": "APPROVED",
                    "category_id": "110",
                    "skus": [
                        {
                            "id": "sku_prod_001_navy_l",
                            "seller_sku": "PKP049SKWW25NAWHL",
                            "sku_name": "navy phoi trang, L",
                            "barcode": "8935364313928",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 5}],
                        },
                        {
                            "id": "sku_prod_001_navy_m",
                            "seller_sku": "PKP049SKWW25NAWHM",
                            "sku_name": "navy phoi trang, M",
                            "barcode": "8935364313911",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 6}],
                        },
                        {
                            "id": "sku_prod_001_navy_s",
                            "seller_sku": "PKP049SKWW25NAWHS",
                            "sku_name": "navy phoi trang, S",
                            "barcode": "8935364313904",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 7}],
                        },
                        {
                            "id": "sku_prod_001_navy_xl",
                            "seller_sku": "PKP049SKWW25NAWHXL",
                            "sku_name": "navy phoi trang, XL",
                            "barcode": "8935364313935",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 8}],
                        },
                        {
                            "id": "sku_prod_001_wb_l",
                            "seller_sku": "PKP049SKWW25WHBLL",
                            "sku_name": "trang phoi den, L",
                            "barcode": "8935364313881",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 9}],
                        },
                        {
                            "id": "sku_prod_001_wb_m",
                            "seller_sku": "PKP049SKWW25WHBLM",
                            "sku_name": "trang phoi den, M",
                            "barcode": "8935364313874",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 10}],
                        },
                        {
                            "id": "sku_prod_001_wb_s",
                            "seller_sku": "PKP049SKWW25WHBLS",
                            "sku_name": "trang phoi den, S",
                            "barcode": "8935364313867",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 11}],
                        },
                        {
                            "id": "sku_prod_001_wb_xl",
                            "seller_sku": "PKP049SKWW25WHBLXL",
                            "sku_name": "trang phoi den, XL",
                            "barcode": "8935364313898",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 12}],
                        },
                        {
                            "id": "sku_prod_001_wp_l",
                            "seller_sku": "PKP049SKWW25WHPL",
                            "sku_name": "trang phoi hong, L",
                            "barcode": "8935364313843",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 13}],
                        },
                        {
                            "id": "sku_prod_001_wp_m",
                            "seller_sku": "PKP049SKWW25WHPM",
                            "sku_name": "trang phoi hong, M",
                            "barcode": "8935364313836",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 14}],
                        },
                        {
                            "id": "sku_prod_001_wp_s",
                            "seller_sku": "PKP049SKWW25WHPS",
                            "sku_name": "trang phoi hong, S",
                            "barcode": "8935364313829",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 15}],
                        },
                        {
                            "id": "sku_prod_001_wp_xl",
                            "seller_sku": "PKP049SKWW25WHPXL",
                            "sku_name": "trang phoi hong, XL",
                            "barcode": "8935364313850",
                            "price": {"amount": "550000.00", "currency": "VND"},
                            "inventory": [{"warehouse_id": "W1", "quantity": 16}],
                        },
                    ],
                },
                "request_id": "mock-get-product",
            },
            "/product/202309/products": {
                "code": 0,
                "message": "success",
                "data": {
                    "product_id": "%s_%s"
                    % (
                        "draft" if body.get("save_mode") == "AS_DRAFT" else "prod",
                        hashlib.sha1(str(body.get("title") or "mock-product").encode("utf-8")).hexdigest()[:12],
                    ),
                    "status": "DRAFT" if body.get("save_mode") == "AS_DRAFT" else "PENDING",
                    "audit_status": "PENDING",
                    "skus": [
                        {
                            "seller_sku": sku.get("seller_sku"),
                            "sku_id": "sku_%s" % hashlib.sha1(
                                str(sku.get("seller_sku") or "sku").encode("utf-8")
                            ).hexdigest()[:12],
                        }
                        for sku in body.get("skus", [])
                    ],
                },
                "request_id": "mock-create-product",
            },
            "/product/202309/products/activate": {
                "code": 0,
                "message": "success",
                "data": {
                    "status": "PENDING",
                    "audit_status": "PENDING",
                },
                "request_id": "mock-activate-product",
            },
            "/product/202309/products/draft_mock_product/inventory/update": {
                "code": 0,
                "message": "success",
                "data": {
                    "success": True,
                },
                "request_id": "mock-update-inventory",
            },
            "/product/202309/products/draft_mock_product/prices/update": {
                "code": 0,
                "message": "success",
                "data": {
                    "success": True,
                },
                "request_id": "mock-update-price",
            },
        }
        if path == "/order/202309/orders/search":
            return self._mock_order_search_response(body=body)
        if path == "/order/202309/orders":
            return self._mock_order_detail_response(params=params)
        if path in fixtures:
            return fixtures[path]
        if path.endswith("/partial_edit"):
            return {
                "code": 0,
                "message": "success",
                "data": {
                    "status": "PENDING",
                    "audit_status": "PENDING",
                },
                "request_id": "mock-partial-edit-product",
            }
        if method and method.upper() == "PUT" and path.startswith("/product/202309/products/") and path.count("/") == 4:
            product_id = path.rsplit("/", 1)[-1]
            return {
                "code": 0,
                "message": "success",
                "data": {
                    "id": product_id,
                    "status": "PENDING",
                    "audit_status": "PENDING",
                },
                "request_id": "mock-edit-product",
            }
        if path.startswith("/product/202309/products/") and path.count("/") == 4:
            product_id = path.rsplit("/", 1)[-1]
            return {
                "code": 0,
                "message": "success",
                "data": {
                    "id": product_id,
                    "title": "Mock TikTok Product",
                    "status": "DRAFT" if str(product_id).startswith("draft_") else "PENDING",
                    "audit_status": "PENDING",
                    "category_id": "110",
                    "skus": [],
                },
                "request_id": "mock-generic-get-product",
            }
        if path.endswith("/inventory/update"):
            return {
                "code": 0,
                "message": "success",
                "data": {
                    "success": True,
                },
                "request_id": "mock-update-inventory-generic",
            }
        if path.endswith("/prices/update"):
            return {
                "code": 0,
                "message": "success",
                "data": {
                    "success": True,
                },
                "request_id": "mock-update-price-generic",
            }
        return {
            "code": 0,
            "message": "success",
            "data": {
                "path": path,
            },
            "request_id": "mock-generic",
        }
