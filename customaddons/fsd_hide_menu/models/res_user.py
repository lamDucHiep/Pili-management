# -*- coding: utf-8 -*-
from odoo import models, fields, api

class ResUsers(models.Model):
    _inherit = 'res.users'

    hidden_menu_ids = fields.Many2many(
        'ir.ui.menu',
        'res_users_hidden_menu_rel',
        'user_id', 'menu_id',
        string='Hidden Menus'
    )

    visible_menu_count = fields.Integer(
        string='Visible Menu Count',
        compute='_compute_visible_menu_count'
    )

    def _compute_visible_menu_count(self):
        for user in self:
            MenuModel = self.env['ir.ui.menu'].with_user(user.id).sudo(False).with_context(skip_fsd_loc=False)
            visible_menu_ids = MenuModel._visible_menu_ids(debug=False)
            user.visible_menu_count = len(visible_menu_ids)

    def action_view_user_menus(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "fsd_hide_menu_tree",
            "name": f"Cấu hình Ẩn Menu cho {self.name}",
            "context": {
                "user_being_checked": self.id,
            },
        }