# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    shopee_mapping_count = fields.Integer(
        string='Shopee Mapping Count',
        compute='_compute_shopee_mapping_count',
    )
    has_shopee_mapping = fields.Boolean(
        string='Has Shopee Mapping',
        compute='_compute_shopee_mapping_count',
    )
    can_push_to_shopee = fields.Boolean(
        string='Can Push to Shopee',
        compute='_compute_shopee_mapping_count',
    )

    def _compute_shopee_mapping_count(self):
        active_account_count = self.env['shopee.account'].sudo().search_count([('active', '=', True)])
        for template in self:
            mappings = template._get_active_shopee_mappings()
            count = len(mappings)
            mapped_account_count = len(mappings.mapped('account_id'))
            template.shopee_mapping_count = count
            template.has_shopee_mapping = bool(count)
            template.can_push_to_shopee = bool(active_account_count and mapped_account_count < active_account_count)

    def _get_active_shopee_mappings(self, account=False):
        self.ensure_one()
        domain = [
            ('product_id', 'in', self.product_variant_ids.ids),
            ('active', '=', True),
        ]
        if account:
            domain.append(('account_id', '=', account.id))
        return self.env['shopee.product.mapping'].sudo().search(domain)

    def _get_unmapped_shopee_accounts(self):
        self.ensure_one()
        mapped_accounts = self._get_active_shopee_mappings().mapped('account_id')
        domain = [('active', '=', True)]
        if mapped_accounts:
            domain.append(('id', 'not in', mapped_accounts.ids))
        return self.env['shopee.account'].sudo().search(domain, order='environment, id desc')

    def action_push_to_shopee(self):
        self.ensure_one()
        accounts = self._get_unmapped_shopee_accounts()
        if not accounts:
            if self._get_active_shopee_mappings():
                raise UserError(_('This product is already mapped to every active Shopee account. Open Shopee Mappings to manage existing mappings.'))
            raise UserError(_('Create an active Shopee account before pushing products.'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Push to Shopee'),
            'res_model': 'shopee.push.product.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_product_tmpl_id': self.id,
                'default_account_id': accounts[:1].id,
                'allowed_shopee_account_ids': accounts.ids,
            },
        }

    def action_view_shopee_mappings(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('fsd_shopee_connector.action_shopee_product_mapping')
        action['domain'] = [('product_id', 'in', self.product_variant_ids.ids)]
        action['context'] = {
            'default_product_id': self.product_variant_ids[:1].id,
            'search_default_active': 1,
        }
        return action
