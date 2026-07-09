# -*- coding: utf-8 -*-
from odoo import models, api, fields
import logging

_logger=logging.getLogger(__name__)
class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def get_menu_tree_for_user(self, user_id):
        user = self.env["res.users"].browse(user_id)
        visible_ids = (
            self.with_user(user.id)
            .with_context(skip_fsd_loc=True)
            ._visible_menu_ids(debug=False)
        )
        visible_set = set(visible_ids)
        menus = self.search(
            [('id', 'in', list(visible_ids))],
            order="parent_path,name"
        )
        result = []
        for menu in menus:
            level = len([x for x in (menu.parent_path or '').split('/') if x]) - 1

            has_children = any(c.id in visible_set for c in menu.child_id)

            result.append({
                "id": menu.id,
                "name": menu.name,
                "parent_id": menu.parent_id.id,
                "level": max(level, 0),
                "hidden": menu.id in user.hidden_menu_ids.ids,
                "has_children": bool(has_children),
            })

        return result

    @api.model
    def toggle_hidden_menu(self, user_id, menu_id):
        user = self.env["res.users"].browse(user_id)
        all_menu_ids = self.search([('id', 'child_of', menu_id)]).ids
        if menu_id in user.hidden_menu_ids.ids:
            commands = [(3,m_id) for m_id in all_menu_ids]
            user.write({"hidden_menu_ids": commands})
            self.env.registry.clear_cache()
            return False
        commands = [(4,m_id) for m_id in all_menu_ids]
        user.write({"hidden_menu_ids": commands})
        self.env.registry.clear_cache()
        return True

    @api.model
    def _visible_menu_ids(self, debug= False):
        visible_ids = super()._visible_menu_ids(debug)
        current_user = self.env.user

        if self.env.su or current_user.has_group('base.group_system'):
            return visible_ids

        visible_set = set(visible_ids)

        if not self.env.context.get('skip_fsd_loc') and current_user.hidden_menu_ids:
            hidden_set = set(current_user.hidden_menu_ids.ids)
            discuss_menu = self.env.ref('mail.menu_root_discuss', raise_if_not_found=False)
            if discuss_menu and discuss_menu.id in hidden_set:
                hidden_set.remove(discuss_menu.id)
            visible_set -= hidden_set

        visible_menus = self.browse(visible_set)
        final_visible_set = set()

        for menu in visible_menus:
            ancestors = [int(p_id) for p_id in (menu.parent_path or '').split('/') if p_id]
            if all(a_id in visible_set for a_id in ancestors if a_id != menu.id):
                final_visible_set.add(menu.id)
        return list(final_visible_set)