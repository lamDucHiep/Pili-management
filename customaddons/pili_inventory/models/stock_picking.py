# -*- coding: utf-8 -*-

import logging

from odoo import api, models,  fields, _, Command
from odoo.exceptions import AccessError

_logger = logging.getLogger(__name__)

PICKING_TYPE_INCOMING = 'incoming'
PICKING_TYPE_OUTGOING = 'outgoing'


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    operation_type = fields.Selection([
        ('none', 'None'),
        ('pili_transfer', 'Transfer To Hub'),
        ('pili_receipt', 'Receipt From Hub')
    ], string='Pili Operation Type', default='none', required=True, copy=False, tracking=True)

    def pili_is_goods_receipt(self):
        self.ensure_one()
        return self.picking_type_id.code == PICKING_TYPE_INCOMING

    def pili_is_goods_dispatch(self):
        self.ensure_one()
        return self.picking_type_id.code == PICKING_TYPE_OUTGOING

    def pili_get_sale_discount(self):
        """Get total discount amount from linked sale order."""
        self.ensure_one()
        if 'sale_id' not in self._fields or not self.sale_id:
            return 0.0
        discount = 0.0
        for line in self.sale_id.order_line:
            if line.discount:
                discount += (line.price_unit * line.product_uom_qty * line.discount / 100.0)
        return discount



    @api.model_create_multi
    def create(self, vals_list):
        env = self.env
        if env.user.has_group('pili_inventory.group_stock_wk'):
            raise AccessError(_('Warehouse keeper dont have role for create receipt'))

        res = super().create(vals_list)
        try:
            to_send_mail = res.filtered(lambda r: r.move_ids)
            if to_send_mail:
               template = env.ref('pili_inventory.email_template_stock_picking_notice')
               partner = env.ref('pili_inventory.partner_manage_pili')
               to_send_mail.mapped(lambda r: r._send_stocking_picking_mail_alert(template, partner.id, r.id))
               self._push_stock_picking_notification(partner, env['bus.bus'])
        except Exception as e:
            error_msg = 'An error occured while sending mail alert: %s' % e
            _logger.error(error_msg)
            env['ir.logging'].create({
                'name': _logger.name ,
                'type': 'server',
                'level': 'error',
                'message': error_msg,
                'path': 'pili_inventory/models/stock_picking.py',
                'line': '17',
                'func': 'create',
            })
        return res

    @api.model
    def _push_stock_picking_notification(self, partner, bus_line):
        bus_line._sendone(partner, 'notification_stock_picking_template',
                                     {
                                         'type': 'success',
                                         'message': _("A new stocking picking was added to the stocking inventory."),
                                         'sticky': True,
                                     })
        return True

    @api.model
    def _send_stocking_picking_mail_alert(self, template, partner_id, res_id):
        self.ensure_one()
        template.send_mail(res_id,
                           email_values={'recipient_ids': [Command.link(partner_id)],},
                           force_send=False)
        return True



    def pili_get_purchase_discount(self):
        """Get total discount amount from linked purchase order."""
        self.ensure_one()
        if 'purchase_id' not in self._fields or not self.purchase_id:
            return 0.0
        discount = 0.0
        if self.purchase_id and self.purchase_id.order_line:
            if 'discount' in self.purchase_id.order_line._fields:
                for line in self.purchase_id.order_line:
                    if line.discount:
                        discount += (line.price_unit * line.product_qty * line.discount / 100.0)
        return discount

    def action_get_internal_transfer_from_main_inventory(self):
        picking_type = self.env['stock.picking.type'].search([
            ('warehouse_id.name', '=', 'KHO THỦ ĐỨC'),
            ('code', '=', 'internal')
        ], limit=1)

        source_location = self.env['stock.location'].search([
            ('complete_name', 'in', ('WH_TD/Stock', 'WH_TD/Tồn kho'))
        ], limit=1)

        dest_location = self.env['stock.location'].search([
            ('complete_name', 'ilike', 'Chuyển TĐ đến')
        ], limit=1)

        view_tree_id = self.env.ref('stock.vpicktree').id
        view_form_id = self.env.ref('stock.view_picking_form').id

        return {
            'name': _('Transfer to hub'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'views': [(view_tree_id, 'list'), (view_form_id, 'form')],
            'domain': [('picking_type_code', '=', 'internal'), ('operation_type', '=', 'pili_transfer')],
            'context': {
                'picking_type_code': 'internal',
                'default_picking_type_id': picking_type.id if picking_type else False,
                'default_partner_id': self.env.user.partner_id.id,
                'default_location_id': source_location.id if source_location else False,
                'default_location_dest_id': dest_location.id if dest_location else False,
                'default_operation_type': 'pili_transfer',

                'pili_current_op_type': 'pili_transfer',
            },
            'target': 'current',
        }

    def action_get_receipt_from_main_inventory(self):
        picking_type = self.env['stock.picking.type'].search([
            ('warehouse_id.name', '=', 'KHO ĐÀ NẴNG'),
            ('code', '=', 'incoming')
        ], limit=1)

        view_tree_id = self.env.ref('stock.vpicktree').id
        view_form_id = self.env.ref('stock.view_picking_form').id

        return {
            'name': _('Receipt from hub'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'views': [(view_tree_id, 'list'), (view_form_id, 'form')],
            'domain': [('picking_type_code', '=', 'incoming'), ('operation_type', '=', 'pili_receipt')],
            'context': {
                'picking_type_code': 'incoming',
                'default_picking_type_id': picking_type.id if picking_type else False,
                'default_partner_id': self.env.user.partner_id.id,
                'default_operation_type': 'pili_receipt',
                'pili_current_op_type': 'pili_receipt',
            },
            'target': 'current',
        }

    @api.onchange('location_dest_id')
    def _onchange_pili_location_dest_id(self):
        is_pili_receipt = self.operation_type == 'pili_receipt' or self.env.context.get(
            'operation_type') == 'pili_receipt'
        if not is_pili_receipt:
            return
        dest_warehouse = self.location_dest_id.warehouse_id
        if dest_warehouse.in_type_id and self.picking_type_id != dest_warehouse.in_type_id:
            self.picking_type_id = dest_warehouse.in_type_id.id

    @api.onchange('picking_type_id', 'location_dest_id')
    def _onchange_picking_type(self):
        res = super()._onchange_picking_type()
        is_pili_receipt = self.operation_type == 'pili_receipt' or self.env.context.get(
            'operation_type') == 'pili_receipt'
        if not is_pili_receipt:
            return res
        wh_mapping = {
            'WH_BD': 'pili_inventory.sl_td_to_bd',
            'WH_DN': 'pili_inventory.sl_td_to_dn',
            'WH_19': 'pili_inventory.sl_td_to_ndc',
        }
        dest_loc_code = self.location_dest_id.warehouse_id.code

        if dest_loc_code in wh_mapping:
            xml_id = wh_mapping[dest_loc_code]
            src_loc = self.env.ref(xml_id, raise_if_not_found=False)
            if src_loc:
                self.location_id = src_loc.id
        return res