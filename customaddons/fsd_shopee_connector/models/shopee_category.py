# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ShopeeCategory(models.Model):
    _name = 'shopee.category'
    _description = 'Shopee Category'
    _order = 'account_id, complete_name, shopee_category_id'
    _rec_name = 'complete_name'

    account_id = fields.Many2one(
        'shopee.account',
        string='Shopee Account',
        required=True,
        index=True,
        ondelete='cascade',
    )
    shopee_category_id = fields.Char(string='Shopee Category ID', required=True, index=True)
    name = fields.Char(string='Category Name', required=True)
    complete_name = fields.Char(string='Complete Name', required=True)
    parent_id = fields.Many2one(
        'shopee.category',
        string='Parent Category',
        index=True,
        ondelete='set null',
    )
    child_ids = fields.One2many(
        'shopee.category',
        'parent_id',
        string='Child Categories',
        readonly=True,
    )
    parent_shopee_category_id = fields.Char(string='Parent Shopee Category ID', index=True)
    product_count = fields.Integer(
        string='Product Count',
        compute='_compute_product_count',
    )
    product_category_id = fields.Many2one(
        'product.category',
        string='Odoo Product Category',
    )
    is_leaf = fields.Boolean(string='Leaf Category', default=True, index=True)
    metadata_synced_at = fields.Datetime(string='Requirements Synced At', readonly=True)
    weight_mandatory = fields.Boolean(default=True, readonly=True)
    dimension_mandatory = fields.Boolean(readonly=True)
    brand_mandatory = fields.Boolean(readonly=True)
    pre_order_min_days = fields.Integer(readonly=True)
    pre_order_max_days = fields.Integer(readonly=True)
    non_pre_order_days_to_ship = fields.Integer(readonly=True)
    size_chart_mandatory = fields.Boolean(readonly=True)
    support_image_size_chart = fields.Boolean(readonly=True)
    support_template_size_chart = fields.Boolean(readonly=True)
    gtin_validation_rule = fields.Selection([
        ('MANDATORY', 'Mandatory'),
        ('FLEXIBLE', 'Flexible'),
        ('OPTIONAL', 'Optional'),
    ], default='OPTIONAL', readonly=True)
    attribute_ids = fields.One2many('shopee.category.attribute', 'category_id', readonly=True)
    brand_ids = fields.One2many('shopee.category.brand', 'category_id', readonly=True)
    size_chart_template_ids = fields.One2many('shopee.category.size.chart.template', 'category_id', readonly=True)
    active = fields.Boolean(default=True)

    _account_category_unique = models.Constraint(
        'unique(account_id, shopee_category_id)',
        'A Shopee category already exists for this account.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('complete_name') and vals.get('name'):
                vals['complete_name'] = vals['name']
        return super().create(vals_list)

    def write(self, vals):
        if 'name' in vals and not vals.get('complete_name'):
            vals = dict(vals)
            vals['complete_name'] = vals['name']
        return super().write(vals)

    def action_sync_requirements(self):
        self.ensure_one()
        if not self.account_id:
            raise UserError(_('Select a Shopee account before syncing requirements.'))
        if not self.is_leaf:
            raise UserError(_('Select a leaf Shopee category before syncing requirements.'))
        try:
            self.account_id._get_product_service().sync_category_metadata(self)
        except Exception as error:
            raise UserError(_('Shopee requirement sync failed: %s') % error) from error
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _compute_product_count(self):
        Mapping = self.env['shopee.product.mapping'].sudo()
        for category in self:
            category.product_count = Mapping.search_count([
                ('account_id', '=', category.account_id.id),
            ]) if category.account_id else 0
