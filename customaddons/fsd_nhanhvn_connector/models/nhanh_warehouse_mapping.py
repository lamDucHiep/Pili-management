# -*- coding: utf-8 -*-

from odoo import api, fields, models

class NhanhWarehouseMapping(models.Model):
    _name = 'nhanh.warehouse.mapping'
    _description = 'Nhanh mapping warehouse'

    backend_id = fields.Many2one('setting.config', string='Nhanh config', required=True, ondelete='cascade')
    nhanh_depot_id = fields.Char(string='Warehouse ID - Nhanh', required=True)
    nhanh_depot_name = fields.Char(string='Name - Nhanh', required=True)
    odoo_warehouse_id = fields.Many2one('stock.warehouse', string='Warehouse Odoo', required=True)
