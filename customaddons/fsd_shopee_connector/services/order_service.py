# -*- coding: utf-8 -*-
import json
import time

from datetime import UTC, datetime

from odoo import _, fields

from .logistics_service import ShopeeLogisticsService
from .product_service import ShopeeProductService
from .shopee_client_factory import ShopeeClientFactory


class ShopeeOrderService:
    SUPPORTED_ORDER_STATUSES = (
        'UNPAID',
        'READY_TO_SHIP',
        'PROCESSED',
        'SHIPPED',
        'TO_CONFIRM_RECEIVE',
        'TO_RETURN',
        'COMPLETED',
    )
    SALE_ORDER_CONFIRM_STATUSES = (
        'READY_TO_SHIP',
        'PROCESSED',
        'SHIPPED',
        'TO_CONFIRM_RECEIVE',
        'COMPLETED',
    )

    def __init__(self, account):
        self.account = account
        self.env = account.env
        self.client = ShopeeClientFactory.get_client(account)
        self.product_service = ShopeeProductService(account)

    def import_orders(self, statuses=None, days=7):
        statuses = statuses or self.SUPPORTED_ORDER_STATUSES
        time_to = int(time.time())
        time_from = int(time_to - days * 86400)
        summary = {
            'fetched': 0,
            'created': 0,
            'updated': 0,
            'skipped': 0,
        }

        for status in statuses:
            cursor = ''
            while True:
                order_list_response = self.client.get_order_list(
                    time_from=time_from,
                    time_to=time_to,
                    order_status=status,
                    page_size=50,
                    cursor=cursor,
                )
                orders = order_list_response.get('order_list', [])
                summary['fetched'] += len(orders)
                order_sn_list = [order.get('order_sn') for order in orders if order.get('order_sn')]
                for order_sn in order_sn_list:
                    result = self._import_order_by_sn(order_sn)
                    summary[result] += 1

                if not order_list_response.get('more'):
                    break
                cursor = order_list_response.get('next_cursor') or ''
                if not cursor:
                    break

        self.account._log_sync(
            operation='import_orders',
            endpoint='/api/v2/order/get_order_list',
            method='MOCK' if self.account.environment == 'mock' else 'GET',
            request_payload={'statuses': statuses, 'days': days},
            response_payload=summary,
            status='success',
        )
        return summary

    def _import_order_by_sn(self, order_sn):
        detail_response = self.client.get_order_detail([order_sn])
        detail_orders = detail_response.get('order_list', [])
        if not detail_orders:
            self._log_order_error(order_sn, {}, _('Shopee order detail response is empty.'))
            return 'skipped'

        order_data = detail_orders[0]
        if order_data.get('order_status') not in self.SUPPORTED_ORDER_STATUSES:
            self._log_order_error(
                order_sn,
                order_data,
                _('Unsupported Shopee order status: %s') % order_data.get('order_status'),
            )
            return 'skipped'

        existing = self.env['shopee.order'].sudo().search([
            ('account_id', '=', self.account.id),
            ('order_sn', '=', order_sn),
        ], limit=1)
        if existing and existing.sale_order_id:
            self._sync_sale_order_state(existing.sale_order_id, order_data)
            existing.write(self._prepare_shopee_order_vals(order_data, existing.sale_order_id))
            self._sync_delivery(existing, order_data)
            return 'updated'

        if order_data.get('order_status') == 'UNPAID':
            self._log_order_error(
                order_sn,
                order_data,
                _('Shopee order is unpaid. Sale order creation skipped until payment is confirmed.'),
            )
            return 'skipped'

        if order_data.get('order_status') == 'TO_RETURN':
            self._log_order_error(
                order_sn,
                order_data,
                _('Shopee order is in return flow. New sale order creation skipped.'),
            )
            return 'skipped'

        line_values = self._prepare_sale_order_lines(order_data)
        if not line_values:
            self._log_order_error(order_sn, order_data, _('No valid Shopee order lines were found.'))
            return 'skipped'

        partner = self._get_or_create_customer(order_data)
        sale_order = self.env['sale.order'].sudo().create({
            'partner_id': partner.id,
            'client_order_ref': order_sn,
            'origin': 'Shopee %s' % order_sn,
            'date_order': self._datetime_from_timestamp(order_data.get('create_time')) or fields.Datetime.now(),
            'order_line': line_values,
        })
        self._sync_sale_order_state(sale_order, order_data)

        vals = self._prepare_shopee_order_vals(order_data, sale_order)
        if existing:
            existing.write(vals)
            self._sync_delivery(existing, order_data)
            return 'updated'
        shopee_order = self.env['shopee.order'].sudo().create(vals)
        self._sync_delivery(shopee_order, order_data)
        return 'created'

    def _prepare_sale_order_lines(self, order_data):
        line_values = []
        for item in order_data.get('item_list', []):
            product = self.product_service.find_odoo_product_for_order_line({
                'seller_sku': item.get('model_sku') or item.get('item_sku'),
                'item_id': item.get('item_id'),
                'model_id': item.get('model_id'),
            })
            if not product:
                self._log_order_error(
                    order_data.get('order_sn'),
                    item,
                    _('Cannot create sale order because an order item has no matching Odoo product.'),
                )
                return []

            quantity = item.get('model_quantity_purchased') or item.get('item_quantity') or 1
            price_unit = item.get('model_discounted_price')
            if price_unit is None:
                price_unit = item.get('model_original_price') or item.get('item_price') or 0.0
            line_vals = {
                'product_id': product.id,
                'name': item.get('item_name') or product.display_name,
                'product_uom_qty': float(quantity),
                'price_unit': float(price_unit),
            }
            if 'product_uom_id' in self.env['sale.order.line']._fields:
                line_vals['product_uom_id'] = product.uom_id.id
            elif 'product_uom' in self.env['sale.order.line']._fields:
                line_vals['product_uom'] = product.uom_id.id
            line_values.append((0, 0, line_vals))
        return line_values

    def _prepare_shopee_order_vals(self, order_data, sale_order):
        package_data = self._get_first_package(order_data)
        return {
            'account_id': self.account.id,
            'order_sn': order_data.get('order_sn'),
            'order_status': order_data.get('order_status'),
            'sale_order_id': sale_order.id,
            'package_number': package_data.get('package_number') or order_data.get('package_number'),
            'tracking_number': package_data.get('tracking_number') or order_data.get('tracking_number'),
            'shipping_carrier': package_data.get('shipping_carrier') or order_data.get('shipping_carrier'),
            'raw_data': json.dumps(order_data, ensure_ascii=False, indent=2, default=str),
            'synced_at': fields.Datetime.now(),
        }

    def _sync_sale_order_state(self, sale_order, order_data):
        if order_data.get('order_status') not in self.SALE_ORDER_CONFIRM_STATUSES:
            return
        if sale_order.state in ('draft', 'sent'):
            sale_order.action_confirm()

    def _sync_delivery(self, shopee_order, order_data):
        try:
            ShopeeLogisticsService(shopee_order).sync_delivery_from_order_data(order_data)
        except Exception as error:
            self.account._log_sync(
                operation='sync_delivery',
                endpoint='odoo://stock_picking',
                method='ODOO',
                request_payload={
                    'order_sn': shopee_order.order_sn,
                    'order_status': order_data.get('order_status'),
                    'shopee_order_id': shopee_order.id,
                },
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )

    def _get_first_package(self, order_data):
        package_list = order_data.get('package_list') or []
        if not package_list:
            return {}
        return package_list[0] or {}

    def _get_or_create_customer(self, order_data):
        address = order_data.get('recipient_address') or {}
        phone = address.get('phone') or address.get('phone_number')
        name = address.get('name') or order_data.get('buyer_username') or _('Shopee Customer %s') % order_data.get('order_sn')

        Partner = self.env['res.partner'].sudo()
        partner = Partner.browse()
        if phone:
            phone_domain = [('phone', '=', phone)]
            if 'mobile' in Partner._fields:
                phone_domain = ['|', ('phone', '=', phone), ('mobile', '=', phone)]
            partner = Partner.search(phone_domain, limit=1)
        if not partner:
            partner = Partner.search([('name', '=', name)], limit=1)
        if partner:
            return partner

        vals = {
            'name': name,
            'phone': phone,
            'street': address.get('full_address') or address.get('address_detail'),
            'city': address.get('city'),
            'zip': address.get('zipcode'),
        }
        if 'mobile' in Partner._fields:
            vals['mobile'] = phone
        country = self._find_country(address.get('region') or address.get('region_code'))
        if country:
            vals['country_id'] = country.id
        return Partner.create(vals)

    def _find_country(self, country_code):
        if not country_code:
            return self.env['res.country']
        return self.env['res.country'].sudo().search([('code', '=', country_code.upper())], limit=1)

    def _datetime_from_timestamp(self, value):
        if not value:
            return False
        return datetime.fromtimestamp(int(value), UTC).replace(tzinfo=None)

    def _log_order_error(self, order_sn, payload, message):
        self.account._log_sync(
            operation='import_order_detail',
            endpoint='/api/v2/order/get_order_detail',
            method='MOCK' if self.account.environment == 'mock' else 'GET',
            request_payload={'order_sn': order_sn, 'payload': payload},
            response_payload={},
            status='failed',
            error_message=message,
        )
