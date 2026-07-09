# -*- coding: utf-8 -*-
import unittest
from unittest.mock import patch

from odoo.addons.fsd_shopee_connector.services.shopee_client_base import (
    ShopeeClientBase,
    ShopeeClientError,
    ShopeeClientTransientError,
)
from odoo.addons.fsd_shopee_connector.services.shopee_real_client import ShopeeRealClient


class FakeAccount:
    environment = 'sandbox'
    partner_id = '1000'
    partner_key = 'fake_partner_key'
    shop_id = '100000'
    access_token = 'fake_access_token'

    def __init__(self):
        self.logs = []

    def _log_sync(self, **vals):
        self.logs.append(vals)


class RetryTestClient(ShopeeClientBase):
    HOSTS = {
        'sandbox': 'https://partner.test-stable.shopeemobile.com',
    }

    def __init__(self, account, outcomes):
        super().__init__(account)
        self.outcomes = list(outcomes)
        self.call_count = 0

    def _sleep_before_retry(self, attempt):
        return None

    def _send_request(self, method, path, url, params, body, timeout):
        self.call_count += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeResponse:
    def __init__(self, status_code, payload, text='response text'):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        return self._payload


class TestShopeeRealClientSchema(unittest.TestCase):

    def test_get_shop_info_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['get_shop_info']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('get_shop_info', sample))

    def test_get_shop_info_rejects_non_empty_payload(self):
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('get_shop_info', {'shop_id': 100000})

    def test_get_order_list_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['get_order_list']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('get_order_list', sample))

    def test_get_order_detail_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['get_order_detail']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('get_order_detail', sample))

    def test_get_tracking_number_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['get_tracking_number']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('get_tracking_number', sample))

    def test_get_category_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['get_category']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('get_category', sample))

    def test_product_requirement_request_samples_schema(self):
        for method_name in (
            'get_attribute_tree',
            'search_attribute_value_list',
            'get_brand_list',
            'get_item_limit',
            'get_size_chart_list',
            'get_channel_list',
        ):
            sample = ShopeeRealClient.API_SAMPLES[method_name]['request']
            self.assertTrue(ShopeeRealClient.validate_payload_schema(method_name, sample))

    def test_upload_image_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['upload_image']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('upload_image', sample))

    def test_add_item_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['add_item']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('add_item', sample))

    def test_init_tier_variation_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['init_tier_variation']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('init_tier_variation', sample))

    def test_get_shipping_parameter_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['get_shipping_parameter']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('get_shipping_parameter', sample))

    def test_ship_order_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['ship_order']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('ship_order', sample))

    def test_update_stock_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['update_stock']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('update_stock', sample))

    def test_delete_item_request_sample_schema(self):
        sample = ShopeeRealClient.API_SAMPLES['delete_item']['request']
        self.assertTrue(ShopeeRealClient.validate_payload_schema('delete_item', sample))

    def test_get_order_list_rejects_invalid_page_size(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['get_order_list']['request'])
        payload['page_size'] = 101
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('get_order_list', payload)

    def test_get_order_detail_rejects_empty_order_sn_list(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['get_order_detail']['request'])
        payload['order_sn_list'] = ''
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('get_order_detail', payload)

    def test_get_tracking_number_rejects_empty_order_sn(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['get_tracking_number']['request'])
        payload['order_sn'] = ''
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('get_tracking_number', payload)

    def test_get_category_rejects_non_empty_payload(self):
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('get_category', {'language': 'en'})

    def test_upload_image_rejects_empty_image_data(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['upload_image']['request'])
        payload['image_data'] = ''
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('upload_image', payload)

    def test_add_item_rejects_internal_model_data(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['add_item']['request'])
        payload['model_list'] = [{'odoo_product_id': 1}]
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('add_item', payload)

    def test_add_item_rejects_missing_logistics(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['add_item']['request'])
        payload['logistic_info'] = []
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('add_item', payload)

    def test_add_item_rejects_incomplete_dimension(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['add_item']['request'])
        payload['dimension'] = {'package_height': 10, 'package_length': 20}
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('add_item', payload)

    def test_get_attribute_tree_rejects_more_than_twenty_categories(self):
        payload = {'category_id_list': list(range(1, 22)), 'language': 'en'}
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('get_attribute_tree', payload)

    def test_get_brand_list_rejects_invalid_page_size(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['get_brand_list']['request'])
        payload['page_size'] = 101
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('get_brand_list', payload)

    def test_requirement_methods_call_official_paths(self):
        account = FakeAccount()
        client = ShopeeRealClient(account)
        response = {'request': {}, 'response': {'error': '', 'message': '', 'response': {}}}
        with patch.object(client, 'request', return_value=response) as request:
            client.get_attribute_tree([100001], language='en')
            request.assert_called_once_with(
                client.GET_ATTRIBUTE_TREE_PATH,
                method='GET',
                params={'category_id_list': '100001', 'language': 'en'},
                operation='get_attribute_tree',
                include_token=True,
            )
        with patch.object(client, 'request', return_value=response) as request:
            client.get_item_limit(100001)
            request.assert_called_once_with(
                client.GET_ITEM_LIMIT_PATH,
                method='GET',
                params={'category_id': 100001},
                operation='get_item_limit',
                include_token=True,
            )
        item_limit_response = {
            'request': {},
            'response': {
                'error': '',
                'message': '',
                'response': {'dimension_limit': {'dimension_mandatory': True}},
                'gtin_limit': {'gtin_validation_rule': 'FLEXIBLE'},
            },
        }
        with patch.object(client, 'request', return_value=item_limit_response):
            result = client.get_item_limit(100001)
        self.assertEqual(result['gtin_limit']['gtin_validation_rule'], 'FLEXIBLE')
        with patch.object(client, 'request', return_value=response) as request:
            client.get_size_chart_list(100001)
            request.assert_called_once_with(
                client.GET_SIZE_CHART_LIST_PATH,
                method='GET',
                params={'category_id': 100001},
                operation='get_size_chart_list',
                include_token=True,
            )
        with patch.object(client, 'request', return_value=response) as request:
            client.get_logistics_channel_list()
            request.assert_called_once_with(
                client.GET_CHANNEL_LIST_PATH,
                method='GET',
                params={},
                operation='get_channel_list',
                include_token=True,
            )

    def test_init_tier_variation_rejects_internal_model_data(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['init_tier_variation']['request'])
        payload['model'] = [dict(payload['model'][0], odoo_product_id=1)]
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('init_tier_variation', payload)

    def test_init_tier_variation_rejects_legacy_tier_variation_payload(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['init_tier_variation']['request'])
        payload.pop('standardise_tier_variation')
        payload['tier_variation'] = [{'name': 'Color', 'option_list': [{'option': 'Red'}]}]
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('init_tier_variation', payload)

    def test_init_tier_variation_rejects_normal_stock(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['init_tier_variation']['request'])
        payload['model'] = [dict(payload['model'][0], normal_stock=10)]
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('init_tier_variation', payload)

    def test_ship_order_rejects_empty_order_sn(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['ship_order']['request'])
        payload['order_sn'] = ''
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('ship_order', payload)

    def test_get_shipping_parameter_rejects_empty_order_sn(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['get_shipping_parameter']['request'])
        payload['order_sn'] = ''
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('get_shipping_parameter', payload)

    def test_ship_order_calls_real_api_path(self):
        account = FakeAccount()
        client = ShopeeRealClient(account)

        with patch.object(client, 'request', return_value={
            'request': {},
            'response': {
                'error': '',
                'message': '',
                'response': {'order_sn': '240601ABCDEF', 'package_number': 'OFG240601ABCDEF'},
            },
        }) as request:
            result = client.ship_order('240601ABCDEF', package_number='OFG240601ABCDEF')

        request.assert_called_once_with(
            client.SHIP_ORDER_PATH,
            method='POST',
            body={
                'order_sn': '240601ABCDEF',
                'package_number': 'OFG240601ABCDEF',
            },
            operation='ship_order',
            include_token=True,
        )
        self.assertEqual(result['order_sn'], '240601ABCDEF')

    def test_add_item_calls_real_api_path(self):
        account = FakeAccount()
        client = ShopeeRealClient(account)
        payload = dict(ShopeeRealClient.API_SAMPLES['add_item']['request'])

        with patch.object(client, 'request', return_value={
            'request': {},
            'response': {
                'error': '',
                'message': '',
                'response': {'item_id': 900000001},
            },
        }) as request:
            result = client.add_item(payload)

        request.assert_called_once_with(
            client.ADD_ITEM_PATH,
            method='POST',
            body=payload,
            operation='add_item',
            include_token=True,
        )
        self.assertEqual(result['item_id'], 900000001)

    def test_upload_image_real_client_uses_multipart(self):
        account = FakeAccount()
        client = ShopeeRealClient(account)

        with patch('odoo.addons.fsd_shopee_connector.services.shopee_real_client.requests.request') as request:
            request.return_value = FakeResponse(
                200,
                {
                    'error': '',
                    'message': '',
                    'response': {'image_id': 'sample_image_id'},
                },
            )
            result = client.upload_image('aW1hZ2U=', image_name='sample.png')

        self.assertEqual(result['image_id'], 'sample_image_id')
        self.assertIn('files', request.call_args.kwargs)
        self.assertNotIn('json', request.call_args.kwargs)
        self.assertEqual(request.call_args.kwargs['files']['image'][0], 'sample.png')

    def test_init_tier_variation_calls_real_api_path(self):
        account = FakeAccount()
        client = ShopeeRealClient(account)
        payload = dict(ShopeeRealClient.API_SAMPLES['init_tier_variation']['request'])

        with patch.object(client, 'request', return_value={
            'request': {},
            'response': {
                'error': '',
                'message': '',
                'response': {'model': [{'model_id': 910000001, 'model_sku': 'SAMPLE-RED'}]},
            },
        }) as request:
            result = client.init_tier_variation(payload)

        request.assert_called_once_with(
            client.INIT_TIER_VARIATION_PATH,
            method='POST',
            body=payload,
            operation='init_tier_variation',
            include_token=True,
        )
        self.assertEqual(result['model'][0]['model_id'], 910000001)

    def test_update_stock_rejects_negative_stock(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['update_stock']['request'])
        payload['stock_list'] = [
            {
                'model_id': 910000002,
                'seller_stock': [{'stock': -1}],
            },
        ]
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('update_stock', payload)

    def test_update_stock_rejects_empty_stock_list(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['update_stock']['request'])
        payload['stock_list'] = []
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('update_stock', payload)

    def test_delete_item_rejects_invalid_item_id(self):
        payload = dict(ShopeeRealClient.API_SAMPLES['delete_item']['request'])
        payload['item_id'] = 0
        with self.assertRaises(ValueError):
            ShopeeRealClient.validate_payload_schema('delete_item', payload)

    def test_delete_item_calls_real_api_path(self):
        account = FakeAccount()
        client = ShopeeRealClient(account)

        with patch.object(client, 'request', return_value={
            'request': {},
            'response': {
                'error': '',
                'message': '',
                'response': {'item_id': 900000001},
            },
        }) as request:
            result = client.delete_item('900000001')

        request.assert_called_once_with(
            client.DELETE_ITEM_PATH,
            method='POST',
            body={
                'item_id': 900000001,
            },
            operation='delete_item',
            include_token=True,
        )
        self.assertEqual(result['item_id'], 900000001)

    def test_transient_error_retries_then_succeeds(self):
        account = FakeAccount()
        client = RetryTestClient(account, [
            ShopeeClientTransientError('temporary outage'),
            {'error': '', 'response': {'ok': True}},
        ])

        result = client.request('/api/v2/shop/get_shop_info', operation='retry_success')

        self.assertEqual(client.call_count, 2)
        self.assertEqual(result['response']['response']['ok'], True)
        self.assertEqual(account.logs[-1]['status'], 'success')
        self.assertEqual(account.logs[-1]['request_payload']['attempt'], 2)

    def test_transient_error_fails_after_retry_limit(self):
        account = FakeAccount()
        client = RetryTestClient(account, [
            ShopeeClientTransientError('temporary outage'),
            ShopeeClientTransientError('still down'),
        ])

        with self.assertRaises(ShopeeClientTransientError):
            client.request('/api/v2/shop/get_shop_info', operation='retry_failed', retry_count=1)

        self.assertEqual(client.call_count, 2)
        self.assertEqual(account.logs[-1]['status'], 'failed')
        self.assertIn('still down', account.logs[-1]['error_message'])

    def test_non_transient_error_does_not_retry(self):
        account = FakeAccount()
        client = RetryTestClient(account, [
            ShopeeClientError('invalid token'),
            {'error': '', 'response': {'ok': True}},
        ])

        with self.assertRaises(ShopeeClientError):
            client.request('/api/v2/shop/get_shop_info', operation='non_retryable')

        self.assertEqual(client.call_count, 1)
        self.assertEqual(account.logs[-1]['status'], 'failed')

    def test_request_log_masks_binary_payloads(self):
        account = FakeAccount()
        client = RetryTestClient(account, [
            {'error': '', 'response': {'ok': True}},
        ])

        client.request(
            '/api/v2/media_space/upload_image',
            method='POST',
            body={
                'image_data': 'A' * 5000,
                'nested': [{'image_data': 'B' * 20}],
            },
            operation='mask_binary',
        )

        body = account.logs[-1]['request_payload']['body']
        self.assertEqual(body['image_data'], '*** binary omitted, length=5000 ***')
        self.assertEqual(body['nested'][0]['image_data'], '*** binary omitted, length=20 ***')

    def test_request_log_keeps_image_id_payloads_readable(self):
        account = FakeAccount()
        client = RetryTestClient(account, [
            {'error': '', 'response': {'ok': True}},
        ])

        client.request(
            '/api/v2/product/add_item',
            method='POST',
            body={
                'image': {
                    'image_id_list': ['sample_image_id'],
                },
            },
            operation='add_item',
        )

        body = account.logs[-1]['request_payload']['body']
        self.assertEqual(body['image']['image_id_list'], ['sample_image_id'])

    def test_real_client_http_429_is_transient(self):
        account = FakeAccount()
        client = ShopeeRealClient(account)

        with patch('odoo.addons.fsd_shopee_connector.services.shopee_real_client.requests.request') as request:
            request.return_value = FakeResponse(
                429,
                {'error': 'too_many_requests', 'message': 'rate limit'},
                text='rate limit',
            )
            with self.assertRaises(ShopeeClientTransientError):
                client._send_request('GET', '/api/v2/shop/get_shop_info', 'https://example.test', {}, None, 30)
