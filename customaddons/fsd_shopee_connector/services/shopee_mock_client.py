# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields

from .shopee_client_base import ShopeeClientBase
from .shopee_real_client import ShopeeRealClient


class ShopeeMockClient(ShopeeClientBase):
    HOSTS = {
        'mock': 'mock://shopee',
    }

    def build_authorize_url(self, redirect_url, state=None):
        return '%s?code=MOCK_CODE&shop_id=100000&state=%s' % (
            redirect_url,
            state or '',
        )

    def _partner_id(self):
        return int(self.account.partner_id or 0)

    def sign_request(self, path, timestamp, access_token=False, shop_id=False):
        return 'mock_sign_%s' % timestamp

    def get_access_token(self, code, shop_id=None):
        result = self.request(
            '/api/v2/auth/token/get',
            method='POST',
            body={
                'code': code,
                'shop_id': shop_id or self.account.shop_id or '100000',
            },
            operation='get_access_token',
            include_token=False,
        )
        return self._token_result(result['response'])

    def refresh_access_token(self):
        result = self.request(
            '/api/v2/auth/access_token/get',
            method='POST',
            body={
                'shop_id': self.account.shop_id or '100000',
                'refresh_token': self.account.refresh_token or 'mock_refresh_token',
            },
            operation='refresh_access_token',
            include_token=False,
        )
        return self._token_result(result['response'])

    def list_products(self, offset=0, page_size=50):
        result = self.request(
            '/api/v2/product/get_item_list',
            method='GET',
            params={
                'offset': offset,
                'page_size': page_size,
            },
            operation='import_product_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_item_base_info(self, item_id_list):
        if isinstance(item_id_list, (list, tuple, set)):
            item_ids = {str(item_id) for item_id in item_id_list}
        else:
            item_ids = {item_id.strip() for item_id in str(item_id_list or '').split(',') if item_id.strip()}
        products = [
            product
            for product in self._mock_product_payloads(shop_id=self.account.shop_id)
            if str(product.get('item_id')) in item_ids
        ]
        return {
            'item_list': products,
        }

    def get_model_list(self, item_id):
        product = next((
            product
            for product in self._mock_product_payloads(shop_id=self.account.shop_id)
            if str(product.get('item_id')) == str(item_id)
        ), {})
        model_id = product.get('model_id')
        if not model_id:
            return {'model': []}
        return {
            'model': [
                {
                    'model_id': int(model_id),
                    'model_sku': product.get('seller_sku'),
                },
            ],
        }

    def get_shop_info(self):
        result = self.request(
            '/api/v2/shop/get_shop_info',
            method='GET',
            params={},
            operation='get_shop_info_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_order_list(
        self,
        time_from,
        time_to,
        order_status,
        time_range_field='create_time',
        page_size=50,
        cursor='',
    ):
        result = self.request(
            '/api/v2/order/get_order_list',
            method='GET',
            params={
                'time_range_field': time_range_field,
                'time_from': int(time_from),
                'time_to': int(time_to),
                'page_size': int(page_size),
                'order_status': order_status,
                'cursor': cursor,
            },
            operation='get_order_list_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_order_detail(self, order_sn_list, response_optional_fields=None):
        if isinstance(order_sn_list, (list, tuple, set)):
            order_sn_list = ','.join(order_sn_list)
        result = self.request(
            '/api/v2/order/get_order_detail',
            method='GET',
            params={
                'order_sn_list': order_sn_list,
                'response_optional_fields': response_optional_fields or (
                    'buyer_user_id,buyer_username,recipient_address,item_list,total_amount,'
                    'payment_method,package_list,shipping_carrier,logistics_status'
                ),
            },
            operation='get_order_detail_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_tracking_number(self, order_sn, package_number=None):
        result = self.request(
            '/api/v2/logistics/get_tracking_number',
            method='GET',
            params={
                'order_sn': order_sn,
                'package_number': package_number or '',
            },
            operation='get_tracking_number_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_categories(self):
        result = self.request(
            '/api/v2/product/get_category',
            method='GET',
            params={},
            operation='get_category_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_attribute_tree(self, category_id_list, language='en'):
        payload = {'category_id_list': [int(value) for value in category_id_list], 'language': language}
        ShopeeRealClient.validate_payload_schema('get_attribute_tree', payload)
        result = self.request(
            '/api/v2/product/get_attribute_tree', method='GET', params=payload,
            operation='get_attribute_tree_mock', include_token=True,
        )
        return result['response'].get('response', {})

    def search_attribute_value_list(self, attribute_id, value_name='', cursor=0, limit=50):
        payload = {
            'attribute_id': int(attribute_id), 'value_name': value_name or '',
            'cursor': int(cursor), 'limit': int(limit),
        }
        ShopeeRealClient.validate_payload_schema('search_attribute_value_list', payload)
        result = self.request(
            '/api/v2/product/search_attribute_value_list', method='GET', params=payload,
            operation='search_attribute_value_list_mock', include_token=True,
        )
        return result['response'].get('response', {})

    def get_brand_list(self, category_id, offset=0, page_size=100, status=1, language='en'):
        payload = {
            'category_id': int(category_id), 'offset': int(offset), 'page_size': int(page_size),
            'status': int(status), 'language': language,
        }
        ShopeeRealClient.validate_payload_schema('get_brand_list', payload)
        result = self.request(
            '/api/v2/product/get_brand_list', method='GET', params=payload,
            operation='get_brand_list_mock', include_token=True,
        )
        return result['response'].get('response', {})

    def get_item_limit(self, category_id):
        payload = {'category_id': int(category_id)}
        ShopeeRealClient.validate_payload_schema('get_item_limit', payload)
        result = self.request(
            '/api/v2/product/get_item_limit', method='GET', params=payload,
            operation='get_item_limit_mock', include_token=True,
        )
        return result['response'].get('response', {})

    def get_size_chart_list(self, category_id):
        payload = {'category_id': int(category_id)}
        ShopeeRealClient.validate_payload_schema('get_size_chart_list', payload)
        result = self.request(
            '/api/v2/global_product/get_size_chart_list', method='GET', params=payload,
            operation='get_size_chart_list_mock', include_token=True,
        )
        return result['response'].get('response', {})

    def get_logistics_channel_list(self):
        ShopeeRealClient.validate_payload_schema('get_channel_list', {})
        result = self.request(
            '/api/v2/logistics/get_channel_list', method='GET', params={},
            operation='get_channel_list_mock', include_token=True,
        )
        return result['response'].get('response', {})

    def add_item(self, payload):
        ShopeeRealClient.validate_payload_schema('add_item', payload)
        self._validate_mock_add_item_contract(payload)
        result = self.request(
            '/api/v2/product/add_item',
            method='POST',
            body=payload,
            operation='add_item_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def upload_image(self, image_data, image_name=None):
        result = self.request(
            '/api/v2/media_space/upload_image',
            method='POST',
            body={
                'image_data': image_data,
                'image_name': image_name or 'mock-product-image',
            },
            operation='upload_image_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def init_tier_variation(self, payload):
        result = self.request(
            '/api/v2/product/init_tier_variation',
            method='POST',
            body=payload,
            operation='init_tier_variation_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_shipping_parameter(self, order_sn, package_number=None):
        result = self.request(
            '/api/v2/logistics/get_shipping_parameter',
            method='GET',
            params={
                'order_sn': order_sn,
                'package_number': package_number or '',
            },
            operation='get_shipping_parameter_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def ship_order(self, order_sn, package_number=None, pickup=None, dropoff=None, non_integrated=None):
        result = self.request(
            '/api/v2/logistics/ship_order',
            method='POST',
            body={
                'order_sn': order_sn,
                'package_number': package_number or '',
                'pickup': pickup or {},
                'dropoff': dropoff or {},
                'non_integrated': non_integrated or {},
            },
            operation='ship_order_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def update_stock(self, item_id, model_id=False, stock=0):
        stock_item = {
            'seller_stock': [{'stock': int(stock)}],
        }
        if model_id:
            stock_item['model_id'] = int(model_id)
        result = self.request(
            '/api/v2/product/update_stock',
            method='POST',
            body={
                'item_id': int(item_id),
                'stock_list': [stock_item],
            },
            operation='update_stock_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def delete_item(self, item_id):
        result = self.request(
            '/api/v2/product/delete_item',
            method='POST',
            body={
                'item_id': int(item_id),
            },
            operation='delete_item_mock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def _send_request(self, method, path, url, params, body, timeout):
        shop_id = str((body or {}).get('shop_id') or self.account.shop_id or '100000')
        if path == '/api/v2/shop/get_shop_info':
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-shop-info-request',
                'response': {
                    'shop_id': int(shop_id),
                    'shop_name': self.account.name or 'Mock Shopee Shop',
                    'region': 'VN',
                    'status': 'NORMAL',
                    'sip_affi_shops': [],
                },
            }
        if path == '/api/v2/product/get_attribute_tree':
            category_ids = params.get('category_id_list') or []
            return {
                'error': '', 'message': '', 'request_id': 'mock-attribute-tree-request',
                'response': {'list': [self._mock_attribute_tree(int(category_id)) for category_id in category_ids]},
            }
        if path == '/api/v2/product/search_attribute_value_list':
            values = self._mock_attribute_values(int(params.get('attribute_id') or 0))
            keyword = (params.get('value_name') or '').lower()
            if keyword:
                values = [value for value in values if keyword in value['name'].lower()]
            return {'error': '', 'message': '', 'request_id': 'mock-search-attribute-request', 'response': {
                'value_list': values, 'has_next_page': False, 'next_offset': 0,
            }}
        if path == '/api/v2/product/get_brand_list':
            return {'error': '', 'message': '', 'request_id': 'mock-brand-list-request', 'response': {
                'brand_list': [
                    {'brand_id': 0, 'original_brand_name': 'No Brand', 'display_brand_name': 'No Brand'},
                    {'brand_id': 70001, 'original_brand_name': 'Mock Brand', 'display_brand_name': 'Mock Brand'},
                ],
                'has_next_page': False, 'next_offset': 0,
                'is_mandatory': int(params.get('category_id') or 0) == 100001,
            }}
        if path == '/api/v2/product/get_item_limit':
            category_id = int(params.get('category_id') or 0)
            return {'error': '', 'message': '', 'request_id': 'mock-item-limit-request', 'response': {
                'weight_limit': {'weight_mandatory': True},
                'dimension_limit': {'dimension_mandatory': category_id in (100001, 200001)},
                'gtin_limit': {'gtin_validation_rule': 'FLEXIBLE' if category_id == 100001 else 'OPTIONAL'},
                'size_chart_limit': {
                    'size_chart_mandatory': False,
                    'support_image_size_chart': category_id in (100001, 200001),
                    'support_template_size_chart': category_id in (100001, 200001),
                },
                'dts_limit': {'days_to_ship_limit': {'min_limit': 3, 'max_limit': 30}, 'non_pre_order_days_to_ship': 2},
            }}
        if path == '/api/v2/global_product/get_size_chart_list':
            category_id = int(params.get('category_id') or 0)
            size_chart_list = []
            if category_id in (100001, 200001):
                size_chart_list = [
                    {'size_chart_id': 700024641},
                    {'size_chart_id': 700024642},
                ]
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-size-chart-list-request',
                'response': {
                    'size_chart_list': size_chart_list,
                },
            }
        if path == '/api/v2/logistics/get_channel_list':
            return {'error': '', 'message': '', 'request_id': 'mock-channel-list-request', 'response': {
                'logistics_channel_list': [
                    {
                        'logistics_channel_id': 28016, 'logistics_channel_name': 'Mock Shopee Xpress',
                        'enabled': True, 'force_enable': True, 'compulsory_channel': True,
                        'fee_type': 'SIZE_INPUT',
                        'weight_limit': {'item_min_weight': 0.01, 'item_max_weight': 50.0},
                        'item_max_dimension': {'height': 100, 'width': 100, 'length': 100, 'dimension_sum': 200},
                        'volume_limit': {'item_max_volume': 1000000}, 'channel_relation_rules': [],
                    },
                    {
                        'logistics_channel_id': 28017, 'logistics_channel_name': 'Mock Custom Courier',
                        'enabled': True, 'force_enable': False, 'compulsory_channel': False,
                        'fee_type': 'CUSTOM_PRICE', 'channel_relation_rules': [],
                    },
                ],
            }}
        if path == '/api/v2/order/get_order_list':
            status = params.get('order_status')
            order_by_status = {
                'UNPAID': ['MOCK-UNPAID-001'],
                'READY_TO_SHIP': ['MOCK-READY-001'],
                'PROCESSED': ['MOCK-PROCESSED-001'],
                'SHIPPED': ['MOCK-SHIPPED-001'],
                'TO_CONFIRM_RECEIVE': ['MOCK-TO-CONFIRM-001'],
                'TO_RETURN': ['MOCK-TO-RETURN-001'],
                'COMPLETED': ['MOCK-COMPLETED-001'],
            }
            order_list = [{'order_sn': order_sn} for order_sn in order_by_status.get(status, [])]
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-order-list-request-%s' % status,
                'response': {
                    'more': False,
                    'next_cursor': '',
                    'order_list': order_list,
                },
            }
        if path == '/api/v2/order/get_order_detail':
            order_sn_list = (params.get('order_sn_list') or '').split(',')
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-order-detail-request',
                'response': {
                    'order_list': [
                        self._mock_order_detail(order_sn.strip())
                        for order_sn in order_sn_list
                        if order_sn.strip()
                    ],
                },
            }
        if path == '/api/v2/logistics/get_tracking_number':
            order_sn = params.get('order_sn') or 'MOCK-READY-001'
            package_number = params.get('package_number') or 'PKG-%s' % order_sn.replace('-', '')
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-tracking-number-request',
                'response': {
                    'order_sn': order_sn,
                    'package_number': package_number,
                    'tracking_number': 'SPXVN%s' % order_sn.replace('-', '')[-8:],
                    'shipping_carrier': 'Shopee Xpress',
                    'logistics_status': 'LOGISTICS_READY',
                },
            }
        if path == '/api/v2/logistics/get_shipping_parameter':
            order_sn = params.get('order_sn') or 'MOCK-READY-001'
            package_number = params.get('package_number') or 'PKG-%s' % order_sn.replace('-', '')
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-shipping-parameter-request',
                'response': {
                    'order_sn': order_sn,
                    'package_number': package_number,
                    'pickup': {
                        'address_list': [{'address_id': 100001, 'address': 'Mock pickup address'}],
                        'time_slot_list': [{'pickup_time_id': 'MOCK-PICKUP-TIME-1'}],
                    },
                    'dropoff': {
                        'branch_list': [{'branch_id': 200001, 'name': 'Mock dropoff branch'}],
                    },
                    'non_integrated': {},
                },
            }
        if path == '/api/v2/logistics/ship_order':
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-ship-order-request',
                'response': {
                    'status': 'submitted',
                    'message': 'Mock Ship Order submitted successfully.',
                    'order_sn': (body or {}).get('order_sn'),
                    'package_number': (body or {}).get('package_number'),
                },
            }
        if path == '/api/v2/product/get_item_list':
            products = self._mock_product_payloads(
                offset=int(params.get('offset') or 0),
                page_size=int(params.get('page_size') or 50),
                shop_id=shop_id,
            )
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-product-list-request',
                'response': {
                    'total_count': self._mock_odoo_product_count(),
                    'products': products,
                },
            }
        if path == '/api/v2/product/get_category':
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-get-category-request',
                'response': {
                    'category_list': [
                        {
                            'category_id': 100000,
                            'parent_category_id': 0,
                            'category_name': 'Mock Fashion',
                            'has_children': True,
                        },
                        {
                            'category_id': 100001,
                            'parent_category_id': 100000,
                            'category_name': 'Mock Shirts',
                            'has_children': False,
                        },
                        {
                            'category_id': 200000,
                            'parent_category_id': 0,
                            'category_name': 'Mock Home',
                            'has_children': True,
                        },
                        {
                            'category_id': 200001,
                            'parent_category_id': 200000,
                            'category_name': 'Mock Kitchen',
                            'has_children': False,
                        },
                    ],
                },
            }
        if path == '/api/v2/media_space/upload_image':
            image_name = (body or {}).get('image_name') or 'mock-product-image'
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-upload-image-request',
                'response': {
                    'image_id': 'mock-image-%s' % sum(ord(char) for char in image_name),
                    'image_url': 'mock://media_space/%s' % image_name,
                },
            }
        if path == '/api/v2/product/add_item':
            seller_sku = (body or {}).get('item_sku') or ''
            product_id = self._mock_item_source_id([], seller_sku, item_name=(body or {}).get('item_name'))
            item_id = 900000000 + product_id
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-add-item-request',
                'response': {
                    'shop_id': int(shop_id),
                    'item_id': item_id,
                    'item_name': (body or {}).get('item_name'),
                    'item_status': 'NORMAL',
                },
            }
        if path == '/api/v2/product/init_tier_variation':
            model_payloads = (body or {}).get('model') or (body or {}).get('model_list') or []
            model_list = []
            for sequence, model_payload in enumerate(model_payloads, start=1):
                model_list.append({
                    'model_id': 910000000 + sequence,
                    'model_sku': model_payload.get('model_sku'),
                    'tier_index': model_payload.get('tier_index') or [],
                })
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-init-tier-variation-request',
                'response': {
                    'item_id': (body or {}).get('item_id'),
                    'standardise_tier_variation': (body or {}).get('standardise_tier_variation') or [],
                    'model': model_list,
                },
            }
        if path == '/api/v2/product/delete_item':
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-delete-item-request',
                'response': {
                    'item_id': (body or {}).get('item_id'),
                    'item_status': 'DELETED',
                    'success': True,
                },
            }
        if path == '/api/v2/product/update_stock':
            stock_list = (body or {}).get('stock_list') or []
            success_list = []
            for stock_item in stock_list:
                success = {
                    'item_id': (body or {}).get('item_id'),
                }
                if stock_item.get('model_id'):
                    success['model_id'] = stock_item.get('model_id')
                success_list.append(success)
            return {
                'error': '',
                'message': '',
                'request_id': 'mock-update-stock-request',
                'response': {
                    'item_id': (body or {}).get('item_id'),
                    'stock_list': stock_list,
                    'success_list': success_list,
                    'failure_list': [],
                    'success': True,
                },
            }
        if path == '/api/v2/auth/access_token/get':
            return {
                'code': 0,
                'message': 'mock refresh success',
                'request_id': 'mock-refresh-request',
                'access_token': 'mock_refreshed_access_token_%s' % shop_id,
                'refresh_token': 'mock_refreshed_refresh_token_%s' % shop_id,
                'expire_in': 14400,
                'shop_id': shop_id,
            }
        return {
            'code': 0,
            'message': 'mock success',
            'request_id': 'mock-request',
            'access_token': 'mock_access_token_%s' % shop_id,
            'refresh_token': 'mock_refresh_token_%s' % shop_id,
            'expire_in': 14400,
            'shop_id': shop_id,
        }

    def _token_result(self, response):
        expire_in = int(response.get('expire_in') or 14400)
        return {
            'access_token': response.get('access_token'),
            'refresh_token': response.get('refresh_token'),
            'expire_at': fields.Datetime.now() + timedelta(seconds=expire_in),
            'expire_in': expire_in,
            'shop_id': response.get('shop_id'),
            'raw': self._mask_payload(response),
            'request': {},
        }

    def _mock_order_detail(self, order_sn):
        status = 'READY_TO_SHIP'
        if 'UNPAID' in order_sn:
            status = 'UNPAID'
        elif 'PROCESSED' in order_sn:
            status = 'PROCESSED'
        elif 'SHIPPED' in order_sn:
            status = 'SHIPPED'
        elif 'TO-CONFIRM' in order_sn:
            status = 'TO_CONFIRM_RECEIVE'
        elif 'TO-RETURN' in order_sn:
            status = 'TO_RETURN'
        elif 'COMPLETED' in order_sn:
            status = 'COMPLETED'
        return {
            'order_sn': order_sn,
            'order_status': status,
            'create_time': 1717200000,
            'buyer_user_id': 10001,
            'buyer_username': 'mock_buyer_%s' % order_sn.lower(),
            'payment_method': 'COD',
            'total_amount': 100000,
            'shipping_carrier': 'Shopee Xpress',
            'logistics_status': 'LOGISTICS_READY',
            'package_list': [
                {
                    'package_number': 'PKG-%s' % order_sn.replace('-', ''),
                    'logistics_status': 'LOGISTICS_READY',
                    'shipping_carrier': 'Shopee Xpress',
                    'tracking_number': 'SPXVN%s' % order_sn.replace('-', '')[-8:],
                },
            ],
            'recipient_address': {
                'name': 'Mock Shopee Buyer',
                'phone': '0900000000',
                'full_address': 'Mock address, Ho Chi Minh City',
                'city': 'Ho Chi Minh City',
                'state': '',
                'zipcode': '700000',
                'region': 'VN',
            },
            'item_list': [
                self._mock_order_line(),
            ],
        }

    def _mock_product_payloads(self, offset=0, page_size=50, shop_id=False):
        products = self._mock_odoo_products(offset=offset, page_size=page_size)
        return [
            self._mock_product_payload(product, shop_id=shop_id)
            for product in products
        ]

    @staticmethod
    def _validate_mock_add_item_contract(payload):
        category_id = int(payload.get('category_id') or 0)
        if category_id == 100001:
            if not payload.get('dimension'):
                raise ValueError('Mock category 100001 requires dimension.')
            if not payload.get('brand'):
                raise ValueError('Mock category 100001 requires brand.')
            attribute_ids = {
                int(item.get('attribute_id') or 0)
                for item in payload.get('attribute_list') or []
                if isinstance(item, dict) and item.get('attribute_value_list')
            }
            if 4990 not in attribute_ids:
                raise ValueError('Mock category 100001 requires Material attribute 4990.')
            if not payload.get('gtin_code'):
                raise ValueError('Mock category 100001 requires a GTIN or 00.')
        enabled_logistics = {
            int(item.get('logistic_id') or 0)
            for item in payload.get('logistic_info') or []
            if isinstance(item, dict) and item.get('enabled') is True
        }
        if 28016 not in enabled_logistics:
            raise ValueError('Mock compulsory logistics channel 28016 must be enabled.')

    def _mock_attribute_tree(self, category_id):
        attributes = []
        if category_id in (100001, 200001):
            attributes.append({
                'attribute_id': 4990,
                'name': 'Material',
                'mandatory': category_id == 100001,
                'attribute_value_list': self._mock_attribute_values(4990),
                'attribute_info': {
                    'input_type': 1,
                    'input_validation_type': 2,
                    'format_type': 1,
                    'max_value_count': 1,
                    'attribute_unit_list': [],
                    'support_search_value': True,
                },
            })
        return {'category_id': category_id, 'attribute_tree': attributes, 'warning': ''}

    @staticmethod
    def _mock_attribute_values(attribute_id):
        if attribute_id != 4990:
            return []
        return [
            {'value_id': 32142, 'name': 'Cotton', 'value_unit': ''},
            {'value_id': 32143, 'name': 'Polyester', 'value_unit': ''},
            {'value_id': 32144, 'name': 'Nylon', 'value_unit': ''},
            {'value_id': 32145, 'name': 'Canvas', 'value_unit': ''},
        ]

    def _mock_odoo_products(self, offset=0, page_size=50):
        Product = self.account.env['product.product'].sudo()
        return Product.search(
            self._mock_odoo_product_domain(Product),
            offset=offset,
            limit=page_size,
            order='id',
        )

    def _mock_odoo_product_count(self):
        Product = self.account.env['product.product'].sudo()
        return Product.search_count(self._mock_odoo_product_domain(Product))

    def _mock_odoo_product_domain(self, Product):
        domain = [('default_code', '!=', False)]
        if 'active' in Product._fields:
            domain.append(('active', '=', True))
        if 'sale_ok' in Product._fields:
            domain.append(('sale_ok', '=', True))
        return domain

    def _mock_product_payload(self, product, shop_id=False):
        return {
            'shop_id': str(shop_id or self.account.shop_id or '100000'),
            'item_id': str(self._mock_item_id(product)),
            'model_id': str(self._mock_model_id(product) or ''),
            'seller_sku': product.default_code,
            'item_name': product.display_name,
        }

    def _mock_order_line(self):
        mapping = self.account.env['shopee.product.mapping'].sudo().search([
            ('account_id', '=', self.account.id),
            ('active', '=', True),
            ('product_id', '!=', False),
        ], limit=1, order='id')
        if mapping:
            product = mapping.product_id
            return {
                'item_id': int(mapping.item_id or self._mock_item_id(product)),
                'model_id': int(mapping.model_id or 0),
                'item_name': product.display_name,
                'model_name': '',
                'model_sku': mapping.seller_sku or product.default_code,
                'model_quantity_purchased': 1,
                'model_discounted_price': self._mock_product_price(product),
            }

        product = self._mock_odoo_products(offset=0, page_size=1)[:1]
        if product:
            return {
                'item_id': self._mock_item_id(product),
                'model_id': self._mock_model_id(product) or 0,
                'item_name': product.display_name,
                'model_name': '',
                'model_sku': product.default_code,
                'model_quantity_purchased': 1,
                'model_discounted_price': self._mock_product_price(product),
            }

        return {
            'item_id': 0,
            'model_id': 0,
            'item_name': 'Mock Shopee Product',
            'model_name': '',
            'model_sku': '',
            'model_quantity_purchased': 1,
            'model_discounted_price': 0.0,
        }

    def _mock_item_id(self, product):
        return 900000000 + product.id

    def _mock_model_id(self, product):
        product_template = product.product_tmpl_id
        variant_count = getattr(product_template, 'product_variant_count', 1)
        return 910000000 + product.id if variant_count > 1 else 0

    def _mock_product_price(self, product):
        if 'lst_price' in product._fields:
            return float(product.lst_price or 0.0)
        if 'list_price' in product._fields:
            return float(product.list_price or 0.0)
        return 0.0

    def _find_product_by_sku(self, seller_sku):
        if not seller_sku:
            return self.account.env['product.product']
        return self.account.env['product.product'].sudo().search([
            ('default_code', '=', seller_sku),
        ], limit=1)

    def _mock_item_source_id(self, model_payloads, seller_sku, item_name=False):
        product_ids = [
            int(model_payload.get('odoo_product_id'))
            for model_payload in model_payloads
            if model_payload.get('odoo_product_id')
        ]
        if product_ids:
            product = self.account.env['product.product'].sudo().browse(product_ids[0])
            if product:
                return product.product_tmpl_id.id
        product = self._find_product_by_sku(seller_sku)
        if product:
            return product.product_tmpl_id.id
        if item_name:
            template = self.account.env['product.template'].sudo().search([
                ('name', '=', item_name),
            ], limit=1)
            if template:
                return template.id
        return sum(ord(char) for char in seller_sku) % 1000000
