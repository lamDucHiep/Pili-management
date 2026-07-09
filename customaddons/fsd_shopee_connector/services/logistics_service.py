# -*- coding: utf-8 -*-
import json

from odoo import _

from .shopee_client_factory import ShopeeClientFactory


class ShopeeLogisticsService:
    SHIP_ORDER_ALLOWED_STATUSES = (
        'READY_TO_SHIP',
    )
    DELIVERY_VALIDATE_STATUSES = (
        'SHIPPED',
        'TO_CONFIRM_RECEIVE',
        'COMPLETED',
    )

    def __init__(self, shopee_order):
        self.shopee_order = shopee_order
        self.account = shopee_order.account_id
        self.env = shopee_order.env
        self.client = ShopeeClientFactory.get_client(self.account)

    def update_logistics(self):
        order_data = self._get_order_logistics_detail()
        package_data = self._get_first_package(order_data)
        package_number = package_data.get('package_number') or order_data.get('package_number')

        tracking_response = self.client.get_tracking_number(
            self.shopee_order.order_sn,
            package_number=package_number,
        )
        normalized = self._normalize_logistics(order_data, package_data, tracking_response)
        self.shopee_order.sudo().write(normalized['order_vals'])

        picking_result = self._map_to_pickings(normalized)
        response_payload = dict(normalized['response_payload'], picking_result=picking_result)
        self.account._log_sync(
            operation='update_logistics',
            endpoint='/api/v2/logistics/get_tracking_number',
            method='MOCK' if self.account.environment == 'mock' else 'GET',
            request_payload={
                'order_sn': self.shopee_order.order_sn,
                'package_number': normalized['package_number'],
            },
            response_payload=response_payload,
            status='success',
        )
        return {
            'package_number': normalized['package_number'] or '',
            'tracking_number': normalized['tracking_number'] or '',
            'shipping_carrier': normalized['shipping_carrier'] or '',
            'picking_result': picking_result,
        }

    def get_shipping_parameters(self, package_number=None):
        package_number = package_number or self.shopee_order.package_number
        if not package_number:
            package_number = self._refresh_package_from_order_detail()
        return self.client.get_shipping_parameter(
            self.shopee_order.order_sn,
            package_number=package_number,
        )

    def ship_order(self, package_number=None, pickup=None, dropoff=None, non_integrated=None):
        self._validate_ship_order_allowed()
        package_number = package_number or self.shopee_order.package_number
        if not package_number:
            package_number = self._refresh_package_from_order_detail()
        if package_number and package_number != self.shopee_order.package_number:
            self.shopee_order.sudo().write({'package_number': package_number})

        result = self.client.ship_order(
            self.shopee_order.order_sn,
            package_number=package_number,
            pickup=pickup,
            dropoff=dropoff,
            non_integrated=non_integrated,
        )
        refresh_result = self._refresh_logistics_after_ship()
        self.account._log_sync(
            operation='ship_order',
            endpoint='/api/v2/logistics/ship_order',
            method='MOCK' if self.account.environment == 'mock' else 'POST',
            request_payload={
                'order_sn': self.shopee_order.order_sn,
                'package_number': package_number,
                'pickup': pickup or {},
                'dropoff': dropoff or {},
                'non_integrated': non_integrated or {},
            },
            response_payload={
                'ship_order': result,
                'refresh_logistics': refresh_result,
            },
            status='success',
        )
        status = result.get('status') or 'submitted'
        return {
            'status': status,
            'message': result.get('message') or _('Ship Order submitted successfully.'),
            'refresh_logistics': refresh_result,
        }

    def _validate_ship_order_allowed(self):
        if not self.shopee_order.order_sn:
            raise ValueError(_('Shopee order SN is required before shipping.'))
        if self.shopee_order.order_status not in self.SHIP_ORDER_ALLOWED_STATUSES:
            raise ValueError(
                _('Shopee order cannot be shipped from status %s.') % self.shopee_order.order_status
            )

    def _refresh_package_from_order_detail(self):
        order_data = self._get_order_logistics_detail()
        package_data = self._get_first_package(order_data)
        package_number = package_data.get('package_number') or order_data.get('package_number')
        if package_number:
            self.shopee_order.sudo().write({
                'package_number': package_number,
                'raw_data': json.dumps(order_data, ensure_ascii=False, indent=2, default=str),
            })
        return package_number

    def _refresh_logistics_after_ship(self):
        try:
            return self.update_logistics()
        except Exception as error:
            return {
                'status': 'failed',
                'error_message': str(error),
                'response_payload': getattr(error, 'response_payload', {}),
            }

    def sync_delivery_from_order_data(self, order_data):
        policy = self.account.delivery_sync_policy or 'update_tracking_only'
        package_data = self._get_first_package(order_data)
        normalized = self._normalize_logistics(order_data, package_data, {})
        self.shopee_order.sudo().write(normalized['order_vals'])

        if policy == 'manual':
            result = {
                'tracking': {'status': 'skipped', 'reason': 'Delivery sync policy is manual.'},
                'validation': {'status': 'skipped', 'reason': 'Delivery sync policy is manual.'},
            }
            self._log_delivery_sync(order_data, normalized, result, status='success')
            return result

        picking_result = self._map_to_pickings(normalized)
        validation_result = {'status': 'skipped', 'reason': 'Delivery validation policy is disabled.'}
        if (
            policy == 'auto_validate_on_shipped'
            and order_data.get('order_status') in self.DELIVERY_VALIDATE_STATUSES
        ):
            validation_result = self._validate_delivery_pickings(order_data)

        result = {
            'tracking': picking_result,
            'validation': validation_result,
        }
        self._log_delivery_sync(
            order_data,
            normalized,
            result,
            status='failed' if validation_result.get('status') == 'failed' else 'success',
            error_message=validation_result.get('error_message'),
        )
        return result

    def _get_order_logistics_detail(self):
        response = self.client.get_order_detail(
            [self.shopee_order.order_sn],
            response_optional_fields=(
                'buyer_user_id,buyer_username,recipient_address,item_list,total_amount,'
                'payment_method,package_list,shipping_carrier,logistics_status'
            ),
        )
        orders = response.get('order_list') or []
        if not orders:
            raise ValueError(_('Shopee order detail response is empty for logistics update.'))
        return orders[0]

    def _get_first_package(self, order_data):
        package_list = order_data.get('package_list') or []
        if not package_list:
            return {}
        return package_list[0] or {}

    def _normalize_logistics(self, order_data, package_data, tracking_response):
        tracking_data = tracking_response.get('response') or tracking_response
        package_number = (
            package_data.get('package_number')
            or tracking_data.get('package_number')
            or self.shopee_order.package_number
        )
        tracking_number = (
            tracking_data.get('tracking_number')
            or package_data.get('tracking_number')
            or self.shopee_order.tracking_number
        )
        shipping_carrier = (
            tracking_data.get('shipping_carrier')
            or package_data.get('shipping_carrier')
            or order_data.get('shipping_carrier')
            or self.shopee_order.shipping_carrier
        )
        return {
            'package_number': package_number,
            'tracking_number': tracking_number,
            'shipping_carrier': shipping_carrier,
            'order_vals': {
                'package_number': package_number,
                'tracking_number': tracking_number,
                'shipping_carrier': shipping_carrier,
                'raw_data': json.dumps(order_data, ensure_ascii=False, indent=2, default=str),
            },
            'response_payload': {
                'order_detail': order_data,
                'tracking': tracking_response,
            },
        }

    def _map_to_pickings(self, normalized):
        sale_order = self.shopee_order.sale_order_id
        if not sale_order:
            return {'status': 'skipped', 'reason': 'Shopee order has no linked sale order.'}
        if 'picking_ids' not in sale_order._fields:
            return {'status': 'skipped', 'reason': 'Stock picking is not available on sale.order.'}

        pickings = sale_order.picking_ids
        if not pickings:
            return {'status': 'skipped', 'reason': 'Linked sale order has no pickings.'}

        values = {}
        if normalized['tracking_number'] and 'carrier_tracking_ref' in pickings._fields:
            values['carrier_tracking_ref'] = normalized['tracking_number']
        carrier = self._find_delivery_carrier(normalized['shipping_carrier'])
        if carrier and 'carrier_id' in pickings._fields:
            values['carrier_id'] = carrier.id

        if not values:
            self.account._log_sync(
                operation='map_logistics_to_picking',
                endpoint=False,
                method='ODOO',
                request_payload={
                    'order_sn': self.shopee_order.order_sn,
                    'tracking_number': normalized['tracking_number'],
                    'shipping_carrier': normalized['shipping_carrier'],
                },
                response_payload={},
                status='failed',
                error_message=_('No compatible picking fields were found for logistics mapping.'),
            )
            return {'status': 'skipped', 'reason': 'No compatible picking fields were found.'}

        pickings.sudo().write(values)
        return {'status': 'updated', 'picking_ids': pickings.ids, 'values': values}

    def _validate_delivery_pickings(self, order_data):
        sale_order = self.shopee_order.sale_order_id
        if not sale_order:
            return {'status': 'skipped', 'reason': 'Shopee order has no linked sale order.'}
        if 'picking_ids' not in sale_order._fields:
            return {'status': 'skipped', 'reason': 'Stock picking is not available on sale.order.'}

        pickings = sale_order.picking_ids.filtered(lambda picking: picking.state not in ('done', 'cancel'))
        if not pickings:
            return {'status': 'skipped', 'reason': 'No open delivery picking was found.'}

        validated_ids = []
        failed = []
        for picking in pickings:
            try:
                self._prepare_picking_done_quantities(picking)
                result = picking.sudo().button_validate()
                if isinstance(result, dict):
                    failed.append({
                        'picking_id': picking.id,
                        'reason': 'Odoo returned a validation wizard instead of validating automatically.',
                        'action': result.get('res_model') or result.get('name') or result.get('type'),
                    })
                else:
                    validated_ids.append(picking.id)
            except Exception as error:
                failed.append({'picking_id': picking.id, 'reason': str(error)})

        if failed:
            return {
                'status': 'failed',
                'validated_picking_ids': validated_ids,
                'failed': failed,
                'error_message': _('One or more delivery pickings could not be validated.'),
            }
        return {
            'status': 'validated',
            'validated_picking_ids': validated_ids,
            'order_status': order_data.get('order_status'),
        }

    def _prepare_picking_done_quantities(self, picking):
        moves = picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
        values = {}
        if 'picked' in moves._fields:
            values['picked'] = True
        if 'quantity' in moves._fields:
            for move in moves:
                move.sudo().write(dict(values, quantity=move.product_uom_qty))
            return
        if values:
            moves.sudo().write(values)

        move_lines = picking.move_line_ids.filtered(lambda line: line.state not in ('done', 'cancel'))
        if 'quantity' in move_lines._fields:
            for line in move_lines:
                line.sudo().quantity = line.quantity or self._move_line_requested_quantity(line)
        elif 'qty_done' in move_lines._fields:
            for line in move_lines:
                line.sudo().qty_done = line.qty_done or self._move_line_requested_quantity(line)

    def _move_line_requested_quantity(self, line):
        for field_name in ('quantity_product_uom', 'reserved_uom_qty', 'product_uom_qty'):
            if field_name in line._fields:
                return line[field_name] or 0.0
        return 0.0

    def _log_delivery_sync(self, order_data, normalized, result, status='success', error_message=False):
        self.account._log_sync(
            operation='sync_delivery',
            endpoint='odoo://stock_picking',
            method='ODOO',
            request_payload={
                'order_sn': self.shopee_order.order_sn,
                'order_status': order_data.get('order_status'),
                'policy': self.account.delivery_sync_policy,
                'package_number': normalized['package_number'],
                'tracking_number': normalized['tracking_number'],
                'shipping_carrier': normalized['shipping_carrier'],
            },
            response_payload=result,
            status=status,
            error_message=error_message,
        )

    def _find_delivery_carrier(self, carrier_name):
        if not carrier_name:
            return False
        if not self.env['ir.model'].sudo().search([('model', '=', 'delivery.carrier')], limit=1):
            return False
        return self.env['delivery.carrier'].sudo().search([('name', 'ilike', carrier_name)], limit=1)
