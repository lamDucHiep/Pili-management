# -*- coding: utf-8 -*-

from odoo import _, api, fields, models

class StockLocation(models.Model):
    _inherit = 'stock.location'

    def should_bypass_reservation(self):
        self.ensure_one()
        return self.usage in ('customer', 'inventory', 'production')

    @api.depends('name', 'location_id.complete_name', 'usage')
    @api.depends_context('formatted_display_name')
    def _compute_display_name(self):
        super()._compute_display_name()
        custom_op_type = self.env.context.get('pili_current_op_type')
        for location in self:
            location.display_name = self._format_location_display_name(location)

            if custom_op_type == 'pili_transfer':
                if location.complete_name == 'Chuyển TĐ đến BD':
                    location.display_name = 'KBD - KHO BÌNH DƯƠNG'
                elif location.complete_name == 'Chuyển TĐ đến ĐN':
                    location.display_name = 'KHO ĐÀ NẴNG'
                elif location.complete_name == 'Chuyển TĐ đến NĐC':
                    location.display_name = '19 NGUYỄN ĐÌNH CHIỂU'
            elif custom_op_type == 'pili_receipt':
                if location.complete_name in ['Chuyển TĐ đến BD', 'Chuyển TĐ đến ĐN', 'Chuyển TĐ đến NĐC']:
                    location.display_name = 'KHO THỦ ĐỨC'

    def _format_location_display_name(self, location):
        complete_name = location.complete_name or ''
        if not location.warehouse_id:
            return complete_name

        prefix_eng = f"{location.warehouse_id.code}/Stock"
        prefix_vn = f"{location.warehouse_id.code}/Tồn kho"

        if complete_name.startswith(prefix_eng):
            suffix = complete_name[len(prefix_eng):].lstrip('/')
        elif complete_name.startswith(prefix_vn):
            suffix = complete_name[len(prefix_vn):].lstrip('/')
        else:
            return complete_name

        if not suffix:
            return location.warehouse_id.name

        return f"{location.warehouse_id.name}/{suffix}"

