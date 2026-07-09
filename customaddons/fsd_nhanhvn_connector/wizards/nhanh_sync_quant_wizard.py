# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class NhanhSyncQuantWizard(models.TransientModel):
    _name = 'nhanh.sync.quant.wizard'
    _description = 'Inventory Sync Wizard from Nhanh.vn'

    line_ids = fields.One2many('nhanh.sync.quant.line.wizard', 'wizard_id', string='Product Details')

    def action_confirm_sync(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda l: l.is_selected)

        if not selected_lines:
            raise UserError(_("Please select at least one valid product to sync inventory quantity!"))

        QuantObj = self.env['stock.quant']

        for line in selected_lines:
            odoo_location = line.odoo_warehouse_id.lot_stock_id
            try:
                QuantObj.with_context(inventory_mode=True) \
                    .with_company(odoo_location.company_id).create({
                    'product_id': line.odoo_product_id.id,
                    'location_id': odoo_location.id,
                    'inventory_quantity': line.remain_qty,
                }).action_apply_inventory()
            except Exception as e:
                raise UserError(_("Odoo system error when updating stock quantity for product [%s]: %s") % (line.barcode, str(e)))

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Sync Successful!'),
                'message': _('Updated inventory for %s selected product lines.') % len(selected_lines),
                'sticky': False,
                'type': 'success',
                'next': {
                    'type': 'ir.actions.act_window_close'
                },
            }
        }

