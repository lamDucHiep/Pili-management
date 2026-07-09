# -*- coding: utf-8 -*-
import json
import secrets

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services import ShopeeAuthService, ShopeeOrderService, ShopeeProductService, ShopeeStockService


class ShopeeAccount(models.Model):
    _name = 'shopee.account'
    _description = 'Shopee Account'
    _order = 'name'

    name = fields.Char(string='Name', required=True)
    active = fields.Boolean(default=True)
    partner_id = fields.Char(string='Partner ID')
    partner_key = fields.Char(string='Partner Key')
    shop_id = fields.Char(string='Shop ID')
    access_token = fields.Char(string='Access Token', copy=False)
    refresh_token = fields.Char(string='Refresh Token', copy=False)
    token_expire_at = fields.Datetime(string='Access Token Expires At', copy=False)
    auth_state = fields.Char(string='Authorization State', copy=False, readonly=True)
    auth_state_expire_at = fields.Datetime(string='Authorization State Expires At', copy=False, readonly=True)
    connection_status = fields.Selection(
        [
            ('not_connected', 'Not Connected'),
            ('connected', 'Connected'),
            ('token_expired', 'Token Expired'),
            ('error', 'Error'),
        ],
        string='Connection Status',
        compute='_compute_connection_status',
        search='_search_connection_status',
    )
    token_status = fields.Selection(
        [
            ('missing', 'No Token'),
            ('valid', 'Token Valid'),
            ('expired', 'Token Expired'),
        ],
        string='Access Token Status',
        compute='_compute_token_status',
    )
    environment = fields.Selection(
        [
            ('mock', 'Mock'),
            ('sandbox', 'Sandbox'),
            ('production', 'Production'),
        ],
        string='Environment',
        required=True,
        default='mock',
    )
    delivery_sync_policy = fields.Selection(
        [
            ('manual', 'Manual'),
            ('update_tracking_only', 'Update Tracking Only'),
            ('auto_validate_on_shipped', 'Auto Validate On Shipped'),
        ],
        string='Delivery Sync Policy',
        required=True,
        default='update_tracking_only',
        help='Controls how Shopee logistics status updates Odoo delivery orders.',
    )
    callback_url = fields.Char(
        string='Callback URL',
        compute='_compute_callback_url',
        readonly=True,
    )
    callback_url_override = fields.Char(
        string='Callback URL Override',
        help='Optional full callback URL. Leave empty to build it from Callback Base URL and Callback Path.',
    )
    callback_base_url = fields.Char(
        string='Callback Base URL',
        default=lambda self: self.env['ir.config_parameter'].sudo().get_param('web.base.url', ''),
        help='Public Odoo base URL used for Shopee authorization callback.',
    )
    callback_path = fields.Char(
        string='Callback Path',
        default='/shopee/callback',
        help='HTTP route path handled by this module. Keep the default unless a reverse proxy maps another public path to it.',
    )
    is_token_expired = fields.Boolean(
        string='Token Expired',
        compute='_compute_is_token_expired',
    )
    sync_log_ids = fields.One2many(
        'shopee.sync.log',
        'account_id',
        string='Logs',
        readonly=True,
    )
    sync_log_count = fields.Integer(
        string='Log Count',
        compute='_compute_related_counts',
    )
    product_mapping_ids = fields.One2many(
        'shopee.product.mapping',
        'account_id',
        string='Product Mappings',
        readonly=True,
    )
    product_mapping_count = fields.Integer(
        string='Mapping Count',
        compute='_compute_related_counts',
    )
    category_ids = fields.One2many(
        'shopee.category',
        'account_id',
        string='Shopee Categories',
        readonly=True,
    )
    category_count = fields.Integer(
        string='Category Count',
        compute='_compute_related_counts',
    )
    logistics_channel_ids = fields.One2many(
        'shopee.logistics.channel',
        'account_id',
        string='Logistics Channels',
        readonly=True,
    )
    order_ids = fields.One2many(
        'shopee.order',
        'account_id',
        string='Shopee Orders',
        readonly=True,
    )
    order_count = fields.Integer(
        string='Order Count',
        compute='_compute_related_counts',
    )

    def _get_auth_service(self):
        self.ensure_one()
        return ShopeeAuthService(self)

    def _get_product_service(self):
        self.ensure_one()
        return ShopeeProductService(self)

    def _get_order_service(self):
        self.ensure_one()
        return ShopeeOrderService(self)

    def _get_stock_service(self):
        self.ensure_one()
        return ShopeeStockService(self)

    def prepare_authorization_state(self):
        self.ensure_one()
        state = secrets.token_urlsafe(32)
        self.write({
            'auth_state': state,
            'auth_state_expire_at': fields.Datetime.now() + timedelta(minutes=15),
        })
        return state

    def clear_authorization_state(self):
        self.ensure_one()
        self.write({
            'auth_state': False,
            'auth_state_expire_at': False,
        })

    @api.depends('callback_url_override', 'callback_base_url', 'callback_path')
    @api.depends_context('base_url')
    def _compute_callback_url(self):
        for account in self:
            if account.callback_url_override:
                account.callback_url = account.callback_url_override
                continue
            base_url = account.callback_base_url or self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
            path = account.callback_path or '/shopee/callback'
            account.callback_url = '%s/%s' % (base_url.rstrip('/'), path.lstrip('/'))

    @api.depends('token_expire_at')
    def _compute_is_token_expired(self):
        now = fields.Datetime.now()
        for account in self:
            account.is_token_expired = bool(account.token_expire_at and account.token_expire_at <= now)

    @api.depends('access_token', 'token_expire_at')
    def _compute_token_status(self):
        now = fields.Datetime.now()
        for account in self:
            if not account.access_token:
                account.token_status = 'missing'
            elif account.token_expire_at and account.token_expire_at <= now:
                account.token_status = 'expired'
            else:
                account.token_status = 'valid'

    @api.depends('access_token', 'token_expire_at', 'sync_log_ids.status')
    def _compute_connection_status(self):
        now = fields.Datetime.now()
        SyncLog = self.env['shopee.sync.log']
        for account in self:
            latest_log = SyncLog.search(
                [('account_id', '=', account.id)],
                order='create_date desc, id desc',
                limit=1,
            )
            if latest_log.status == 'failed':
                account.connection_status = 'error'
            elif account.access_token and account.token_expire_at and account.token_expire_at <= now:
                account.connection_status = 'token_expired'
            elif account.access_token:
                account.connection_status = 'connected'
            else:
                account.connection_status = 'not_connected'

    def _search_connection_status(self, operator, value):
        allowed_statuses = set(dict(self._fields['connection_status'].selection))
        if operator in ('=', '!='):
            statuses = {value}
        elif operator in ('in', 'not in'):
            statuses = set(value or [])
        else:
            return [('id', '=', 0)]

        if not statuses <= allowed_statuses:
            return [('id', '=', 0)]

        matching_accounts = self.search([]).filtered(lambda account: account.connection_status in statuses)
        domain = [('id', 'in', matching_accounts.ids)]
        if operator in ('!=', 'not in'):
            domain = [('id', 'not in', matching_accounts.ids)]
        return domain

    def _compute_related_counts(self):
        counts_by_field = {
            'order_count': self.env['shopee.order'],
            'product_mapping_count': self.env['shopee.product.mapping'],
            'category_count': self.env['shopee.category'],
            'sync_log_count': self.env['shopee.sync.log'],
        }
        for count_field, model in counts_by_field.items():
            grouped_data = model._read_group(
                [('account_id', 'in', self.ids)],
                groupby=['account_id'],
                aggregates=['__count'],
            )
            counts = {
                account.id: count
                for account, count in grouped_data
                if account
            }
            for account in self:
                account[count_field] = counts.get(account.id, 0)

    @api.constrains('environment', 'partner_id', 'partner_key')
    def _check_real_credentials(self):
        for account in self:
            if account.environment != 'mock' and (not account.partner_id or not account.partner_key):
                raise ValidationError(_('Partner ID and Partner Key are required outside mock mode.'))

    def action_authorize(self):
        self.ensure_one()
        try:
            if self.environment == 'mock':
                self._get_auth_service().authorize_mock()
                return self._notification(_('Mock token generated successfully.'), 'success')

            authorize_url = self._get_auth_service().build_authorize_url()
            return {
                'type': 'ir.actions.act_url',
                'url': authorize_url,
                'target': 'self',
            }
        except Exception as error:
            self._log_sync(
                operation='authorize',
                endpoint='/api/v2/shop/auth_partner',
                method='GET' if self.environment != 'mock' else 'MOCK',
                request_payload=getattr(error, 'request_payload', {'account_id': self.id}),
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise UserError(_('Shopee authorization failed: %s') % error) from error

    def build_authorize_url(self):
        self.ensure_one()
        return self._get_auth_service().build_authorize_url()

    def exchange_code_for_token(self, code, shop_id=None):
        self.ensure_one()
        try:
            return self._get_auth_service().exchange_code_for_token(code, shop_id=shop_id)
        except Exception as error:
            self._log_sync(
                operation='get_access_token',
                endpoint='/api/v2/auth/token/get',
                method='POST' if self.environment != 'mock' else 'MOCK',
                request_payload=getattr(error, 'request_payload', {'code': code, 'shop_id': shop_id}),
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise

    def refresh_access_token(self):
        for account in self:
            try:
                account._get_auth_service().refresh_access_token()
            except Exception as error:
                account._log_sync(
                    operation='refresh_access_token',
                    endpoint='/api/v2/auth/access_token/get',
                    method='POST' if account.environment != 'mock' else 'MOCK',
                    request_payload=getattr(error, 'request_payload', {'shop_id': account.shop_id}),
                    response_payload=getattr(error, 'response_payload', {}),
                    status='failed',
                    error_message=str(error),
                )
        return True

    def action_import_mock_products(self):
        self.ensure_one()
        try:
            result = self._get_product_service().import_mock_products()
        except Exception as error:
            self._log_sync(
                operation='import_product_mock',
                endpoint='mock://product/list',
                method='MOCK',
                request_payload={'account_id': self.id},
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise UserError(_('Mock product import failed: %s') % error) from error

        return self._notification(
            _('Mock products imported. Created: %(created)s, Updated: %(updated)s, Skipped: %(skipped)s') % result,
            'success',
        )

    def action_import_products(self):
        self.ensure_one()
        try:
            result = self._get_product_service().import_products()
        except Exception as error:
            self._log_sync(
                operation='import_product',
                endpoint='/api/v2/product/get_item_list',
                method='MOCK' if self.environment == 'mock' else 'GET',
                request_payload={'account_id': self.id},
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise UserError(_('Shopee product import failed: %s') % error) from error

        notification_type = 'warning' if result.get('skipped') else 'success'
        return self._notification(
            _('Shopee products imported. Created: %(created)s, Updated: %(updated)s, Skipped: %(skipped)s') % result,
            notification_type,
            next_action={'type': 'ir.actions.client', 'tag': 'reload'},
        )

    def action_sync_categories(self):
        self.ensure_one()
        try:
            result = self._get_product_service().sync_categories()
        except Exception as error:
            self._log_sync(
                operation='sync_categories',
                endpoint='/api/v2/product/get_category',
                method='MOCK' if self.environment == 'mock' else 'GET',
                request_payload={'account_id': self.id},
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise UserError(_('Shopee category sync failed: %s') % error) from error

        return self._notification(
            _('Shopee categories synced. Created: %(created)s, Updated: %(updated)s, Deactivated: %(deactivated)s') % result,
            'success',
            next_action={'type': 'ir.actions.client', 'tag': 'reload'},
        )

    def action_import_orders(self):
        self.ensure_one()
        try:
            result = self._get_order_service().import_orders()
        except Exception as error:
            self._log_sync(
                operation='import_orders',
                endpoint='/api/v2/order/get_order_list',
                method='MOCK' if self.environment == 'mock' else 'GET',
                request_payload={'account_id': self.id},
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise UserError(_('Shopee order import failed: %s') % error) from error

        return self._notification(
            _('Shopee orders imported. Created: %(created)s, Updated: %(updated)s, Skipped: %(skipped)s') % result,
            'success',
            next_action={'type': 'ir.actions.client', 'tag': 'reload'},
        )

    def action_sync_stock(self):
        self.ensure_one()
        try:
            result = self._get_stock_service().sync_stock()
        except Exception as error:
            self._log_sync(
                operation='sync_stock',
                endpoint='/api/v2/product/update_stock',
                method='MOCK' if self.environment == 'mock' else 'POST',
                request_payload={'account_id': self.id},
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise UserError(_('Shopee stock sync failed: %s') % error) from error

        notification_type = 'warning' if result.get('failed') else 'success'
        return self._notification(
            _('Shopee stock sync done. Synced: %(synced)s, Failed: %(failed)s, Skipped: %(skipped)s') % result,
            notification_type,
        )

    def action_test_connection(self):
        self.ensure_one()
        try:
            result = self._get_auth_service().test_connection()
        except Exception as error:
            self._log_sync(
                operation='test_connection',
                endpoint='/api/v2/shop/get_shop_info',
                method='GET' if self.environment != 'mock' else 'MOCK',
                request_payload={'account_id': self.id},
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise UserError(_('Shopee connection test failed: %s') % error) from error

        shop_name = result.get('shop_name') or result.get('shop_id') or self.name
        return self._notification(
            _('Shopee connection test successful: %s') % shop_name,
            'success',
        )

    def action_view_orders(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('fsd_shopee_connector.action_shopee_order')
        action['domain'] = [('account_id', '=', self.id)]
        action['context'] = {'default_account_id': self.id}
        return action

    def action_view_product_mappings(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('fsd_shopee_connector.action_shopee_product_mapping')
        action['domain'] = [('account_id', '=', self.id)]
        action['context'] = {'default_account_id': self.id}
        return action

    def action_view_categories(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('fsd_shopee_connector.action_shopee_category')
        action['domain'] = [('account_id', '=', self.id)]
        action['context'] = {'default_account_id': self.id}
        return action

    def action_view_sync_logs(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('fsd_shopee_connector.action_shopee_sync_log')
        action['domain'] = [('account_id', '=', self.id)]
        action['context'] = {'default_account_id': self.id}
        return action

    @api.model
    def _cron_refresh_shopee_tokens(self):
        refresh_before = fields.Datetime.now() + timedelta(minutes=30)
        accounts = self.search([
            ('active', '=', True),
            ('refresh_token', '!=', False),
            '|',
            ('token_expire_at', '=', False),
            ('token_expire_at', '<=', refresh_before),
        ])
        accounts.refresh_access_token()

    @api.model
    def _cron_sync_shopee_stock(self):
        accounts = self.search([('active', '=', True)])
        for account in accounts:
            try:
                account._get_stock_service().sync_stock()
            except Exception as error:
                account._log_sync(
                    operation='sync_stock',
                    endpoint='/api/v2/product/update_stock',
                    method='MOCK' if account.environment == 'mock' else 'POST',
                    request_payload={'account_id': account.id},
                    response_payload=getattr(error, 'response_payload', {}),
                    status='failed',
                    error_message=str(error),
                )
        return True

    def _log_sync(
        self,
        operation,
        endpoint=False,
        method=False,
        request_payload=None,
        response_payload=None,
        status='success',
        error_message=False,
    ):
        self.ensure_one()
        return self.env['shopee.sync.log'].sudo().create({
            'name': operation,
            'account_id': self.id,
            'operation': operation,
            'endpoint': endpoint,
            'method': method,
            'request_payload': self._serialize_log_payload(request_payload),
            'response_payload': self._serialize_log_payload(response_payload),
            'status': status,
            'error_message': error_message,
            'environment': self.environment,
        })

    def _serialize_log_payload(self, payload):
        if payload in (None, False):
            return False
        if isinstance(payload, str):
            return payload
        return json.dumps(payload, ensure_ascii=False, indent=2, default=str)

    def _notification(self, message, notification_type='info', next_action=None):
        action = {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Shopee'),
                'message': message,
                'type': notification_type,
                'sticky': False,
            },
        }
        if next_action:
            action['params']['next'] = next_action
        return action
