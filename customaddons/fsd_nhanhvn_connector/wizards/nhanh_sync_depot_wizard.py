# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError

class NhanhSyncDepotWizard(models.TransientModel):
    _name = 'nhanh.sync.depot.wizard'

    backend_id = fields.Many2one('setting.config', string='Nhanh Configuration')
    line_ids = fields.One2many('nhanh.sync_depot_line_wizard', 'wizard_id', string='Depot Details')

    def action_confirm_sync(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda l: l.is_selected)

        if not selected_lines:
            raise UserError(_("Please select at least one warehouse to save the mapping configuration!"))

        mapped_odoo_warehouse_ids = []

        for line in selected_lines:
            if line.odoo_warehouse_id:
                wh_id = line.odoo_warehouse_id.id
                # If this Odoo warehouse is already mapped to another Nhanh depot in current selection
                if wh_id in mapped_odoo_warehouse_ids:
                    raise UserError(_(
                        "Configuration Duplication!\n"
                        "You cannot map multiple Nhanh.vn depots to the same Odoo warehouse: [%s].\n"
                        "Please review your selection before saving!"
                    ) % line.odoo_warehouse_id.name)

                mapped_odoo_warehouse_ids.append(wh_id)

        MappingObj = self.env['nhanh.warehouse.mapping']

        for line in selected_lines:
            # Tìm kiếm xem bản ghi mapping này đã tồn tại trong hệ thống chưa
            existing_mapping = MappingObj.search([
                ('backend_id', '=', self.backend_id.id),
                ('nhanh_depot_id', '=', line.nhanh_depot_id)
            ], limit=1)

            vals = {
                'nhanh_depot_name': line.nhanh_depot_name,
                'odoo_warehouse_id': line.odoo_warehouse_id.id if line.odoo_warehouse_id else False
            }

            if existing_mapping:
                existing_mapping.write(vals)
            else:
                vals.update({
                    'backend_id': self.backend_id.id,
                    'nhanh_depot_id': line.nhanh_depot_id,
                })
                MappingObj.create(vals)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Mapping Successful!'),
                'message': _('Saved warehouse mapping configuration for %s lines.') % len(selected_lines),
                'sticky': False,
                'type': 'success',
                'next': {
                    'type': 'ir.actions.act_window_close' 
                },
            }
        }