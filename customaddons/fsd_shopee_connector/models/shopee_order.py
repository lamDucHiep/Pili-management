# -*- coding: utf-8 -*-
from odoo import _, fields, models

from ..services import ShopeeLogisticsService


class ShopeeOrder(models.Model):
    _name = 'shopee.order'
    _description = 'Shopee Order'
    _order = 'synced_at desc, id desc'
    _rec_name = 'order_sn'

    account_id = fields.Many2one(
        'shopee.account',
        string='Shopee Account',
        required=True,
        index=True,
        ondelete='cascade',
    )
    order_sn = fields.Char(string='Order SN', required=True, index=True)
    order_status = fields.Selection(
        [
            ('UNPAID', 'Unpaid'),
            ('READY_TO_SHIP', 'Ready To Ship'),
            ('PROCESSED', 'Processed'),
            ('SHIPPED', 'Shipped'),
            ('TO_CONFIRM_RECEIVE', 'To Confirm Receive'),
            ('TO_RETURN', 'To Return'),
            ('COMPLETED', 'Completed'),
        ],
        string='Order Status',
        required=True,
        index=True,
    )
    sale_order_id = fields.Many2one(
        'sale.order',
        string='Sale Order',
        readonly=True,
        ondelete='set null',
    )
    package_number = fields.Char(string='Package Number', readonly=True, copy=False)
    tracking_number = fields.Char(string='Tracking Number', readonly=True, copy=False)
    shipping_carrier = fields.Char(string='Shipping Carrier', readonly=True, copy=False)
    raw_data = fields.Text(string='Raw Data', readonly=True)
    synced_at = fields.Datetime(string='Synced At', readonly=True)

    _account_order_sn_unique = models.Constraint(
        'unique(account_id, order_sn)',
        'A Shopee order already exists for this account and order SN.',
    )

    def _get_logistics_service(self):
        self.ensure_one()
        return ShopeeLogisticsService(self)

    def action_update_logistics(self):
        self.ensure_one()
        try:
            result = self._get_logistics_service().update_logistics()
        except Exception as error:
            self.account_id._log_sync(
                operation='update_logistics',
                endpoint='/api/v2/logistics/get_tracking_number',
                method='MOCK' if self.account_id.environment == 'mock' else 'GET',
                request_payload={'order_sn': self.order_sn, 'shopee_order_id': self.id},
                response_payload=getattr(error, 'response_payload', {}),
                status='failed',
                error_message=str(error),
            )
            raise UserError(_('Shopee logistics update failed: %s') % error) from error

        return self.account_id._notification(
            _('Logistics updated. Carrier: %(shipping_carrier)s, Tracking: %(tracking_number)s') % result,
            'success',
        )

    def action_ship_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ship Shopee Order'),
            'res_model': 'shopee.ship.order.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_order_id': self.id,
                'default_package_number': self.package_number,
            },
        }
