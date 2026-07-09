/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class SmartFitDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = useState({
            loading: true,
            period: "30",
            summary: {
                total_tryons: 0,
                completed_tryons: 0,
                failed_tryons: 0,
                total_credits_used: 0,
            },
            dailyTryons: [],
            topProducts: [],
        });

        onWillStart(async () => {
            await this.loadDashboard();
        });
    }

    async loadDashboard(period = this.state.period) {
        this.state.loading = true;
        this.state.period = period;
        try {
            const data = await this.orm.call("pili.smart.fit.log", "get_dashboard_data", [period]);
            this.state.summary = data.summary || this.state.summary;
            this.state.dailyTryons = data.daily_tryons || [];
            this.state.topProducts = data.top_products || [];
        } finally {
            this.state.loading = false;
        }
    }

    get maxDailyTryons() {
        return Math.max(...this.state.dailyTryons.map((item) => item.count), 1);
    }

    get chartPoints() {
        const series = this.state.dailyTryons;
        if (!series.length) {
            return "";
        }
        const width = 640;
        const height = 220;
        const paddingX = 28;
        const drawableWidth = width - paddingX * 2;
        return series
            .map((item, index) => {
                const x = series.length === 1
                    ? width / 2
                    : paddingX + (index / (series.length - 1)) * drawableWidth;
                const y = height - (item.count / this.maxDailyTryons) * (height - 20) - 10;
                return `${index === 0 ? "M" : "L"} ${x} ${y}`;
            })
            .join(" ");
    }

    get areaPoints() {
        const line = this.chartPoints;
        if (!line) {
            return "";
        }
        return `${line} L 612 220 L 28 220 Z`;
    }

    getPointX(index) {
        const width = 640;
        const paddingX = 28;
        const drawableWidth = width - paddingX * 2;
        if (this.state.dailyTryons.length <= 1) {
            return width / 2;
        }
        return paddingX + (index / (this.state.dailyTryons.length - 1)) * drawableWidth;
    }

    getPointY(item) {
        return 220 - (item.count / this.maxDailyTryons) * (220 - 20) - 10;
    }

    formatNumber(value) {
        return Number(value || 0).toLocaleString("en-US");
    }

    formatCredits(value) {
        return Number(value || 0).toLocaleString("en-US", {
            minimumFractionDigits: 0,
            maximumFractionDigits: 2,
        });
    }

    formatDateLabel(value) {
        if (!value) {
            return "-";
        }
        return new Date(value).toLocaleDateString("en-GB", {
            day: "2-digit",
            month: "short",
        });
    }

    openLogs() {
        this.action.doAction("pili_smart_fit.action_pili_smart_fit_log");
    }
}

SmartFitDashboard.template = "pili_smart_fit.SmartFitDashboard";

registry.category("actions").add("pili_smart_fit.dashboard", SmartFitDashboard);
