# -*- coding: utf-8 -*-
import json

from odoo import _, fields, models
from odoo.exceptions import UserError


class ShopeeShipOrderWizard(models.TransientModel):
    _name = 'shopee.ship.order.wizard'
    _description = 'Shopee Ship Order Wizard'

    order_id = fields.Many2one(
        'shopee.order',
        string='Shopee Order',
        required=True,
        readonly=True,
    )
    order_sn = fields.Char(related='order_id.order_sn', readonly=True)
    order_status = fields.Selection(related='order_id.order_status', readonly=True)
    package_number = fields.Char(string='Package Number')
    shipping_method = fields.Selection(
        [
            ('auto', 'Auto'),
            ('pickup', 'Pickup'),
            ('dropoff', 'Dropoff'),
            ('non_integrated', 'Non-integrated'),
        ],
        string='Shipping Method',
        required=True,
        default='auto',
    )
    pickup_payload = fields.Text(string='Pickup Payload JSON')
    dropoff_payload = fields.Text(string='Dropoff Payload JSON')
    non_integrated_payload = fields.Text(string='Non-integrated Payload JSON')
    shipping_parameters = fields.Text(string='Shipping Parameters', readonly=True)
    parameter_summary = fields.Char(string='Parameter Summary', readonly=True)
    show_raw_parameters = fields.Boolean(string='Show Raw Parameters')
    option_ids = fields.One2many(
        'shopee.ship.order.option',
        'wizard_id',
        string='Shipping Options',
    )
    pickup_address_option_id = fields.Many2one(
        'shopee.ship.order.option',
        string='Pickup Address',
    )
    pickup_time_option_id = fields.Many2one(
        'shopee.ship.order.option',
        string='Pickup Time Slot',
    )
    dropoff_branch_option_id = fields.Many2one(
        'shopee.ship.order.option',
        string='Dropoff Branch',
    )

    def action_get_shipping_parameters(self):
        self.ensure_one()
        try:
            result = self.order_id._get_logistics_service().get_shipping_parameters(
                package_number=self.package_number,
            )
        except Exception as error:
            raise UserError(_('Cannot get Shopee shipping parameters: %s') % error) from error

        self.shipping_parameters = json.dumps(result or {}, ensure_ascii=False, indent=2, default=str)
        if result.get('package_number') and not self.package_number:
            self.package_number = result.get('package_number')
        self._replace_shipping_options(result or {})
        self.parameter_summary = self._parameter_summary(result or {})
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_toggle_raw_parameters(self):
        self.ensure_one()
        self.show_raw_parameters = not self.show_raw_parameters
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_confirm_ship_order(self):
        self.ensure_one()
        payloads = self._payloads_for_method()
        try:
            result = self.order_id._get_logistics_service().ship_order(
                package_number=self.package_number,
                pickup=payloads.get('pickup'),
                dropoff=payloads.get('dropoff'),
                non_integrated=payloads.get('non_integrated'),
            )
        except Exception as error:
            raise UserError(_('Shopee ship order failed: %s') % error) from error

        notification_type = 'warning' if result.get('status') == 'skipped' else 'success'
        return self.order_id.account_id._notification(result.get('message'), notification_type)

    def _payloads_for_method(self):
        if self.shipping_method == 'pickup':
            return {'pickup': self._pickup_payload()}
        if self.shipping_method == 'dropoff':
            return {'dropoff': self._dropoff_payload()}
        if self.shipping_method == 'non_integrated':
            return {
                'non_integrated': self._json_payload(
                    self.non_integrated_payload,
                    'Non-integrated Payload JSON',
                ),
            }
        return {}

    def _json_payload(self, raw_value, label):
        if not raw_value:
            raise UserError(_('%s is required for this shipping method.') % label)
        try:
            payload = json.loads(raw_value)
        except ValueError as error:
            raise UserError(_('%s must be valid JSON.') % label) from error
        if not isinstance(payload, dict):
            raise UserError(_('%s must be a JSON object.') % label)
        return payload

    def _pickup_payload(self):
        if self.pickup_payload:
            return self._json_payload(self.pickup_payload, 'Pickup Payload JSON')
        if not self.pickup_address_option_id or not self.pickup_time_option_id:
            raise UserError(_('Click Get Parameters and select a pickup address and time slot.'))
        return {
            'address_id': self.pickup_address_option_id.payload_value('address_id'),
            'pickup_time_id': self.pickup_time_option_id.payload_value('pickup_time_id'),
        }

    def _dropoff_payload(self):
        if self.dropoff_payload:
            return self._json_payload(self.dropoff_payload, 'Dropoff Payload JSON')
        if not self.dropoff_branch_option_id:
            raise UserError(_('Click Get Parameters and select a dropoff branch.'))
        return {
            'branch_id': self.dropoff_branch_option_id.payload_value('branch_id'),
        }

    def _replace_shipping_options(self, result):
        self.option_ids.unlink()
        self.pickup_address_option_id = False
        self.pickup_time_option_id = False
        self.dropoff_branch_option_id = False

        pickup = result.get('pickup') or {}
        for address in pickup.get('address_list') or []:
            self._create_option('pickup_address', address, self._pickup_address_label(address))
            for slot in address.get('time_slot_list') or []:
                self._create_option('pickup_time', slot, self._pickup_time_label(slot))
        for slot in pickup.get('time_slot_list') or pickup.get('pickup_time_list') or []:
            self._create_option('pickup_time', slot, self._pickup_time_label(slot))

        dropoff = result.get('dropoff') or {}
        for branch in dropoff.get('branch_list') or []:
            self._create_option('dropoff_branch', branch, self._dropoff_branch_label(branch))

    def _parameter_summary(self, result):
        pickup = result.get('pickup') or {}
        dropoff = result.get('dropoff') or {}
        pickup_addresses = len(pickup.get('address_list') or [])
        pickup_times = sum(
            len(address.get('time_slot_list') or [])
            for address in pickup.get('address_list') or []
        )
        pickup_times += len(pickup.get('time_slot_list') or pickup.get('pickup_time_list') or [])
        dropoff_branches = len(dropoff.get('branch_list') or [])
        return _(
            'Pickup addresses: %(pickup_addresses)s | Pickup time slots: %(pickup_times)s | Dropoff branches: %(dropoff_branches)s'
        ) % {
            'pickup_addresses': pickup_addresses,
            'pickup_times': pickup_times,
            'dropoff_branches': dropoff_branches,
        }

    def _create_option(self, option_type, payload, label):
        option_key = self._option_key(option_type, payload)
        if not option_key:
            return False
        existing = self.option_ids.filtered(
            lambda option: option.option_type == option_type and option.option_key == option_key
        )
        if existing:
            return existing[:1]
        return self.env['shopee.ship.order.option'].sudo().create({
            'wizard_id': self.id,
            'option_type': option_type,
            'option_key': option_key,
            'label': label or option_key,
            'payload_json': json.dumps(payload or {}, ensure_ascii=False, default=str),
        })

    def _option_key(self, option_type, payload):
        key_by_type = {
            'pickup_address': 'address_id',
            'pickup_time': 'pickup_time_id',
            'dropoff_branch': 'branch_id',
        }
        return str((payload or {}).get(key_by_type[option_type]) or '')

    def _pickup_address_label(self, address):
        return (
            address.get('address')
            or address.get('full_address')
            or address.get('address_name')
            or _('Pickup address %s') % address.get('address_id')
        )

    def _pickup_time_label(self, slot):
        return (
            slot.get('time_text')
            or slot.get('date')
            or slot.get('pickup_time')
            or _('Pickup time %s') % slot.get('pickup_time_id')
        )

    def _dropoff_branch_label(self, branch):
        return (
            branch.get('name')
            or branch.get('branch_name')
            or branch.get('address')
            or _('Dropoff branch %s') % branch.get('branch_id')
        )


class ShopeeShipOrderOption(models.TransientModel):
    _name = 'shopee.ship.order.option'
    _description = 'Shopee Ship Order Option'
    _rec_name = 'label'

    wizard_id = fields.Many2one(
        'shopee.ship.order.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade',
    )
    option_type = fields.Selection(
        [
            ('pickup_address', 'Pickup Address'),
            ('pickup_time', 'Pickup Time'),
            ('dropoff_branch', 'Dropoff Branch'),
        ],
        string='Type',
        required=True,
    )
    option_key = fields.Char(string='Option Key', required=True)
    label = fields.Char(string='Label', required=True)
    payload_json = fields.Text(string='Payload JSON', required=True)

    def payload(self):
        self.ensure_one()
        try:
            return json.loads(self.payload_json or '{}')
        except ValueError:
            return {}

    def payload_value(self, key):
        self.ensure_one()
        value = self.payload().get(key)
        if value in (False, None, ''):
            raise UserError(_('Selected Shopee option is missing %s.') % key)
        return value
