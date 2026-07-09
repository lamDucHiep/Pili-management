# -*- coding: utf-8 -*-

from odoo import api, fields, models, Command


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.depends('group_ids.pili_allowed_warehouse_ids')
    def _compute_pili_warehouse_ids(self):
        """
        State Machine: Synchronizes warehouses based on group changes.
        Follows SESE standard.
        """
        for user in self:
            # Entry: Extract unique warehouses from all assigned groups
            # .mapped() automatically flattens and removes duplicates
            warehouses = user.group_ids.mapped('pili_allowed_warehouse_ids')

            # Exit: Assign to the materialized stored field
            user.pili_warehouse_ids = [Command.set(warehouses.ids)]

    pili_warehouse_ids = fields.Many2many(
        'stock.warehouse',
        'pili_user_warehouse_rel',
        'user_id',
        'warehouse_id',
        compute='_compute_pili_warehouse_ids',
        store=True,
        readonly=True,
        help='Deterministic authority cache derived from security roles.'
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['pili_warehouse_ids']

    @api.model
    def _get_invalidation_fields(self):
        return super()._get_invalidation_fields() | {'pili_warehouse_ids'}


class ResGroups(models.Model):
    _inherit = 'res.groups'

    pili_allowed_warehouse_ids = fields.Many2many(
        'stock.warehouse',
        'pili_group_warehouse_rel',
        'group_id',
        'warehouse_id',
        string='Assigned Warehouses'
    )
