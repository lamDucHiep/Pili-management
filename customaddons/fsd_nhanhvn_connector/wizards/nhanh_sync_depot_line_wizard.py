# -*- coding: utf-8 -*-

from odoo import api, fields, models, tools

class NhanhSyncDepotLineWizard(models.TransientModel):
    _name = 'nhanh.sync_depot_line_wizard'

    wizard_id = fields.Many2one('nhanh.sync.depot.wizard', string='Wizard', ondelete='cascade')

    is_selected = fields.Boolean(string='Select', default=True)
    nhanh_depot_id = fields.Char(string='Nhanh Depot ID', readonly=True)
    nhanh_depot_name = fields.Char(string='Nhanh Depot Name', readonly=True)

    odoo_warehouse_id = fields.Many2one('stock.warehouse', string='Odoo Warehouse Matches')
    status = fields.Char(string='Status', readonly=True)