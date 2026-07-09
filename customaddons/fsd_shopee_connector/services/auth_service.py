# -*- coding: utf-8 -*-
from odoo import _

from .shopee_client_factory import ShopeeClientFactory


class ShopeeAuthService:
    def __init__(self, account):
        self.account = account
        self.client = self._get_client()

    def _get_client(self):
        return ShopeeClientFactory.get_client(self.account)

    def build_authorize_url(self):
        state = self.account.prepare_authorization_state()
        authorize_url = self.client.build_authorize_url(
            redirect_url=self.account.callback_url,
            state=state,
        )
        self.account._log_sync(
            operation='build_authorize_url',
            endpoint='/api/v2/shop/auth_partner',
            method='GET' if self.account.environment != 'mock' else 'MOCK',
            request_payload={
                'callback_url': self.account.callback_url,
                'state': '***',
                'state_expires_at': self.account.auth_state_expire_at,
            },
            response_payload={'authorize_url': authorize_url},
            status='success',
        )
        return authorize_url

    def authorize_mock(self):
        result = self.client.get_access_token(code='MOCK_CODE', shop_id=self.account.shop_id or '100000')
        self._apply_token_result(result)
        self.account._log_sync(
            operation='mock_authorize',
            endpoint='mock://auth',
            method='MOCK',
            request_payload={'shop_id': self.account.shop_id},
            response_payload=result.get('raw'),
            status='success',
        )
        return result

    def exchange_code_for_token(self, code, shop_id=None):
        result = self.client.get_access_token(code=code, shop_id=shop_id)
        self._apply_token_result(result)
        self.account._log_sync(
            operation='get_access_token',
            endpoint='/api/v2/auth/token/get',
            method='POST' if self.account.environment != 'mock' else 'MOCK',
            request_payload=result.get('request') or {'code': code, 'shop_id': shop_id},
            response_payload=self._mask_token_result(result),
            status='success',
        )
        return result

    def refresh_access_token(self):
        result = self.client.refresh_access_token()
        self._apply_token_result(result)
        self.account._log_sync(
            operation='refresh_access_token',
            endpoint='/api/v2/auth/access_token/get',
            method='POST' if self.account.environment != 'mock' else 'MOCK',
            request_payload=result.get('request') or {'shop_id': self.account.shop_id},
            response_payload=self._mask_token_result(result),
            status='success',
        )
        return result

    def test_connection(self):
        result = self.client.get_shop_info()
        self.account._log_sync(
            operation='test_connection',
            endpoint='/api/v2/shop/get_shop_info',
            method='GET' if self.account.environment != 'mock' else 'MOCK',
            request_payload={'account_id': self.account.id},
            response_payload=result,
            status='success',
        )
        return result

    def _apply_token_result(self, result):
        access_token = result.get('access_token')
        refresh_token = result.get('refresh_token')
        if not access_token or not refresh_token:
            raise ValueError(_('Shopee token response is missing access_token or refresh_token.'))
        self.account.write({
            'shop_id': str(result.get('shop_id') or self.account.shop_id or ''),
            'access_token': access_token,
            'refresh_token': refresh_token,
            'token_expire_at': result.get('expire_at'),
        })

    def _mask_token_result(self, result):
        masked = dict(result)
        masked['access_token'] = '***' if masked.get('access_token') else False
        masked['refresh_token'] = '***' if masked.get('refresh_token') else False
        return masked
