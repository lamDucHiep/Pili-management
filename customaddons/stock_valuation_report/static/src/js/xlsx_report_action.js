/** @odoo-module **/

import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";

registry.category("ir.actions.report handlers").add("sh_xlsx_handler", async (action) => {
    if (action.report_type === 'xlsx' && action.data && action.data.model === 'sh.stock.valuation.report.wizard') {
        await download({
            url: '/xlsx_report/stock_valuation',
            data: action.data,
        });
        return true;
    }
    return false;
});
