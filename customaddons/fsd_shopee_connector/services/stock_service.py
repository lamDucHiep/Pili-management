# -*- coding: utf-8 -*-
from odoo import _

from .shopee_client_factory import ShopeeClientFactory


class ShopeeStockService:
    def __init__(self, account):
        self.account = account
        self.env = account.env
        self.client = ShopeeClientFactory.get_client(account)

    def sync_stock(self):
        summary = {
            'synced': 0,
            'failed': 0,
            'skipped': 0,
        }
        mappings = self.env['shopee.product.mapping'].sudo().search([
            ('account_id', '=', self.account.id),
            ('active', '=', True),
            ('item_id', '!=', False),
        ])
        if not mappings:
            summary['skipped'] += 1
            self.account._log_sync(
                operation='sync_stock',
                endpoint='/api/v2/product/update_stock',
                method='MOCK' if self.account.environment == 'mock' else 'POST',
                request_payload={'account_id': self.account.id},
                response_payload=summary,
                status='failed',
                error_message=_('No active Shopee product mappings were found. Stock sync skipped.'),
            )
            return summary

        for mapping in mappings:
            result = self._sync_mapping_stock(mapping)
            summary[result] += 1

        self.account._log_sync(
            operation='sync_stock',
            endpoint='/api/v2/product/update_stock',
            method='MOCK' if self.account.environment == 'mock' else 'POST',
            request_payload={'account_id': self.account.id, 'mapping_count': len(mappings)},
            response_payload=summary,
            status='success' if not summary['failed'] else 'failed',
            error_message=False if not summary['failed'] else _('One or more product stock updates failed.'),
        )
        return summary

    def _sync_mapping_stock(self, mapping):
        if not mapping.product_id:
            self._log_mapping_failed(
                mapping,
                _('Shopee product mapping has no Odoo product.'),
                response_payload={},
            )
            return 'failed'
        if 'qty_available' not in mapping.product_id._fields:
            self._log_mapping_failed(
                mapping,
                _('Odoo stock quantity field qty_available is not available. Install stock/inventory support before syncing stock.'),
                response_payload={},
            )
            return 'failed'

        stock = max(0, int(mapping.product_id.qty_available or 0))
        request_payload = self._prepare_stock_payload(mapping, stock)
        try:
            response = self.client.update_stock(
                item_id=mapping.item_id,
                model_id=mapping.model_id,
                stock=stock,
            )
        except Exception as error:
            self._log_mapping_failed(
                mapping,
                str(error),
                request_payload=request_payload,
                response_payload=getattr(error, 'response_payload', {}),
            )
            return 'failed'

        parsed_result = self._parse_update_stock_result(response, mapping)
        response_payload = dict(response or {})
        response_payload['stock_sync_result'] = parsed_result
        if parsed_result['status'] == 'failed':
            self._log_mapping_failed(
                mapping,
                parsed_result['message'],
                request_payload=request_payload,
                response_payload=response_payload,
            )
            return 'failed'

        self.account._log_sync(
            operation='sync_stock_product',
            endpoint='/api/v2/product/update_stock',
            method='MOCK' if self.account.environment == 'mock' else 'POST',
            request_payload=request_payload,
            response_payload=response_payload,
            status='success',
        )
        return 'synced'

    def _parse_update_stock_result(self, response, mapping):
        if not isinstance(response, dict):
            return {
                'status': 'failed',
                'message': _('Shopee stock update response format is invalid.'),
                'matched_success': False,
                'matched_failure': False,
            }

        failure_list = response.get('failure_list') or []
        success_list = response.get('success_list') or []
        matched_failure = self._find_matching_stock_result(failure_list, mapping)
        if matched_failure:
            return {
                'status': 'failed',
                'message': self._stock_failure_message(matched_failure),
                'matched_success': False,
                'matched_failure': matched_failure,
                'success_list': success_list,
                'failure_list': failure_list,
            }

        if response.get('success') is True and not failure_list:
            return {
                'status': 'success',
                'message': False,
                'matched_success': {'success': True},
                'matched_failure': False,
                'success_list': success_list,
                'failure_list': failure_list,
            }

        matched_success = self._find_matching_stock_result(success_list, mapping)
        if matched_success:
            return {
                'status': 'success',
                'message': False,
                'matched_success': matched_success,
                'matched_failure': False,
                'success_list': success_list,
                'failure_list': failure_list,
            }

        if not success_list and not failure_list:
            return {
                'status': 'failed',
                'message': _('Shopee stock update response did not include success_list or failure_list confirmation.'),
                'matched_success': False,
                'matched_failure': False,
            }

        return {
            'status': 'failed',
            'message': _('Shopee stock update response did not confirm this item/model update.'),
            'matched_success': False,
            'matched_failure': False,
            'success_list': success_list,
            'failure_list': failure_list,
        }

    def _find_matching_stock_result(self, result_list, mapping):
        if not isinstance(result_list, list):
            return False
        for result in result_list:
            if not isinstance(result, dict):
                continue
            if self._stock_result_matches_mapping(result, mapping):
                return result
        return False

    def _stock_result_matches_mapping(self, result, mapping):
        result_item_id = result.get('item_id')
        result_model_id = result.get('model_id')
        item_matches = not result_item_id or str(result_item_id) == str(mapping.item_id)
        if not item_matches:
            return False
        if mapping.model_id:
            return str(result_model_id or '') == str(mapping.model_id)
        return not result_model_id or str(result_model_id) in ('0', '')

    def _stock_failure_message(self, failure):
        for field_name in ('failed_reason', 'failure_reason', 'reason', 'message', 'error'):
            if failure.get(field_name):
                return _('Shopee stock update failed: %s') % failure.get(field_name)
        return _('Shopee stock update failed for this item/model.')

    def _prepare_stock_payload(self, mapping, stock):
        payload = {
            'mapping_id': mapping.id,
            'product_id': mapping.product_id.id,
            'default_code': mapping.product_id.default_code,
            'item_id': mapping.item_id,
            'stock': stock,
        }
        if mapping.model_id:
            payload['model_id'] = mapping.model_id
        return payload

    def _log_mapping_failed(self, mapping, message, request_payload=None, response_payload=None):
        self.account._log_sync(
            operation='sync_stock_product',
            endpoint='/api/v2/product/update_stock',
            method='MOCK' if self.account.environment == 'mock' else 'POST',
            request_payload=request_payload or self._prepare_stock_payload(mapping, 0),
            response_payload=response_payload or {},
            status='failed',
            error_message=message,
        )
