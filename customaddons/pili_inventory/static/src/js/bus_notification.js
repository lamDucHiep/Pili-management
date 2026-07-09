import { registry } from "@web/core/registry";

const busNotificationService = {
    dependencies: ["bus_service", "notification"],

    start(env, { bus_service, notification }) {
        bus_service.subscribe("notification_stock_picking_template", (payload) => {
            if (!payload || !payload.message) {
                return;
            }
            notification.add(payload.message, {
                title: payload.title,
                type: payload.type || "warning",
                sticky: !!payload.sticky,
            });
        });
        bus_service.start();
    },
};

registry.category("services").add(
    "pili_bus_notification",
    busNotificationService
);
