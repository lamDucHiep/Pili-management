/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class HierarchyList extends Component {
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            menus: [],
            expanded: {},
        });
        onWillStart(async () => {
            const userId =
                this.props.action.context.user_being_checked;
            const menus = await this.orm.call(
                "ir.ui.menu",
                "get_menu_tree_for_user",
                [userId]
            );
            this.state.menus = menus;
            this.menuMap = {};

            for (const menu of menus) {
                this.menuMap[menu.id] = menu;
            }
        });
    }
    toggle(id) {
        const expanded = !Boolean(this.state.expanded[id]);
        this.state.expanded[id] = expanded;
        if (!expanded) {
            this.collapseChildren(id);
        }
    }
    collapseChildren(parentId) {
        for (const menu of this.state.menus) {
            if (menu.parent_id === parentId) {
                this.state.expanded[menu.id] = false;
                this.collapseChildren(menu.id);
            }
        }
    }
    isVisible(menu) {
        if (!menu.parent_id) {
            return true;
        }
        let pid = menu.parent_id;
        while (pid) {
            if (!this.state.expanded[pid]) {
                return false;
            }
            const parent = this.menuMap[pid];
            if (!parent) break;
            pid = parent.parent_id;
        }
        return true;
    }

    async toggleHidden(menu) {
        const userId = this.props.action.context.user_being_checked;
        const hidden = await this.orm.call(
            "ir.ui.menu",
            "toggle_hidden_menu",
            [
                [userId],
                menu.id,
            ]
        );
        menu.hidden = hidden;
        const updateChildrenUI = (parentId, newHiddenStatus) => {
            const allMenus = this.state?.menus || this.props?.menus || [];

            for (let m of allMenus) {
                const mParentId = Array.isArray(m.parent_id) ? m.parent_id[0] : m.parent_id;
                if (mParentId === parentId) {
                    m.hidden = newHiddenStatus;
                    updateChildrenUI(m.id, newHiddenStatus);
                }
            }
        };

        updateChildrenUI(menu.id, hidden);
        if (this.state && this.state.menus) {
            this.state.menus = [...this.state.menus];
        }
    }
}
HierarchyList.template = "fsd_hide_menu.HierarchyList";
registry.category("actions").add("fsd_hide_menu_tree", HierarchyList);