# -*- coding: utf-8 -*-
import base64
import binascii
from datetime import timedelta
from urllib.parse import urlencode

import requests

from odoo import fields

from .shopee_client_base import ShopeeClientBase, ShopeeClientError, ShopeeClientTransientError


class ShopeeRealClient(ShopeeClientBase):
    AUTH_PATH = '/api/v2/shop/auth_partner'
    GET_TOKEN_PATH = '/api/v2/auth/token/get'
    REFRESH_TOKEN_PATH = '/api/v2/auth/access_token/get'
    GET_ORDER_LIST_PATH = '/api/v2/order/get_order_list'
    GET_ORDER_DETAIL_PATH = '/api/v2/order/get_order_detail'
    GET_SHOP_INFO_PATH = '/api/v2/shop/get_shop_info'
    GET_TRACKING_NUMBER_PATH = '/api/v2/logistics/get_tracking_number'
    SHIP_ORDER_PATH = '/api/v2/logistics/ship_order'
    GET_SHIPPING_PARAMETER_PATH = '/api/v2/logistics/get_shipping_parameter'
    GET_CATEGORY_PATH = '/api/v2/product/get_category'
    GET_ATTRIBUTE_TREE_PATH = '/api/v2/product/get_attribute_tree'
    SEARCH_ATTRIBUTE_VALUE_PATH = '/api/v2/product/search_attribute_value_list'
    GET_BRAND_LIST_PATH = '/api/v2/product/get_brand_list'
    GET_ITEM_LIMIT_PATH = '/api/v2/product/get_item_limit'
    GET_SIZE_CHART_LIST_PATH = '/api/v2/global_product/get_size_chart_list'
    GET_CHANNEL_LIST_PATH = '/api/v2/logistics/get_channel_list'
    UPLOAD_IMAGE_PATH = '/api/v2/media_space/upload_image'
    ADD_ITEM_PATH = '/api/v2/product/add_item'
    INIT_TIER_VARIATION_PATH = '/api/v2/product/init_tier_variation'
    GET_ITEM_BASE_INFO_PATH = '/api/v2/product/get_item_base_info'
    GET_MODEL_LIST_PATH = '/api/v2/product/get_model_list'
    UPDATE_STOCK_PATH = '/api/v2/product/update_stock'
    DELETE_ITEM_PATH = '/api/v2/product/delete_item'

    API_SAMPLES = {
        'get_shop_info': {
            'request': {},
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'shop_name': 'Sample Shopee Shop',
                    'region': 'VN',
                    'status': 'NORMAL',
                    'sip_affi_shops': [],
                },
            },
        },
        'get_order_list': {
            'request': {
                'time_range_field': 'create_time',
                'time_from': 1717200000,
                'time_to': 1717804800,
                'page_size': 20,
                'order_status': 'READY_TO_SHIP',
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'more': False,
                    'next_cursor': '',
                    'order_list': [{'order_sn': '240601ABCDEF'}],
                },
            },
        },
        'get_order_detail': {
            'request': {
                'order_sn_list': '240601ABCDEF',
                'response_optional_fields': 'buyer_user_id,buyer_username,recipient_address,item_list,total_amount',
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'order_list': [
                        {
                            'order_sn': '240601ABCDEF',
                            'order_status': 'READY_TO_SHIP',
                            'buyer_username': 'mock_buyer',
                            'recipient_address': {'name': 'Shopee Buyer', 'phone': '0900000000'},
                            'item_list': [
                                {
                                    'item_id': 900000001,
                                    'model_id': 0,
                                    'model_sku': 'MOCK-SKU-001',
                                    'item_name': 'Mock Shopee Product 1',
                                    'model_quantity_purchased': 1,
                                    'model_discounted_price': 100000,
                                },
                            ],
                            'total_amount': 100000,
                        },
                    ],
                },
            },
        },
        'get_tracking_number': {
            'request': {
                'order_sn': '240601ABCDEF',
                'package_number': 'OFG240601ABCDEF',
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'order_sn': '240601ABCDEF',
                    'package_number': 'OFG240601ABCDEF',
                    'tracking_number': 'SPXVN123456789',
                    'shipping_carrier': 'Shopee Xpress',
                },
            },
        },
        'get_category': {
            'request': {},
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'category_list': [
                        {
                            'category_id': 100001,
                            'parent_category_id': 100000,
                            'category_name': 'Sample Category',
                            'has_children': False,
                        },
                    ],
                },
            },
        },
        'get_attribute_tree': {
            'request': {'category_id_list': [100001], 'language': 'en'},
            'response': {'error': '', 'message': '', 'response': {'list': [{
                'category_id': 100001,
                'attribute_tree': [{
                    'attribute_id': 4990,
                    'name': 'Material',
                    'mandatory': True,
                    'attribute_value_list': [{'value_id': 32142, 'name': 'Cotton', 'value_unit': ''}],
                    'attribute_info': {'input_type': 1, 'max_value_count': 1},
                }],
            }]}},
        },
        'search_attribute_value_list': {
            'request': {'attribute_id': 4990, 'value_name': 'cotton', 'cursor': 0, 'limit': 50},
            'response': {'error': '', 'message': '', 'response': {'value_list': []}},
        },
        'get_brand_list': {
            'request': {'offset': 0, 'page_size': 100, 'category_id': 100001, 'status': 1, 'language': 'en'},
            'response': {'error': '', 'message': '', 'response': {
                'brand_list': [{'brand_id': 0, 'original_brand_name': 'No Brand', 'display_brand_name': 'No Brand'}],
                'has_next_page': False,
                'next_offset': 0,
                'is_mandatory': False,
            }},
        },
        'get_item_limit': {
            'request': {'category_id': 100001},
            'response': {'error': '', 'message': '', 'response': {
                'weight_limit': {'weight_mandatory': True},
                'dimension_limit': {'dimension_mandatory': False},
                'gtin_limit': {'gtin_validation_rule': 'OPTIONAL'},
                'size_chart_limit': {
                    'size_chart_mandatory': False,
                    'support_image_size_chart': True,
                    'support_template_size_chart': False,
                },
            }},
        },
        'get_size_chart_list': {
            'request': {'category_id': 100001},
            'response': {'error': '', 'message': '', 'response': {
                'size_chart_list': [{'size_chart_id': 700024641}],
            }},
        },
        'get_channel_list': {
            'request': {},
            'response': {'error': '', 'message': '', 'response': {'logistics_channel_list': [{
                'logistics_channel_id': 28016,
                'logistics_channel_name': 'Shopee Xpress',
                'enabled': True,
                'fee_type': 'SIZE_INPUT',
                'compulsory_channel': True,
            }]}},
        },
        'upload_image': {
            'request': {
                'image_data': 'BASE64_IMAGE_DATA',
                'image_name': 'sample-product-image',
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'image_id': 'sample_image_id',
                    'image_url': 'https://cf.shopee.vn/file/sample_image_id',
                },
            },
        },
        'add_item': {
            'request': {
                'item_name': 'Sample Product',
                'description': 'Sample description',
                'category_id': 100001,
                'image': {'image_id_list': ['sample_image_id']},
                'weight': 0.5,
                'condition': 'NEW',
                'dimension': {'package_height': 10, 'package_length': 20, 'package_width': 15},
                'logistic_info': [{'logistic_id': 28016, 'enabled': True}],
                'attribute_list': [],
                'original_price': 100000.0,
                'seller_stock': [{'stock': 10}],
                'item_sku': 'SAMPLE-SKU',
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'item_id': 900000001,
                },
            },
        },
        'init_tier_variation': {
            'request': {
                'item_id': 900000001,
                'standardise_tier_variation': [
                    {
                        'variation_id': 0,
                        'variation_group_id': 0,
                        'variation_name': 'Color',
                        'variation_option_list': [
                            {'variation_option_id': 0, 'variation_option_name': 'Red'},
                            {'variation_option_id': 0, 'variation_option_name': 'Blue'},
                        ],
                    },
                ],
                'model': [
                    {
                        'tier_index': [0],
                        'original_price': 100000.0,
                        'model_sku': 'SAMPLE-RED',
                        'seller_stock': [{'stock': 10}],
                    },
                ],
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'model': [
                        {'model_id': 910000001, 'model_sku': 'SAMPLE-RED'},
                    ],
                },
            },
        },
        'get_shipping_parameter': {
            'request': {
                'order_sn': '240601ABCDEF',
                'package_number': 'OFG240601ABCDEF',
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'order_sn': '240601ABCDEF',
                    'package_number': 'OFG240601ABCDEF',
                    'pickup': {
                        'address_list': [{'address_id': 100001}],
                        'time_slot_list': [{'pickup_time_id': 'PICKUP_TIME_ID'}],
                    },
                    'dropoff': {'branch_list': [{'branch_id': 200001}]},
                    'non_integrated': {},
                },
            },
        },
        'ship_order': {
            'request': {
                'order_sn': '240601ABCDEF',
                'package_number': 'OFG240601ABCDEF',
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'order_sn': '240601ABCDEF',
                    'package_number': 'OFG240601ABCDEF',
                },
            },
        },
        'update_stock': {
            'request': {
                'item_id': 900000001,
                'stock_list': [
                    {
                        'model_id': 910000002,
                        'seller_stock': [{'stock': 12}],
                    },
                ],
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'failure_list': [],
                    'success_list': [{'model_id': 910000002}],
                },
            },
        },
        'delete_item': {
            'request': {
                'item_id': 900000001,
            },
            'response': {
                'error': '',
                'message': '',
                'response': {
                    'item_id': 900000001,
                },
            },
        },
    }

    HOSTS = {
        'sandbox': 'https://partner.test-stable.shopeemobile.com',
        'production': 'https://partner.shopeemobile.com',
    }

    def build_authorize_url(self, redirect_url, state=None):
        timestamp = self._timestamp()
        params = {
            'partner_id': self._partner_id(),
            'timestamp': timestamp,
            'sign': self.sign_request(self.AUTH_PATH, timestamp),
            'redirect': redirect_url,
        }
        if state:
            params['state'] = state
        return '%s%s?%s' % (self._host(), self.AUTH_PATH, urlencode(params))

    def get_access_token(self, code, shop_id=None):
        payload = {
            'code': code,
            'partner_id': self._partner_id(),
            'shop_id': int(shop_id or self.account.shop_id),
        }
        result = self.request(
            self.GET_TOKEN_PATH,
            method='POST',
            body=payload,
            operation='get_access_token',
            include_token=False,
        )
        return self._token_result(result)

    def refresh_access_token(self):
        if not self.account.refresh_token:
            raise ShopeeClientError('Missing Shopee refresh token.')
        payload = {
            'partner_id': self._partner_id(),
            'shop_id': int(self.account.shop_id),
            'refresh_token': self.account.refresh_token,
        }
        result = self.request(
            self.REFRESH_TOKEN_PATH,
            method='POST',
            body=payload,
            operation='refresh_access_token',
            include_token=False,
        )
        return self._token_result(result)

    def list_products(self, offset=0, page_size=50):
        result = self.request(
            '/api/v2/product/get_item_list',
            method='GET',
            params={
                'offset': offset,
                'page_size': page_size,
                'item_status': 'NORMAL',
            },
            operation='import_product',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_item_base_info(self, item_id_list):
        if isinstance(item_id_list, (list, tuple, set)):
            item_id_list = ','.join(str(item_id) for item_id in item_id_list)
        result = self.request(
            self.GET_ITEM_BASE_INFO_PATH,
            method='GET',
            params={
                'item_id_list': item_id_list,
            },
            operation='get_item_base_info',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_model_list(self, item_id):
        result = self.request(
            self.GET_MODEL_LIST_PATH,
            method='GET',
            params={
                'item_id': int(item_id),
            },
            operation='get_model_list',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_shop_info(self):
        if not self.account.shop_id:
            raise ShopeeClientError('Missing Shopee shop ID.')
        if not self.account.access_token:
            raise ShopeeClientError('Missing Shopee access token.')
        params = {}
        self.validate_payload_schema('get_shop_info', params)
        result = self.request(
            self.GET_SHOP_INFO_PATH,
            method='GET',
            params=params,
            operation='get_shop_info',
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
        params = {
            'time_range_field': time_range_field,
            'time_from': int(time_from),
            'time_to': int(time_to),
            'page_size': int(page_size),
            'order_status': order_status,
        }
        if cursor:
            params['cursor'] = cursor
        self.validate_payload_schema('get_order_list', params)
        result = self.request(
            self.GET_ORDER_LIST_PATH,
            method='GET',
            params=params,
            operation='get_order_list',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_order_detail(self, order_sn_list, response_optional_fields=None):
        if isinstance(order_sn_list, (list, tuple, set)):
            order_sn_list = ','.join(order_sn_list)
        params = {
            'order_sn_list': order_sn_list,
            'response_optional_fields': response_optional_fields or (
                'buyer_user_id,buyer_username,recipient_address,item_list,total_amount,'
                'payment_method,package_list,shipping_carrier,logistics_status'
            ),
        }
        self.validate_payload_schema('get_order_detail', params)
        result = self.request(
            self.GET_ORDER_DETAIL_PATH,
            method='GET',
            params=params,
            operation='get_order_detail',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_tracking_number(self, order_sn, package_number=None):
        params = {
            'order_sn': order_sn,
        }
        if package_number:
            params['package_number'] = package_number
        self.validate_payload_schema('get_tracking_number', params)
        result = self.request(
            self.GET_TRACKING_NUMBER_PATH,
            method='GET',
            params=params,
            operation='get_tracking_number',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_shipping_parameter(self, order_sn, package_number=None):
        params = {
            'order_sn': order_sn,
        }
        if package_number:
            params['package_number'] = package_number
        self.validate_payload_schema('get_shipping_parameter', params)
        result = self.request(
            self.GET_SHIPPING_PARAMETER_PATH,
            method='GET',
            params=params,
            operation='get_shipping_parameter',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_categories(self):
        params = {}
        self.validate_payload_schema('get_category', params)
        result = self.request(
            self.GET_CATEGORY_PATH,
            method='GET',
            params=params,
            operation='get_category',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_attribute_tree(self, category_id_list, language='en'):
        category_ids = [int(category_id) for category_id in category_id_list]
        schema_payload = {'category_id_list': category_ids, 'language': language}
        self.validate_payload_schema('get_attribute_tree', schema_payload)
        params = {'category_id_list': ','.join(str(category_id) for category_id in category_ids)}
        if language:
            params['language'] = language
        result = self.request(
            self.GET_ATTRIBUTE_TREE_PATH,
            method='GET',
            params=params,
            operation='get_attribute_tree',
            include_token=True,
        )
        return result['response'].get('response', {})

    def search_attribute_value_list(self, attribute_id, value_name='', cursor=0, limit=50):
        params = {
            'attribute_id': int(attribute_id),
            'value_name': value_name or '',
            'cursor': int(cursor),
            'limit': int(limit),
        }
        self.validate_payload_schema('search_attribute_value_list', params)
        result = self.request(
            self.SEARCH_ATTRIBUTE_VALUE_PATH,
            method='GET',
            params=params,
            operation='search_attribute_value_list',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_brand_list(self, category_id, offset=0, page_size=100, status=1, language='en'):
        params = {
            'offset': int(offset),
            'page_size': int(page_size),
            'category_id': int(category_id),
            'status': int(status),
        }
        if language:
            params['language'] = language
        self.validate_payload_schema('get_brand_list', params)
        result = self.request(
            self.GET_BRAND_LIST_PATH,
            method='GET',
            params=params,
            operation='get_brand_list',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_item_limit(self, category_id):
        params = {'category_id': int(category_id)}
        self.validate_payload_schema('get_item_limit', params)
        result = self.request(
            self.GET_ITEM_LIMIT_PATH,
            method='GET',
            params=params,
            operation='get_item_limit',
            include_token=True,
        )
        raw_response = result['response']
        response = dict(raw_response.get('response', {}) or {})
        if raw_response.get('gtin_limit'):
            response['gtin_limit'] = raw_response['gtin_limit']
        return response

    def get_size_chart_list(self, category_id):
        params = {'category_id': int(category_id)}
        self.validate_payload_schema('get_size_chart_list', params)
        result = self.request(
            self.GET_SIZE_CHART_LIST_PATH,
            method='GET',
            params=params,
            operation='get_size_chart_list',
            include_token=True,
        )
        return result['response'].get('response', {})

    def get_logistics_channel_list(self):
        params = {}
        self.validate_payload_schema('get_channel_list', params)
        result = self.request(
            self.GET_CHANNEL_LIST_PATH,
            method='GET',
            params=params,
            operation='get_channel_list',
            include_token=True,
        )
        return result['response'].get('response', {})

    def upload_image(self, image_data, image_name=None):
        payload = {
            'image_data': image_data,
            'image_name': image_name or 'odoo-product-image',
        }
        self.validate_payload_schema('upload_image', payload)
        result = self.request(
            self.UPLOAD_IMAGE_PATH,
            method='POST',
            body=payload,
            operation='upload_image',
            include_token=True,
        )
        return result['response'].get('response', {})

    def add_item(self, payload):
        self.validate_payload_schema('add_item', payload)
        result = self.request(
            self.ADD_ITEM_PATH,
            method='POST',
            body=payload,
            operation='add_item',
            include_token=True,
        )
        return result['response'].get('response', {})

    def init_tier_variation(self, payload):
        self.validate_payload_schema('init_tier_variation', payload)
        result = self.request(
            self.INIT_TIER_VARIATION_PATH,
            method='POST',
            body=payload,
            operation='init_tier_variation',
            include_token=True,
        )
        return result['response'].get('response', {})

    def ship_order(self, order_sn, package_number=None, pickup=None, dropoff=None, non_integrated=None):
        payload = {
            'order_sn': order_sn,
        }
        if package_number:
            payload['package_number'] = package_number
        if pickup:
            payload['pickup'] = pickup
        if dropoff:
            payload['dropoff'] = dropoff
        if non_integrated:
            payload['non_integrated'] = non_integrated
        self.validate_payload_schema('ship_order', payload)
        result = self.request(
            self.SHIP_ORDER_PATH,
            method='POST',
            body=payload,
            operation='ship_order',
            include_token=True,
        )
        response = result['response'].get('response', {})
        if not response:
            response = {'status': 'submitted'}
        return response

    def update_stock(self, item_id, model_id=False, stock=0):
        stock_item = {
            'seller_stock': [{'stock': int(stock)}],
        }
        if model_id:
            stock_item['model_id'] = int(model_id)
        payload = {
            'item_id': int(item_id),
            'stock_list': [stock_item],
        }
        self.validate_payload_schema('update_stock', payload)
        result = self.request(
            self.UPDATE_STOCK_PATH,
            method='POST',
            body=payload,
            operation='update_stock',
            include_token=True,
        )
        return result['response'].get('response', {})

    def delete_item(self, item_id):
        payload = {
            'item_id': int(item_id),
        }
        self.validate_payload_schema('delete_item', payload)
        result = self.request(
            self.DELETE_ITEM_PATH,
            method='POST',
            body=payload,
            operation='delete_item',
            include_token=True,
        )
        return result['response'].get('response', {})

    def _request_content_type(self, path=False, method='GET'):
        if path == self.UPLOAD_IMAGE_PATH:
            return 'multipart/form-data'
        return super()._request_content_type(path=path, method=method)

    @classmethod
    def validate_payload_schema(cls, method_name, payload):
        validators = {
            'get_shop_info': cls._validate_get_shop_info_payload,
            'get_order_list': cls._validate_get_order_list_payload,
            'get_order_detail': cls._validate_get_order_detail_payload,
            'get_tracking_number': cls._validate_get_tracking_number_payload,
            'get_category': cls._validate_get_category_payload,
            'get_attribute_tree': cls._validate_get_attribute_tree_payload,
            'search_attribute_value_list': cls._validate_search_attribute_value_payload,
            'get_brand_list': cls._validate_get_brand_list_payload,
            'get_item_limit': cls._validate_get_item_limit_payload,
            'get_size_chart_list': cls._validate_get_size_chart_list_payload,
            'get_channel_list': cls._validate_get_channel_list_payload,
            'upload_image': cls._validate_upload_image_payload,
            'add_item': cls._validate_add_item_payload,
            'init_tier_variation': cls._validate_init_tier_variation_payload,
            'get_shipping_parameter': cls._validate_get_shipping_parameter_payload,
            'ship_order': cls._validate_ship_order_payload,
            'update_stock': cls._validate_update_stock_payload,
            'delete_item': cls._validate_delete_item_payload,
        }
        validators[method_name](payload)
        return True

    @staticmethod
    def _validate_get_shop_info_payload(payload):
        if payload != {}:
            raise ValueError('get_shop_info request payload must be empty.')

    @staticmethod
    def _validate_get_order_list_payload(payload):
        required = {
            'time_range_field': str,
            'time_from': int,
            'time_to': int,
            'page_size': int,
            'order_status': str,
        }
        ShopeeRealClient._validate_required_types(payload, required)
        if payload['time_range_field'] not in ('create_time', 'update_time'):
            raise ValueError('time_range_field must be create_time or update_time.')
        if payload['page_size'] < 1 or payload['page_size'] > 100:
            raise ValueError('page_size must be between 1 and 100.')

    @staticmethod
    def _validate_get_order_detail_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'order_sn_list': str,
            'response_optional_fields': str,
        })
        if not payload['order_sn_list']:
            raise ValueError('order_sn_list is required.')

    @staticmethod
    def _validate_get_tracking_number_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'order_sn': str,
        })
        if not payload['order_sn']:
            raise ValueError('order_sn is required.')
        if 'package_number' in payload and not isinstance(payload['package_number'], str):
            raise ValueError('package_number must be str.')

    @staticmethod
    def _validate_get_category_payload(payload):
        if payload != {}:
            raise ValueError('get_category request payload must be empty.')

    @staticmethod
    def _validate_get_attribute_tree_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {'category_id_list': list})
        category_ids = payload['category_id_list']
        if not category_ids or len(category_ids) > 20 or any(not isinstance(value, int) or value <= 0 for value in category_ids):
            raise ValueError('category_id_list must contain between 1 and 20 positive integers.')
        if 'language' in payload and not isinstance(payload['language'], str):
            raise ValueError('language must be str.')

    @staticmethod
    def _validate_search_attribute_value_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'attribute_id': int, 'value_name': str, 'cursor': int, 'limit': int,
        })
        if payload['attribute_id'] <= 0:
            raise ValueError('attribute_id must be greater than 0.')
        if payload['cursor'] < 0 or not 1 <= payload['limit'] <= 100:
            raise ValueError('cursor must be non-negative and limit must be between 1 and 100.')

    @staticmethod
    def _validate_get_brand_list_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'offset': int, 'page_size': int, 'category_id': int, 'status': int,
        })
        if payload['category_id'] <= 0 or not 1 <= payload['page_size'] <= 100:
            raise ValueError('Invalid category_id or page_size for get_brand_list.')
        if payload['status'] not in (1, 2):
            raise ValueError('brand status must be 1 or 2.')
        if 'language' in payload and not isinstance(payload['language'], str):
            raise ValueError('language must be str.')

    @staticmethod
    def _validate_get_item_limit_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {'category_id': int})
        if payload['category_id'] <= 0:
            raise ValueError('category_id must be greater than 0.')

    @staticmethod
    def _validate_get_size_chart_list_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {'category_id': int})
        if payload['category_id'] <= 0:
            raise ValueError('category_id must be greater than 0.')

    @staticmethod
    def _validate_get_channel_list_payload(payload):
        if payload != {}:
            raise ValueError('get_channel_list request payload must be empty.')

    @staticmethod
    def _validate_upload_image_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'image_data': str,
            'image_name': str,
        })
        if not payload['image_data']:
            raise ValueError('image_data is required.')
        if not payload['image_name']:
            raise ValueError('image_name is required.')

    @staticmethod
    def _validate_add_item_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'item_name': str,
            'description': str,
            'category_id': int,
            'image': dict,
            'weight': float,
            'condition': str,
            'logistic_info': list,
        })
        if not payload['item_name']:
            raise ValueError('item_name is required.')
        if not payload['description']:
            raise ValueError('description is required.')
        if payload['category_id'] <= 0:
            raise ValueError('category_id must be greater than 0.')
        image_ids = payload['image'].get('image_id_list')
        if not isinstance(image_ids, list) or not image_ids:
            raise ValueError('image.image_id_list is required.')
        if payload['weight'] <= 0:
            raise ValueError('weight must be greater than 0.')
        if payload['condition'] not in ('NEW', 'USED'):
            raise ValueError('condition must be NEW or USED.')
        if not payload['logistic_info']:
            raise ValueError('logistic_info is required.')
        for channel in payload['logistic_info']:
            if not isinstance(channel, dict) or not isinstance(channel.get('logistic_id'), int):
                raise ValueError('logistic_info.logistic_id must be int.')
            if not isinstance(channel.get('enabled'), bool):
                raise ValueError('logistic_info.enabled must be bool.')
            if 'size_id' in channel and not isinstance(channel['size_id'], int):
                raise ValueError('logistic_info.size_id must be int.')
            if 'shipping_fee' in channel and not isinstance(channel['shipping_fee'], (int, float)):
                raise ValueError('logistic_info.shipping_fee must be numeric.')
        dimension = payload.get('dimension')
        if dimension is not None:
            if not isinstance(dimension, dict):
                raise ValueError('dimension must be dict.')
            for field_name in ('package_height', 'package_length', 'package_width'):
                if not isinstance(dimension.get(field_name), int) or dimension[field_name] <= 0:
                    raise ValueError('dimension.%s must be a positive int.' % field_name)
        attribute_list = payload.get('attribute_list')
        if attribute_list is not None and not isinstance(attribute_list, list):
            raise ValueError('attribute_list must be list.')
        brand = payload.get('brand')
        if brand is not None and (not isinstance(brand, dict) or not isinstance(brand.get('brand_id'), int)):
            raise ValueError('brand.brand_id must be int.')
        pre_order = payload.get('pre_order')
        if pre_order is not None:
            if not isinstance(pre_order, dict) or not isinstance(pre_order.get('is_pre_order'), bool):
                raise ValueError('pre_order.is_pre_order must be bool.')
            if pre_order['is_pre_order'] and (not isinstance(pre_order.get('days_to_ship'), int) or pre_order['days_to_ship'] <= 0):
                raise ValueError('pre_order.days_to_ship must be a positive int.')
        size_chart = payload.get('size_chart_info')
        if size_chart is not None:
            if not isinstance(size_chart, dict):
                raise ValueError('size_chart_info must be dict.')
            if 'size_chart' in size_chart and not isinstance(size_chart['size_chart'], str):
                raise ValueError('size_chart_info.size_chart must be str.')
            if 'size_chart_id' in size_chart and not isinstance(size_chart['size_chart_id'], int):
                raise ValueError('size_chart_info.size_chart_id must be int.')
        if 'odoo_product_id' in payload or 'model_list' in payload:
            raise ValueError('add_item payload must not include Odoo internal model data.')
        if 'original_price' in payload and float(payload['original_price']) <= 0:
            raise ValueError('original_price must be greater than 0.')
        if 'seller_stock' in payload:
            seller_stock = payload['seller_stock']
            if not isinstance(seller_stock, list) or not seller_stock:
                raise ValueError('seller_stock must be a non-empty list.')
            for stock in seller_stock:
                if not isinstance(stock, dict) or not isinstance(stock.get('stock'), int) or stock['stock'] < 0:
                    raise ValueError('seller_stock.stock must be a non-negative int.')

    @staticmethod
    def _validate_init_tier_variation_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'item_id': int,
            'standardise_tier_variation': list,
            'model': list,
        })
        if payload['item_id'] <= 0:
            raise ValueError('item_id must be greater than 0.')
        if 'tier_variation' in payload:
            raise ValueError('Use standardise_tier_variation for init_tier_variation.')
        if not payload['standardise_tier_variation']:
            raise ValueError('standardise_tier_variation is required.')
        if len(payload['standardise_tier_variation']) > 2:
            raise ValueError('Shopee supports up to two variation tiers.')
        for tier in payload['standardise_tier_variation']:
            if not isinstance(tier, dict):
                raise ValueError('standardise_tier_variation item must be dict.')
            for integer_field in ('variation_id', 'variation_group_id'):
                if integer_field in tier and not isinstance(tier[integer_field], int):
                    raise ValueError('%s must be int.' % integer_field)
            if not tier.get('variation_name'):
                raise ValueError('standardise_tier_variation.variation_name is required.')
            option_list = tier.get('variation_option_list')
            if not isinstance(option_list, list) or not option_list:
                raise ValueError('standardise_tier_variation.variation_option_list is required.')
            for option in option_list:
                if not isinstance(option, dict):
                    raise ValueError('variation option must be dict.')
                if 'variation_option_id' in option and not isinstance(option['variation_option_id'], int):
                    raise ValueError('variation_option_id must be int.')
                if not option.get('variation_option_name'):
                    raise ValueError('variation_option_name is required.')
                if 'image_id' in option and not isinstance(option['image_id'], str):
                    raise ValueError('image_id must be str.')
        for model in payload['model']:
            if not isinstance(model, dict):
                raise ValueError('model item must be dict.')
            if 'odoo_product_id' in model:
                raise ValueError('init_tier_variation model must not include Odoo internal data.')
            if 'normal_stock' in model:
                raise ValueError('normal_stock is deprecated; use seller_stock for variation models.')
            tier_index = model.get('tier_index')
            if not isinstance(tier_index, list) or len(tier_index) != len(payload['standardise_tier_variation']):
                raise ValueError('model.tier_index must match standardise_tier_variation length.')
            if not model.get('model_sku'):
                raise ValueError('model_sku is required.')
            if float(model.get('original_price') or 0.0) <= 0:
                raise ValueError('original_price must be greater than 0.')
            seller_stock = model.get('seller_stock')
            if not isinstance(seller_stock, list) or not seller_stock:
                raise ValueError('seller_stock is required for every variation model.')
            for stock in seller_stock:
                if not isinstance(stock, dict) or not isinstance(stock.get('stock'), int) or stock['stock'] < 0:
                    raise ValueError('seller_stock.stock must be a non-negative int.')

    @staticmethod
    def _validate_get_shipping_parameter_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'order_sn': str,
        })
        if not payload['order_sn']:
            raise ValueError('order_sn is required.')
        if 'package_number' in payload and not isinstance(payload['package_number'], str):
            raise ValueError('package_number must be str.')

    @staticmethod
    def _validate_ship_order_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'order_sn': str,
        })
        if not payload['order_sn']:
            raise ValueError('order_sn is required.')
        if 'package_number' in payload and not isinstance(payload['package_number'], str):
            raise ValueError('package_number must be str.')
        for field_name in ('pickup', 'dropoff', 'non_integrated'):
            if field_name in payload and not isinstance(payload[field_name], dict):
                raise ValueError('%s must be dict.' % field_name)

    @staticmethod
    def _validate_update_stock_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'item_id': int,
            'stock_list': list,
        })
        if not payload['stock_list']:
            raise ValueError('stock_list is required.')
        for stock_item in payload['stock_list']:
            if not isinstance(stock_item, dict):
                raise ValueError('stock_list item must be dict.')
            if 'model_id' in stock_item and not isinstance(stock_item['model_id'], int):
                raise ValueError('model_id must be int.')
            seller_stock = stock_item.get('seller_stock')
            if not isinstance(seller_stock, list) or not seller_stock:
                raise ValueError('seller_stock is required.')
            for seller_stock_item in seller_stock:
                if not isinstance(seller_stock_item, dict):
                    raise ValueError('seller_stock item must be dict.')
                stock = seller_stock_item.get('stock')
                if not isinstance(stock, int):
                    raise ValueError('stock must be int.')
                if stock < 0:
                    raise ValueError('stock must be greater than or equal to 0.')

    @staticmethod
    def _validate_delete_item_payload(payload):
        ShopeeRealClient._validate_required_types(payload, {
            'item_id': int,
        })
        if payload['item_id'] <= 0:
            raise ValueError('item_id must be greater than 0.')

    @staticmethod
    def _validate_required_types(payload, required):
        for field_name, field_type in required.items():
            if field_name not in payload:
                raise ValueError('%s is required.' % field_name)
            if not isinstance(payload[field_name], field_type):
                raise ValueError('%s must be %s.' % (field_name, field_type.__name__))

    def _send_request(self, method, path, url, params, body, timeout):
        if path == self.UPLOAD_IMAGE_PATH:
            return self._send_upload_image_request(method, url, body, timeout)

        headers = {
            'Content-Type': 'application/json',
        }
        if self.account.access_token:
            headers['Authorization'] = self.account.access_token

        try:
            response = requests.request(
                method,
                url,
                json=body if method in ('POST', 'PUT', 'PATCH') else None,
                timeout=timeout,
                headers=headers,
            )
        except (requests.Timeout, requests.ConnectionError) as error:
            raise ShopeeClientTransientError('Shopee temporary request failure: %s' % error) from error
        except requests.RequestException as error:
            raise ShopeeClientError('Shopee request failed: %s' % error) from error

        response_payload = self._safe_json(response)
        if response.status_code in (429, 500, 502, 503, 504):
            raise ShopeeClientTransientError(
                'Shopee temporary HTTP %s: %s' % (response.status_code, response.text),
                response_payload={
                    'status_code': response.status_code,
                    'body': response.text,
                    'json': response_payload,
                },
            )
        if response.status_code >= 400:
            raise ShopeeClientError(
                'Shopee HTTP %s: %s' % (response.status_code, response.text),
                response_payload={
                    'status_code': response.status_code,
                    'body': response.text,
                    'json': response_payload,
                },
            )
        return response_payload

    def _send_upload_image_request(self, method, url, body, timeout):
        if method != 'POST':
            raise ShopeeClientError('Shopee image upload must use POST.')
        image_data = (body or {}).get('image_data')
        image_name = (body or {}).get('image_name') or 'odoo-product-image'
        try:
            image_content = base64.b64decode(image_data)
        except (TypeError, ValueError, binascii.Error) as error:
            raise ShopeeClientError('Shopee image upload requires valid base64 image data.') from error

        headers = {}
        if self.account.access_token:
            headers['Authorization'] = self.account.access_token

        try:
            response = requests.request(
                method,
                url,
                files={'image': (image_name, image_content)},
                timeout=timeout,
                headers=headers,
            )
        except (requests.Timeout, requests.ConnectionError) as error:
            raise ShopeeClientTransientError('Shopee temporary request failure: %s' % error) from error
        except requests.RequestException as error:
            raise ShopeeClientError('Shopee request failed: %s' % error) from error

        response_payload = self._safe_json(response)
        if response.status_code in (429, 500, 502, 503, 504):
            raise ShopeeClientTransientError(
                'Shopee temporary HTTP %s: %s' % (response.status_code, response.text),
                response_payload={
                    'status_code': response.status_code,
                    'body': response.text,
                    'json': response_payload,
                },
            )
        if response.status_code >= 400:
            raise ShopeeClientError(
                'Shopee HTTP %s: %s' % (response.status_code, response.text),
                response_payload={
                    'status_code': response.status_code,
                    'body': response.text,
                    'json': response_payload,
                },
            )
        return response_payload

    def _safe_json(self, response):
        try:
            return response.json()
        except ValueError as error:
            raise ShopeeClientError(
                'Shopee returned a non-JSON response: %s' % response.text,
                response_payload={'status_code': response.status_code, 'body': response.text},
            ) from error

    def _token_result(self, result):
        response = result['response']
        expire_in = int(response.get('expire_in') or response.get('access_token_expire_in') or 14400)
        return {
            'access_token': response.get('access_token'),
            'refresh_token': response.get('refresh_token'),
            'expire_at': fields.Datetime.now() + timedelta(seconds=expire_in),
            'expire_in': expire_in,
            'shop_id': response.get('shop_id') or (result['request'].get('body') or {}).get('shop_id'),
            'raw': self._mask_payload(response),
            'request': result['request'],
        }
