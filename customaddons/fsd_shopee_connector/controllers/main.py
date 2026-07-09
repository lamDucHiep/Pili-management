# -*- coding: utf-8 -*-
from odoo import http
from odoo import fields
from odoo.http import request


class ShopeeController(http.Controller):

    @http.route('/shopee/callback', type='http', auth='public', csrf=False, methods=['GET'])
    def shopee_callback(self, **params):
        account = self._get_account(params)
        code = params.get('code')
        shop_id = params.get('shop_id')
        error = params.get('error') or params.get('message')

        if not account:
            return request.make_response('Shopee callback error: account not found.', status=400)

        if error:
            account._log_sync(
                operation='authorize_callback',
                endpoint='/shopee/callback',
                method='GET',
                request_payload=params,
                response_payload={},
                status='failed',
                error_message=error,
            )
            return request.make_response('Shopee authorization error: %s' % error, status=400)

        if not code:
            account._log_sync(
                operation='authorize_callback',
                endpoint='/shopee/callback',
                method='GET',
                request_payload=params,
                response_payload={},
                status='failed',
                error_message='Missing authorization code.',
            )
            return request.make_response('Shopee callback error: missing code.', status=400)

        try:
            account.exchange_code_for_token(code, shop_id=shop_id)
        except Exception as error:
            account.clear_authorization_state()
            return request.make_response('Shopee token exchange failed: %s' % error, status=400)

        account.clear_authorization_state()
        redirect_url = '/web#id=%s&model=shopee.account&view_type=form' % account.id
        return request.redirect(redirect_url)

    def _get_account(self, params, env=None):
        env = env or request.env
        Account = env['shopee.account'].sudo()
        state = params.get('state')
        if not state:
            return Account.browse()

        account = Account.search([('auth_state', '=', state)], limit=1)
        if not account:
            return Account.browse()
        if not account.auth_state_expire_at or account.auth_state_expire_at <= fields.Datetime.now():
            account._log_sync(
                operation='authorize_callback',
                endpoint='/shopee/callback',
                method='GET',
                request_payload={'state': '***'},
                response_payload={},
                status='failed',
                error_message='Expired authorization state.',
            )
            account.clear_authorization_state()
            return Account.browse()
        return account
