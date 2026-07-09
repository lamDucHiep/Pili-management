# -*- coding: utf-8 -*-
from odoo import fields, models


class ShopeeSyncLog(models.Model):
    _name = 'shopee.sync.log'
    _description = 'Shopee Sync Log'
    _order = 'create_date desc, id desc'

    name = fields.Char(string='Description', required=True)
    account_id = fields.Many2one(
        'shopee.account',
        string='Shopee Account',
        index=True,
        ondelete='set null',
    )
    operation = fields.Char(string='Operation', index=True)
    endpoint = fields.Char(string='Endpoint')
    method = fields.Selection(
        [
            ('GET', 'GET'),
            ('POST', 'POST'),
            ('PUT', 'PUT'),
            ('DELETE', 'DELETE'),
            ('MOCK', 'MOCK'),
            ('ODOO', 'ODOO'),
        ],
        string='Method',
    )
    request_payload = fields.Text(string='Request Payload')
    response_payload = fields.Text(string='Response Payload')
    status = fields.Selection(
        [
            ('success', 'Success'),
            ('failed', 'Failed'),
        ],
        string='Status',
        required=True,
        default='success',
        index=True,
    )
    error_message = fields.Text(string='Error Message')
    environment = fields.Selection(
        [
            ('mock', 'Mock'),
            ('sandbox', 'Sandbox'),
            ('production', 'Production'),
        ],
        string='Environment',
        index=True,
    )
