# -*- coding: utf-8 -*-

from odoo import models, fields, api, _

class NhanhSyncQuantLineWizard(models.TransientModel):
    _name = 'nhanh.sync.quant.line.wizard'
    _description = 'Product Line Details for Inventory Preview'

    wizard_id = fields.Many2one('nhanh.sync.quant.wizard', string='Wizard', ondelete='cascade')

    is_selected = fields.Boolean(string='Select', default=True)
    barcode = fields.Char(string='Barcode')
    nhanh_product_name = fields.Char(string='Product Name')
    remain_qty = fields.Float(string='Update Quantity', digits='Product Unit of Measure')
    nhanh_depot_id = fields.Char(string='Nhanh Depot ID')
    nhanh_depot_name = fields.Char(string='Nhanh Depot')
    remain_qty_cur = fields.Float(string='Current Quantity', digits='Product Unit of Measure')
    status = fields.Char(string='Status')

    odoo_product_id = fields.Many2one('product.product', string='Odoo Product')
    odoo_warehouse_id = fields.Many2one('stock.warehouse', string='Odoo Warehouse')