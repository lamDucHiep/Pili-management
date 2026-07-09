/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { useChildSubEnv, Component, xml } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { FormArchParser } from "@web/views/form/form_arch_parser";
import { parseXML } from "@web/core/utils/xml";
import { _t } from "@web/core/l10n/translation";

const ResUserGroupIdsField = registry.category("fields").get("res_user_group_ids").component;

patch(ResUserGroupIdsField.prototype, {
    setup() {
        super.setup();

        useChildSubEnv({
            parentRecord: this.props.record,
        });

        this._fields['pili_stock_detail_btn'] = { type: 'boolean', string: _t('Detail Permissions') };
        this.fields['pili_stock_detail_btn'] = { type: 'boolean', string: _t('Detail Permissions') };

        const { categories } = this.props.record.data.view_group_hierarchy;
        const models = { main: { fields: this._fields } };
        const odoo = window.odoo || {};

        const arch = `
            <t>
                <group>
                    ${categories.map((category) => {
                        if (category.is_stock) {
                            return `
                                <group string="${category.name}">
                                    ${category.privilege_ids.map((privilegeId) => {
                                        const privilege = this.props.record.data.view_group_hierarchy.privileges[privilegeId];
                                        return `<field name="${this.getFieldName(privilege)}" widget="res_user_group_ids_privilege"/>`;
                                    }).join("")}
                                     ${category.is_stock ? `
                                        <field
                                            name="pili_stock_detail_btn"
                                            widget="pili_stock_detail_button_widget"
                                        />
                                    ` : ""}
                                </group>
                            `;
                        } else {
                            return `
                                <group string="${category.name}">
                                    ${category.privilege_ids.map((privilegeId) => {
                                        const privilege = this.props.record.data.view_group_hierarchy.privileges[privilegeId];
                                        return `<field name="${this.getFieldName(privilege)}" widget="res_user_group_ids_privilege"/>`;
                                    }).join("")}
                                </group>
                            `;
                        }
                    }).join("")}
                </group>
                ${odoo.debug ? this.getExtraGroupsArch() : ""}
            </t>`;
        this.archInfo = new FormArchParser().parse(parseXML(arch), models, "main");
    }
});


// Custom button field widget inside the virtual FormRenderer
class PiliStockDetailButtonWidget extends Component {
    static template = xml`
        <div class="d-flex align-items-center mt-2 w-100">
            <button class="btn btn-secondary d-inline-flex align-items-center gap-1 text-primary border-primary bg-light" 
                    t-on-click="onClickDetail" 
                    type="button" 
                    style="border-radius: 4px; padding: 6px 12px; font-weight: 500; transition: all 0.2s ease;">
                <i class="fa fa-sliders me-1"/> <t t-out="buttonLabel"/>
            </button>
        </div>
    `;

    setup() {
        this.actionService = useService("action");
        this.notificationService = useService("notification");
        this.buttonLabel = _t("View/Edit Inventory Permission Details");
    }

    onClickDetail() {
        const parentRecord = this.env.parentRecord;
        if (!parentRecord) {
            return;
        }
        if (!parentRecord.resId) {
            this.notificationService.add(_t("Please save the user before viewing detailed permissions."), {
                type: "warning",
            });
            return;
        }

        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: _t("Inventory Permission Details"),
            res_model: "pili.stock.permission.wizard",
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
            context: {
                default_user_id: parentRecord.resId,
            }
        });
    }
}

PiliStockDetailButtonWidget.props = { ...standardFieldProps };
registry.category("fields").add("pili_stock_detail_button_widget", {
    component: PiliStockDetailButtonWidget,
});
