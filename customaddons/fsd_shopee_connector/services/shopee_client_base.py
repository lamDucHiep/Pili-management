# -*- coding: utf-8 -*-
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from odoo.exceptions import UserError


class ShopeeClientError(UserError):
    def __init__(self, message, request_payload=None, response_payload=None):
        super().__init__(message)
        self.request_payload = request_payload
        self.response_payload = response_payload


class ShopeeClientTransientError(ShopeeClientError):
    pass


class ShopeeClientBase:
    HOSTS = {}
    SENSITIVE_KEYS = {'access_token', 'refresh_token', 'partner_key', 'sign'}
    BINARY_KEYS = {'image_data', 'image', 'file', 'file_data', 'video_data'}

    def __init__(self, account):
        self.account = account

    def build_url(self, path, params=None):
        query = urlencode(params or {})
        url = '%s%s' % (self._host(), path)
        return '%s?%s' % (url, query) if query else url

    def build_signed_params(self, path, params=None, include_token=True):
        timestamp = self._timestamp()
        signed_params = {
            'partner_id': self._partner_id(),
            'timestamp': timestamp,
        }
        signed_params.update(params or {})
        if include_token and self.account.access_token:
            signed_params.setdefault('access_token', self.account.access_token)
        if include_token and self.account.shop_id:
            signed_params.setdefault('shop_id', int(self.account.shop_id))
        access_token = self.account.access_token if include_token else False
        shop_id = signed_params.get('shop_id') or self.account.shop_id
        signed_params['sign'] = self.sign_request(
            path,
            timestamp,
            access_token=access_token,
            shop_id=shop_id,
        )
        return signed_params

    def sign_request(self, path, timestamp, access_token=False, shop_id=False):
        base_string = '%s%s%s' % (self._partner_id(), path, timestamp)
        if access_token and shop_id:
            base_string += '%s%s' % (access_token, shop_id)
        return hmac.new(
            self.account.partner_key.encode('utf-8'),
            base_string.encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()

    def request(
        self,
        path,
        method='GET',
        params=None,
        body=None,
        operation=False,
        include_token=True,
        timeout=30,
        retry_count=None,
    ):
        request_payload = {
            'method': method,
            'path': path,
            'params': self._mask_payload(params),
            'body': self._mask_payload(body),
        }

        max_attempts = self._max_request_attempts(retry_count)
        response_payload = {}
        try:
            for attempt in range(1, max_attempts + 1):
                signed_params = self.build_signed_params(path, params=params, include_token=include_token)
                url = self.build_url(path, signed_params)
                request_payload = self._build_request_payload(
                    method=method,
                    path=path,
                    url=url,
                    params=signed_params,
                    body=body,
                    include_token=include_token,
                )
                request_payload['attempt'] = attempt
                request_payload['max_attempts'] = max_attempts
                try:
                    response_payload = self._send_request(method, path, url, signed_params, body, timeout)
                    self._handle_response_error(response_payload, request_payload)
                    break
                except ShopeeClientTransientError as error:
                    if attempt >= max_attempts:
                        raise
                    self._sleep_before_retry(attempt)
        except ShopeeClientError as error:
            self._log_request(
                operation=operation or path,
                path=path,
                method=method,
                request_payload=error.request_payload or request_payload,
                response_payload=error.response_payload or {},
                status='failed',
                error_message=str(error),
            )
            raise
        except Exception as error:
            self._log_request(
                operation=operation or path,
                path=path,
                method=method,
                request_payload=request_payload,
                response_payload={},
                status='failed',
                error_message=str(error),
            )
            raise ShopeeClientError(
                str(error),
                request_payload=request_payload,
                response_payload={},
            ) from error

        self._log_request(
            operation=operation or path,
            path=path,
            method=method,
            request_payload=request_payload,
            response_payload=self._mask_payload(response_payload),
            status='success',
        )
        return {
            'request': request_payload,
            'response': response_payload,
        }

    def _max_request_attempts(self, retry_count=None):
        if retry_count is None:
            retry_count = 0 if self.account.environment == 'mock' else 2
        return max(1, int(retry_count) + 1)

    def _sleep_before_retry(self, attempt):
        time.sleep(min(attempt, 2))

    def _send_request(self, method, path, url, params, body, timeout):
        raise NotImplementedError

    def _handle_response_error(self, response_payload, request_payload):
        if not isinstance(response_payload, dict):
            return
        if response_payload.get('error'):
            raise ShopeeClientError(
                '%s: %s' % (response_payload.get('error'), response_payload.get('message')),
                request_payload=request_payload,
                response_payload=response_payload,
            )

    def _host(self):
        try:
            return self.HOSTS[self.account.environment].rstrip('/')
        except KeyError as error:
            raise ShopeeClientError('Unsupported Shopee environment: %s' % self.account.environment) from error

    def _timestamp(self):
        return int(time.time())

    def _partner_id(self):
        try:
            return int(self.account.partner_id)
        except (TypeError, ValueError) as error:
            raise ShopeeClientError('Shopee Partner ID must be a number.') from error

    def _build_request_payload(self, method, url, params, body, include_token=True, path=False):
        headers = {
            'Content-Type': self._request_content_type(path=path, method=method),
        }
        if include_token and self.account.access_token:
            headers['Authorization'] = '***'
        return {
            'method': method,
            'url': self._mask_url(url),
            'params': self._mask_payload(params),
            'headers': headers,
            'body': self._mask_payload(body),
        }

    def _request_content_type(self, path=False, method='GET'):
        return 'application/json'

    def _mask_payload(self, payload):
        if isinstance(payload, dict):
            return {
                key: self._mask_payload_value(key, value)
                for key, value in payload.items()
            }
        if isinstance(payload, list):
            return [self._mask_payload(item) for item in payload]
        return payload

    def _mask_payload_value(self, key, value):
        if key in self.SENSITIVE_KEYS and value:
            return '***'
        if key in self.BINARY_KEYS and value:
            if isinstance(value, (dict, list)):
                return self._mask_payload(value)
            return self._binary_placeholder(value)
        return self._mask_payload(value)

    def _binary_placeholder(self, value):
        length = len(value) if hasattr(value, '__len__') else 0
        return '*** binary omitted, length=%s ***' % length

    def _mask_url(self, url):
        parsed = urlsplit(url)
        query_items = []
        for key, value in parse_qsl(parsed.query, keep_blank_values=True):
            if key in ('access_token', 'refresh_token', 'partner_key', 'sign'):
                value = '***'
            query_items.append((key, value))
        return urlunsplit((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            urlencode(query_items),
            parsed.fragment,
        ))

    def _log_request(
        self,
        operation,
        path,
        method,
        request_payload,
        response_payload,
        status='success',
        error_message=False,
    ):
        self.account._log_sync(
            operation=operation,
            endpoint=path,
            method=method,
            request_payload=request_payload,
            response_payload=response_payload,
            status=status,
            error_message=error_message,
        )

    def _json(self, payload):
        return json.dumps(payload or {}, ensure_ascii=False, default=str)
