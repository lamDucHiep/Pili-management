/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";

// Patch Odoo's FormController to prompt and warn the user when trying to navigate away
patch(FormController.prototype, {
    async beforeLeave(options) {
        const scanner = window.pili_active_scanner;
        if (scanner && scanner.clientScanMap && scanner.clientScanMap.size > 0) {
            const confirmLeave = confirm(_t("You have unsaved scanned quantities. Are you sure you want to leave?"));
            if (!confirmLeave) {
                return false; 
            }
            scanner.clientScanMap.clear();
            scanner.state.unsavedCount = 0;
        }
        return super.beforeLeave(...arguments);
    }
});
