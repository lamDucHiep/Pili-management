# -*- coding: utf-8 -*-
from odoo import _, fields, models


class ShopeeProductMapping(models.Model):
    _name = 'shopee.product.mapping'
    _description = 'Shopee Product Mapping'
    _order = 'account_id, seller_sku, item_id, model_id'

    account_id = fields.Many2one(
        'shopee.account',
        string='Shopee Account',
        required=True,
        index=True,
        ondelete='cascade',
    )
    product_id = fields.Many2one(
        'product.product',
        string='Odoo Product',
        required=True,
        index=True,
        ondelete='cascade',
    )
    shop_id = fields.Char(string='Shop ID', index=True)
    item_id = fields.Char(string='Shopee Item ID', required=True, index=True)
    model_id = fields.Char(string='Shopee Model ID', index=True, default='')
    seller_sku = fields.Char(string='Seller SKU', index=True)
    active = fields.Boolean(default=True)

    _account_item_model_unique = models.Constraint(
        'unique(account_id, item_id, model_id)',
        'A Shopee product mapping already exists for this account, item, and model.',
    )

    def action_delete_shopee_item_and_mapping(self):
        if not self:
            return True
        Mapping = self.env['shopee.product.mapping'].sudo()
        summary = {
            'deleted_item_count': 0,
            'deleted_mapping_count': 0,
            'failed_item_count': 0,
        }
        processed_keys = set()
        for mapping in self.sudo():
            if not mapping.account_id:
                summary['failed_item_count'] += 1
                continue
            if not mapping.item_id:
                summary['failed_item_count'] += 1
                continue
            key = (mapping.account_id.id, mapping.item_id)
            if key in processed_keys:
                continue
            processed_keys.add(key)
            item_mappings = Mapping.search([
                ('account_id', '=', mapping.account_id.id),
                ('item_id', '=', mapping.item_id),
                ('active', '=', True),
            ])
            result = mapping.account_id._get_product_service().delete_product_mappings(item_mappings)
            summary['deleted_item_count'] += result.get('deleted_item_count', 0)
            summary['deleted_mapping_count'] += result.get('deleted_mapping_count', 0)
            summary['failed_item_count'] += result.get('failed_item_count', 0)

        if summary['failed_item_count']:
            message = _(
                'Deleted %(deleted_item_count)s Shopee item(s) and %(deleted_mapping_count)s local mapping(s). '
                '%(failed_item_count)s item(s) failed and their mappings were kept. Check Sync Logs.'
            ) % summary
            notification_type = 'warning'
        else:
            message = _(
                'Deleted %(deleted_item_count)s Shopee item(s) and %(deleted_mapping_count)s local mapping(s).'
            ) % summary
            notification_type = 'success'
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Shopee'),
                'message': message,
                'type': notification_type,
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'reload',
                },
            },
        }
