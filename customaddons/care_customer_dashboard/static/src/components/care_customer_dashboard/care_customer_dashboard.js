/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { registry } from "@web/core/registry";

export class CareCustomerDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.state = useState({
            loading: true,
            currentTab: "dashboard",
            kpis: {
                totalDeals: 0,
                avgDeal: 0,
                leadCount: 0,
                winRate: 0,
            },
            topDeals: [],
            monthlySeries: [],
            ownerSeries: [],
            leadsByMedium: [],
            leadsByCampaign: [],
            leadsBySource: [],
            monthlyGoal: {
                value: 0,
                target: 100000,
            },
            loyaltyPrograms: [],
            customers: [],
            tiers: [],
            interactions: [],
            customerSummary: {
                total: 0,
                pointsTotal: 0,
                tierCounts: {},
            },
            customerDirectory: [],
            customerTypeSeries: [],
            customerPurchaseSeries: [],
            topCustomers: [],
            segmentRevenue: [],
            recentOrders: [],
            pointTxs: [],
            coinTxs: [],
            trackingEmail: "",
            trackingJson:
                '{"event":"product_click","event_group":"interest","product_id":1,"url":"/product/sku-1","meta":{"utm":"demo"}}',
            trackingEvents: [],
            emailMarketing: {
                loading: false,
                loaded: false,
                templates: [],
                filtered: [],
                tags: ["all"],
                selectedTag: "all",
                query: "",
                selectedId: null,
                stats: {
                    total: 0,
                    recent: 0,
                    withCampaign: 0,
                    lastUpdated: "-",
                },
            },
            invoicing: {
                available: true,
                invoices: [],
                recentInvoices: [],
                totalAmount: 0,
                totalDue: 0,
                paidCount: 0,
                overdueCount: 0,
            },
            nowLabel: new Date().toLocaleDateString("en-GB"),
            selectedRow: {
                type: null,
                id: null,
            },
            sampleData: {
                enabled: false,
                data: null,
            },
            sampleCount: 4,
            uiLanguage: "en_US",
        });

        onWillStart(async () => {
            await this.loadCurrentLanguage();
            await this.loadAll();
        });
    }

    async loadCurrentLanguage() {
        try {
            const [langCode] = await this.orm.call("res.users", "care_get_dashboard_language", []);
            if (langCode) {
                this.state.uiLanguage = langCode;
            }
        } catch (error) {
            // Keep default language if user lang cannot be read.
        }
    }

    getLanguageLabel(langCode) {
        if (langCode === "vi_VN") {
            return "Tiếng Việt";
        }
        return "English";
    }

    async onLanguageSelect(langCode) {
        this.state.uiLanguage = langCode;
        await this.switchLanguage(langCode);
    }

    async switchLanguage(langCode) {
        const supported = ["vi_VN", "en_US"];
        const targetLang = supported.includes(langCode) ? langCode : "en_US";

        try {
            await this.orm.call("res.users", "care_set_dashboard_language", [targetLang]);
            this.notification.add(
                targetLang === "vi_VN" ? "Đã chuyển sang tiếng Việt." : "Switched to English.",
                { type: "success" }
            );
            window.setTimeout(() => {
                const url = new URL(window.location.href);
                url.searchParams.set("lang", targetLang);
                window.location.href = url.toString();
            }, 150);
        } catch (error) {
            this.notification.add("Cannot change language right now.", { type: "danger" });
        }
    }

    async modelExists(model) {
        const count = await this.orm.searchCount("ir.model", [["model", "=", model]]);
        return count > 0;
    }

    getSampleStorageKey() {
        return "ccd_sample_data_v1";
    }

    getStoredSampleData() {
        if (typeof window === "undefined" || !window.localStorage) {
            return null;
        }
        const raw = window.localStorage.getItem(this.getSampleStorageKey());
        if (!raw) {
            return null;
        }
        try {
            return JSON.parse(raw);
        } catch (error) {
            return null;
        }
    }

    storeSampleData(data) {
        if (typeof window === "undefined" || !window.localStorage) {
            return;
        }
        window.localStorage.setItem(this.getSampleStorageKey(), JSON.stringify(data));
    }

    clearStoredSampleData() {
        if (typeof window === "undefined" || !window.localStorage) {
            return;
        }
        window.localStorage.removeItem(this.getSampleStorageKey());
    }

    applySampleData(data) {
        if (!data) {
            return;
        }
        this.state.sampleData.enabled = true;
        this.state.sampleData.data = data;
        this.state.kpis = data.kpis;
        this.state.topDeals = data.topDeals;
        this.state.monthlySeries = data.monthlySeries;
        this.state.ownerSeries = data.ownerSeries;
        this.state.leadsByMedium = data.leadsByMedium;
        this.state.leadsByCampaign = data.leadsByCampaign;
        this.state.leadsBySource = data.leadsBySource;
        this.state.monthlyGoal = data.monthlyGoal;
        this.state.loyaltyPrograms = data.loyaltyPrograms;
        this.setCustomerStateFromProfiles(data.customers, data.tiers);
        this.state.interactions = data.interactions;
        this.state.recentOrders = data.recentOrders;
        this.state.pointTxs = data.pointTxs;
        this.state.coinTxs = data.coinTxs;
        this.state.trackingEvents = data.trackingEvents;
        this.state.invoicing.available = true;
        this.state.invoicing.invoices = data.invoicing.invoices;
        this.state.invoicing.recentInvoices = data.invoicing.recentInvoices;
        this.state.invoicing.totalAmount = data.invoicing.totalAmount;
        this.state.invoicing.totalDue = data.invoicing.totalDue;
        this.state.invoicing.paidCount = data.invoicing.paidCount;
        this.state.invoicing.overdueCount = data.invoicing.overdueCount;
        this.state.nowLabel = data.nowLabel || new Date().toLocaleDateString("en-GB");

        const templates = data.emailMarketing && data.emailMarketing.templates
            ? data.emailMarketing.templates
            : this.getFallbackEmailTemplates();
        this.applyEmailMarketingTemplates(templates);
    }

    buildSampleData(count) {
        const owners = ["Hien", "Minh", "Lan", "Khoa"];
        const mediums = [
            [11, "Facebook"],
            [12, "Website"],
            [13, "Referral"],
            [14, "Zalo"],
        ];
        const campaigns = [
            [21, "Summer Push"],
            [22, "VIP Relaunch"],
            [23, "Loyalty Boost"],
            [24, "Retarget"],
        ];
        const sources = [
            [31, "Ads"],
            [32, "Organic"],
            [33, "Partner"],
            [34, "Store"],
        ];
        const now = new Date();

        const leads = Array.from({ length: count }, (_, index) => {
            const created = new Date(now);
            created.setMonth(created.getMonth() - index);
            return {
                id: 1000 + index,
                name: `Sample Lead ${index + 1}`,
                expected_revenue: 12000 + index * 2500,
                probability: 25 + index * 15,
                create_date: created.toISOString(),
                user_id: [index + 1, owners[index % owners.length]],
                medium_id: mediums[index % mediums.length],
                source_id: sources[index % sources.length],
                campaign_id: campaigns[index % campaigns.length],
                type: index % 2 === 0 ? "opportunity" : "lead",
            };
        });

        const opportunities = leads.filter((lead) => lead.type === "opportunity");
        const totalDeals = opportunities.length;
        const totalRevenue = opportunities.reduce((sum, lead) => sum + (lead.expected_revenue || 0), 0);
        const avgDeal = totalDeals ? totalRevenue / totalDeals : 0;
        const winDeals = opportunities.filter((lead) => (lead.probability || 0) >= 90).length;
        const winRate = totalDeals ? Math.round((winDeals / totalDeals) * 100) : 0;

        const monthlySeries = this.buildMonthlySeries(opportunities);
        const ownerSeries = this.buildOwnerSeries(leads);
        const leadsByMedium = this.buildDistribution(leads, "medium_id");
        const leadsByCampaign = this.buildDistribution(leads, "campaign_id");
        const leadsBySource = this.buildDistribution(leads, "source_id");
        const monthTotal = this.getCurrentMonthTotal(opportunities);
        const target = Math.max(monthTotal * 1.2, 100000);

        const topDeals = opportunities
            .slice()
            .sort((a, b) => (b.expected_revenue || 0) - (a.expected_revenue || 0))
            .slice(0, 10);

        const loyaltyPrograms = Array.from({ length: count }, (_, index) => ({
            id: 2000 + index,
            name: `Sample Program ${index + 1}`,
            program_type: ["loyalty", "promotion", "gift_card", "promo_code"][index % 4],
            active: true,
            date_from: null,
            date_to: null,
            rules: [
                {
                    id: 2100 + index,
                    display_name: "Spend over $100",
                    minimum_amount: 100,
                    rule_type: "amount",
                    reward_point_amount: 10,
                },
            ],
            rewards: [
                {
                    id: 2200 + index,
                    display_name: "$5 off",
                    reward_type: "discount",
                    discount: 5,
                    discount_mode: "percent",
                },
            ],
        }));

        const tiers = [
            { id: 3001, name: "Bronze", code: "BRZ", min_points: 0, min_spend: 0 },
            { id: 3002, name: "Silver", code: "SLV", min_points: 200, min_spend: 2000 },
            { id: 3003, name: "Gold", code: "GLD", min_points: 500, min_spend: 5000 },
        ];

        const customers = Array.from({ length: count }, (_, index) => {
            const tier = tiers[index % tiers.length];
            const lastPurchase = new Date(now);
            lastPurchase.setDate(lastPurchase.getDate() - index * 8);
            const customerType = ["retail", "member", "vip", "agent"][index % 4];
            const segment = ["new", "returning", "vip", "inactive"][index % 4];
            return {
                id: 4000 + index,
                partner_id: [5000 + index, `Sample Customer ${index + 1}`],
                tier_id: [tier.id, tier.name],
                points: 120 + index * 60,
                coin_balance: 40 + index * 15,
                last_purchase_date: lastPurchase.toISOString().slice(0, 10),
                lifetime_spent: 1500 + index * 950,
                total_orders: 1 + index * 2,
                customer_type: customerType,
                segment,
            };
        });

        const interactions = Array.from({ length: count }, (_, index) => {
            const interactionDate = new Date(now);
            interactionDate.setDate(interactionDate.getDate() - index * 3);
            return {
                id: 6000 + index,
                partner_id: [customers[index % customers.length].partner_id[0], customers[index % customers.length].partner_id[1]],
                date: interactionDate.toISOString(),
                channel: ["call", "email", "chat", "social"][index % 4],
                user_id: [index + 1, owners[index % owners.length]],
                summary: `Follow up about proposal ${index + 1}.`,
                next_action_date: null,
                outcome: ["positive", "neutral", "negative", "positive"][index % 4],
            };
        });

        const recentOrders = Array.from({ length: count }, (_, index) => {
            const orderDate = new Date(now);
            orderDate.setDate(orderDate.getDate() - index * 5);
            return {
                key: `sale-${7000 + index}`,
                name: `SO0${7000 + index}`,
                partner: customers[index % customers.length].partner_id[1],
                amount: 320 + index * 90,
                date: orderDate.toISOString(),
                type: index % 2 === 0 ? "Sale" : "POS",
            };
        });

        const pointTxs = Array.from({ length: count }, (_, index) => ({
            id: 8000 + index,
            partner_id: customers[index % customers.length].partner_id,
            amount: 20 + index * 5,
            point_type: ["earn", "redeem", "adjust", "earn"][index % 4],
            create_date: new Date(now.getTime() - index * 3600 * 1000).toISOString(),
            balance_after: 200 + index * 15,
        }));

        const coinTxs = Array.from({ length: count }, (_, index) => ({
            id: 9000 + index,
            partner_id: customers[index % customers.length].partner_id,
            amount: 10 + index * 4,
            tx_type: ["earn", "spend", "adjust", "earn"][index % 4],
            create_date: new Date(now.getTime() - index * 5400 * 1000).toISOString(),
        }));

        const trackingEvents = Array.from({ length: count }, (_, index) => ({
            id: 10000 + index,
            event_time: new Date(now.getTime() - index * 7200 * 1000).toISOString(),
            event_type: ["product_click", "add_to_cart", "checkout", "wishlist"][index % 4],
            event_group: "interest",
            product_id: [11000 + index, `SKU-${index + 1}`],
            url: `/product/sku-${index + 1}`,
            interest_score: 60 + index * 5,
        }));

        const recentInvoices = Array.from({ length: count }, (_, index) => {
            const dueDate = new Date(now);
            dueDate.setDate(dueDate.getDate() + (index + 1) * 5);
            return {
                key: `invoice-${12000 + index}`,
                name: `INV/${now.getFullYear()}/${12000 + index}`,
                partner: customers[index % customers.length].partner_id[1],
                amount: 780 + index * 120,
                date: now.toISOString().slice(0, 10),
                dueDate: dueDate.toISOString().slice(0, 10),
                origin: index % 2 === 0 ? `SO0${7000 + index}` : `POS/${7000 + index}`,
                type: index % 2 === 0 ? "Sale" : "POS",
                status: ["paid", "posted", "in_payment", "not_paid"][index % 4],
            };
        });

        const totalAmount = recentInvoices.reduce((sum, invoice) => sum + (invoice.amount || 0), 0);
        const totalDue = recentInvoices.reduce((sum, invoice) => sum + (invoice.amount || 0), 0);
        const paidCount = recentInvoices.filter((invoice) => invoice.status === "paid").length;
        const overdueCount = recentInvoices.filter((invoice) => invoice.status === "not_paid").length;

        const templates = this.buildSampleEmailTemplates(count);

        return {
            kpis: {
                totalDeals,
                avgDeal,
                leadCount: leads.length,
                winRate,
            },
            topDeals,
            monthlySeries,
            ownerSeries,
            leadsByMedium,
            leadsByCampaign,
            leadsBySource,
            monthlyGoal: {
                value: monthTotal,
                target,
            },
            loyaltyPrograms,
            customers,
            tiers,
            interactions,
            recentOrders,
            pointTxs,
            coinTxs,
            trackingEvents,
            invoicing: {
                invoices: recentInvoices,
                recentInvoices,
                totalAmount,
                totalDue,
                paidCount,
                overdueCount,
            },
            emailMarketing: {
                templates,
            },
            nowLabel: now.toLocaleDateString("en-GB"),
        };
    }

    buildSampleEmailTemplates(count) {
        const fallback = this.getFallbackEmailTemplates();
        return fallback.slice(0, Math.max(count, 1));
    }

    async loadAll() {
        this.state.loading = true;
        try {
            const storedSample = this.getStoredSampleData();
            if (storedSample) {
                this.applySampleData(storedSample);
                return;
            }
            this.state.sampleData.enabled = false;
            this.state.sampleData.data = null;
            await Promise.all([
                this.loadCRMData(),
                this.loadLoyaltyData(),
                this.loadCustomerData(),
                this.loadInteractionData(),
                this.loadOrderData(),
                this.loadRewardTxData(),
                this.loadTrackingEvents(),
                this.loadInvoicingData(),
            ]);
        } finally {
            this.state.loading = false;
        }
    }

    async addSampleData() {
        const count = this.state.sampleCount || 4;
        const data = this.buildSampleData(count);
        this.storeSampleData(data);
        this.applySampleData(data);
        this.notification.add("Da them du lieu mau.", { type: "success" });
    }

    async clearSampleData() {
        this.clearStoredSampleData();
        this.state.sampleData.enabled = false;
        this.state.sampleData.data = null;
        await this.loadAll();
        this.notification.add("Da xoa du lieu mau.", { type: "success" });
    }

    async switchTab(tab) {
        this.state.currentTab = tab;
        if (tab === "email_marketing") {
            if (!this.state.emailMarketing.loaded) {
                await this.loadEmailMarketingData();
            }
        }
    }

    async loadCRMData() {
        if (this.state.sampleData.enabled) {
            return;
        }
        if (!(await this.modelExists("crm.lead"))) {
            return;
        }

        const leads = await this.orm.searchRead(
            "crm.lead",
            [],
            [
                "id",
                "name",
                "expected_revenue",
                "probability",
                "create_date",
                "user_id",
                "medium_id",
                "source_id",
                "campaign_id",
                "type",
            ],
            { limit: 2000, order: "create_date desc" }
        );

        const opportunities = leads.filter((lead) => lead.type === "opportunity");
        const totalDeals = opportunities.length;
        const totalRevenue = opportunities.reduce((sum, lead) => sum + (lead.expected_revenue || 0), 0);
        const avgDeal = totalDeals ? totalRevenue / totalDeals : 0;
        const winDeals = opportunities.filter((lead) => (lead.probability || 0) >= 90).length;
        const winRate = totalDeals ? Math.round((winDeals / totalDeals) * 100) : 0;

        this.state.kpis.totalDeals = totalDeals;
        this.state.kpis.avgDeal = avgDeal;
        this.state.kpis.leadCount = leads.length;
        this.state.kpis.winRate = winRate;

        this.state.topDeals = opportunities
            .slice()
            .sort((a, b) => (b.expected_revenue || 0) - (a.expected_revenue || 0))
            .slice(0, 10);

        this.state.monthlySeries = this.buildMonthlySeries(opportunities);
        this.state.ownerSeries = this.buildOwnerSeries(leads);
        this.state.leadsByMedium = this.buildDistribution(leads, "medium_id");
        this.state.leadsByCampaign = this.buildDistribution(leads, "campaign_id");
        this.state.leadsBySource = this.buildDistribution(leads, "source_id");

        const monthTotal = this.getCurrentMonthTotal(opportunities);
        const target = Math.max(monthTotal * 1.2, 100000);
        this.state.monthlyGoal.value = monthTotal;
        this.state.monthlyGoal.target = target;
    }

    async loadLoyaltyData() {
        if (this.state.sampleData.enabled) {
            return;
        }
        if (!(await this.modelExists("loyalty.program"))) {
            return;
        }

        const programs = await this.orm.searchRead(
            "loyalty.program",
            [],
            [
                "id",
                "name",
                "program_type",
                "active",
                "date_from",
                "date_to",
                "rule_ids",
                "reward_ids",
            ],
            { order: "write_date desc" }
        );

        const ruleIds = programs.flatMap((program) => program.rule_ids || []);
        const rewardIds = programs.flatMap((program) => program.reward_ids || []);
        const [rulesByProgram, rewardsByProgram] = await Promise.all([
            this.loadLoyaltyRules(ruleIds),
            this.loadLoyaltyRewards(rewardIds),
        ]);

        this.state.loyaltyPrograms = programs.map((program) => ({
            ...program,
            rules: rulesByProgram.get(program.id) || [],
            rewards: rewardsByProgram.get(program.id) || [],
        }));
    }

    async loadLoyaltyRules(ruleIds) {
        const rulesByProgram = new Map();
        if (!ruleIds.length || !(await this.modelExists("loyalty.rule"))) {
            return rulesByProgram;
        }

        const fieldInfo = await this.orm.call("loyalty.rule", "fields_get", [], {
            attributes: ["type"],
        });
        const candidateFields = [
            "display_name",
            "program_id",
            "minimum_amount",
            "minimum_qty",
            "rule_type",
            "reward_point_amount",
        ];
        const fields = ["id", ...candidateFields.filter((field) => fieldInfo[field])];

        if (!fields.includes("program_id")) {
            return rulesByProgram;
        }

        const rules = await this.orm.searchRead(
            "loyalty.rule",
            [["id", "in", Array.from(new Set(ruleIds))]],
            fields
        );

        for (const rule of rules) {
            const programId = rule.program_id ? rule.program_id[0] : null;
            if (!programId) {
                continue;
            }
            if (!rulesByProgram.has(programId)) {
                rulesByProgram.set(programId, []);
            }
            rulesByProgram.get(programId).push(rule);
        }

        return rulesByProgram;
    }

    async loadLoyaltyRewards(rewardIds) {
        const rewardsByProgram = new Map();
        if (!rewardIds.length || !(await this.modelExists("loyalty.reward"))) {
            return rewardsByProgram;
        }

        const fieldInfo = await this.orm.call("loyalty.reward", "fields_get", [], {
            attributes: ["type"],
        });
        const candidateFields = [
            "display_name",
            "program_id",
            "reward_type",
            "discount",
            "discount_mode",
            "discount_apply_on",
            "gift_product_id",
            "free_shipping",
        ];
        const fields = ["id", ...candidateFields.filter((field) => fieldInfo[field])];

        if (!fields.includes("program_id")) {
            return rewardsByProgram;
        }

        const rewards = await this.orm.searchRead(
            "loyalty.reward",
            [["id", "in", Array.from(new Set(rewardIds))]],
            fields
        );

        for (const reward of rewards) {
            const programId = reward.program_id ? reward.program_id[0] : null;
            if (!programId) {
                continue;
            }
            if (!rewardsByProgram.has(programId)) {
                rewardsByProgram.set(programId, []);
            }
            rewardsByProgram.get(programId).push(reward);
        }

        return rewardsByProgram;
    }

    async loadCustomerData() {
        if (this.state.sampleData.enabled) {
            return;
        }
        if (!(await this.modelExists("care.customer.profile")) || !(await this.modelExists("res.partner"))) {
            return;
        }

        const [profiles, tiers] = await Promise.all([
            this.orm.searchRead(
                "care.customer.profile",
                [],
                [
                    "id",
                    "partner_id",
                    "tier_id",
                    "points",
                    "coin_balance",
                    "last_purchase_date",
                    "lifetime_spent",
                ],
                { order: "points desc" }
            ),
            this.orm.searchRead(
                "care.customer.tier",
                [["active", "=", true]],
                ["id", "name", "code", "min_points", "min_spend"],
                { order: "min_spend asc, sequence asc" }
            ),
        ]);

        const profilePartnerIds = profiles
            .map((profile) => (profile.partner_id ? profile.partner_id[0] : false))
            .filter(Boolean);

        const partners = await this.orm.searchRead(
            "res.partner",
            ["|", ["customer_rank", ">", 0], ["id", "in", profilePartnerIds]],
            [
                "id",
                "name",
                "care_total_orders",
                "care_customer_type",
                "care_segment",
                "care_tier_id",
                "care_total_spent",
            ],
            { order: "care_total_spent desc, write_date desc", limit: 300 }
        );

        const partnerIds = partners.map((partner) => partner.id).filter(Boolean);
        const partnerOrderStats = await this.loadPaidOrderStats(partnerIds);

        this.setCustomerStateFromProfiles(profiles, tiers, partners, partnerOrderStats);
    }

    async loadPaidOrderStats(partnerIds) {
        const statsByPartner = new Map();
        if (!partnerIds.length) {
            return statsByPartner;
        }

        const [hasSaleOrder, hasPosOrder] = await Promise.all([
            this.modelExists("sale.order"),
            this.modelExists("pos.order"),
        ]);

        if (!hasSaleOrder && !hasPosOrder) {
            return statsByPartner;
        }

        const [saleGroups, posGroups] = await Promise.all([
            hasSaleOrder
                ? this.orm.call(
                      "sale.order",
                      "read_group",
                      [
                          [["partner_id", "in", partnerIds], ["state", "in", ["sale", "done"]]],
                          ["partner_id", "id:count", "amount_total:sum"],
                          ["partner_id"],
                      ],
                      { lazy: false }
                  )
                : [],
            hasPosOrder
                ? this.orm.call(
                      "pos.order",
                      "read_group",
                      [
                          [["partner_id", "in", partnerIds], ["state", "in", ["paid", "done", "invoiced"]]],
                          ["partner_id", "id:count", "amount_total:sum"],
                          ["partner_id"],
                      ],
                      { lazy: false }
                  )
                : [],
        ]);

        for (const item of [...saleGroups, ...posGroups]) {
            const partnerField = item.partner_id;
            if (!partnerField || !partnerField[0]) {
                continue;
            }
            const partnerId = partnerField[0];
            const existing = statsByPartner.get(partnerId) || { orders: 0, revenue: 0 };
            const countValue = item.partner_id_count ?? item.id_count ?? item.__count ?? 0;
            existing.orders += Number(countValue || 0);
            existing.revenue += Number(item.amount_total || 0);
            statsByPartner.set(partnerId, existing);
        }

        return statsByPartner;
    }

    setCustomerStateFromProfiles(profiles, tiers, partners = [], partnerOrderStats = new Map()) {
        const summary = {
            total: profiles.length,
            pointsTotal: profiles.reduce((sum, profile) => sum + (profile.points || 0), 0),
            coinsTotal: profiles.reduce((sum, profile) => sum + (profile.coin_balance || 0), 0),
            tierCounts: {},
        };

        for (const profile of profiles) {
            const tierName = profile.tier_id ? profile.tier_id[1] : "Unassigned";
            summary.tierCounts[tierName] = (summary.tierCounts[tierName] || 0) + 1;
        }

        const tierLabels = tiers.map((tier) => tier.name || `Tier ${tier.id}`);
        const revenueByTier = new Map();
        for (const label of tierLabels) {
            revenueByTier.set(label, 0);
        }
        const extraSegments = new Map();
        for (const profile of profiles) {
            const tierLabel = profile.tier_id ? profile.tier_id[1] : "Unassigned";
            const amount = profile.lifetime_spent || 0;
            if (revenueByTier.has(tierLabel)) {
                revenueByTier.set(tierLabel, revenueByTier.get(tierLabel) + amount);
            } else {
                extraSegments.set(tierLabel, (extraSegments.get(tierLabel) || 0) + amount);
            }
        }

        this.state.customers = profiles;
        this.state.tiers = tiers;
        this.state.customerSummary = summary;
        const directoryFromPartners = (partners || []).map((partner) => {
            const paidStats = partnerOrderStats.get(partner.id) || { orders: 0, revenue: 0 };
            return {
                partnerId: partner.id,
                profileId: null,
                name: partner.name || "-",
                purchaseCount: paidStats.orders,
                tier: partner.care_tier_id ? partner.care_tier_id[1] : "Unassigned",
                customerType: partner.care_customer_type || "retail",
                segment: partner.care_segment || "new",
                revenue: paidStats.revenue,
            };
        });
        const directoryFromProfiles = profiles.map((profile) => {
            const partnerId = profile.partner_id ? profile.partner_id[0] : null;
            const paidStats = partnerOrderStats.get(partnerId) || { orders: 0, revenue: 0 };
            return {
                partnerId,
                profileId: profile.id,
                name: profile.partner_id ? profile.partner_id[1] : "-",
                purchaseCount: paidStats.orders,
                tier: profile.tier_id ? profile.tier_id[1] : "Unassigned",
                customerType: profile.customer_type || "retail",
                segment: profile.segment || "new",
                revenue: paidStats.revenue || profile.lifetime_spent || 0,
            };
        });
        this.state.customerDirectory = (directoryFromPartners.length ? directoryFromPartners : directoryFromProfiles)
            .slice()
            .sort((a, b) => {
                if ((b.purchaseCount || 0) !== (a.purchaseCount || 0)) {
                    return (b.purchaseCount || 0) - (a.purchaseCount || 0);
                }
                return (b.revenue || 0) - (a.revenue || 0);
            })
            .slice(0, 60);
        const typeCount = new Map();
        for (const customer of this.state.customerDirectory) {
            const typeLabel = this.getCustomerTypeLabel(customer.customerType);
            typeCount.set(typeLabel, (typeCount.get(typeLabel) || 0) + 1);
        }
        const totalCustomers = this.state.customerDirectory.length || 1;
        this.state.customerTypeSeries = Array.from(typeCount.entries())
            .map(([label, value]) => ({
                label,
                value,
                percent: Math.round((value / totalCustomers) * 100),
            }))
            .sort((a, b) => b.value - a.value);
        this.state.customerPurchaseSeries = this.state.customerDirectory
            .slice(0, 8)
            .map((customer) => ({
                label: customer.name,
                value: customer.purchaseCount || 0,
            }));
        this.state.topCustomers = profiles
            .slice()
            .sort((a, b) => (b.lifetime_spent || 0) - (a.lifetime_spent || 0))
            .slice(0, 8)
            .map((profile) => ({
                id: profile.id,
                name: profile.partner_id ? profile.partner_id[1] : "-",
                tier: profile.tier_id ? profile.tier_id[1] : "Unassigned",
                points: profile.points || 0,
                revenue: profile.lifetime_spent || 0,
            }));
        const orderedSegments = tierLabels.map((label) => ({
            label,
            value: revenueByTier.get(label) || 0,
        }));
        for (const [label, value] of extraSegments) {
            orderedSegments.push({
                label,
                value,
            });
        }
        this.state.segmentRevenue = orderedSegments;
    }

    async loadInteractionData() {
        if (this.state.sampleData.enabled) {
            return;
        }
        if (!(await this.modelExists("care.customer.interaction"))) {
            return;
        }

        this.state.interactions = await this.orm.searchRead(
            "care.customer.interaction",
            [],
            [
                "id",
                "partner_id",
                "date",
                "channel",
                "user_id",
                "summary",
                "next_action_date",
                "outcome",
            ],
            { order: "date desc", limit: 30 }
        );
    }


    async loadOrderData() {
        if (this.state.sampleData.enabled) {
            return;
        }
        const [saleModel, posModel] = await Promise.all([
            this.modelExists("sale.order"),
            this.modelExists("pos.order"),
        ]);
        const [saleOrders, posOrders] = await Promise.all([
            saleModel
                ? this.orm.searchRead(
                      "sale.order",
                      [["state", "in", ["sale", "done"]]],
                      ["id", "name", "partner_id", "amount_total", "date_order"],
                      { order: "date_order desc", limit: 10 }
                  )
                : [],
            posModel
                ? this.orm.searchRead(
                      "pos.order",
                      [["state", "in", ["paid", "done", "invoiced"]]],
                      ["id", "name", "partner_id", "amount_total", "date_order"],
                      { order: "date_order desc", limit: 10 }
                  )
                : [],
        ]);

        const merged = [];
        for (const order of saleOrders) {
            merged.push({
                key: `sale-${order.id}`,
                name: order.name,
                partner: order.partner_id ? order.partner_id[1] : "-",
                amount: order.amount_total || 0,
                date: order.date_order,
                type: "Sale",
            });
        }
        for (const order of posOrders) {
            merged.push({
                key: `pos-${order.id}`,
                name: order.name,
                partner: order.partner_id ? order.partner_id[1] : "-",
                amount: order.amount_total || 0,
                date: order.date_order,
                type: "POS",
            });
        }

        merged.sort((a, b) => new Date(b.date || 0) - new Date(a.date || 0));
        this.state.recentOrders = merged.slice(0, 12);
    }

    async loadRewardTxData() {
        if (this.state.sampleData.enabled) {
            return;
        }
        const [pointModel, coinModel] = await Promise.all([
            this.modelExists("loyalty.point"),
            this.modelExists("care.customer.coin.tx"),
        ]);
        const [pointTxs, coinTxs] = await Promise.all([
            pointModel
                ? this.orm.searchRead(
                      "loyalty.point",
                      [],
                      ["id", "partner_id", "amount", "point_type", "create_date", "balance_after"],
                      { order: "create_date desc", limit: 12 }
                  )
                : [],
            coinModel
                ? this.orm.searchRead(
                      "care.customer.coin.tx",
                      [],
                      ["id", "partner_id", "amount", "tx_type", "create_date"],
                      { order: "create_date desc", limit: 12 }
                  )
                : [],
        ]);

        this.state.pointTxs = pointTxs;
        this.state.coinTxs = coinTxs;
    }

    async loadTrackingEvents() {
        if (this.state.sampleData.enabled) {
            return;
        }
        if (!(await this.modelExists("care.customer.event"))) {
            return;
        }

        this.state.trackingEvents = await this.orm.searchRead(
            "care.customer.event",
            [],
            ["id", "event_time", "event_type", "event_group", "product_id", "url", "interest_score"],
            { order: "event_time desc", limit: 20 }
        );
    }

    async loadInvoicingData() {
        if (this.state.sampleData.enabled) {
            return;
        }
        const model = "account.move";
        const exists = await this.modelExists(model);
        this.state.invoicing.available = exists;
        if (!exists) {
            this.state.invoicing.invoices = [];
            this.state.invoicing.totalAmount = 0;
            this.state.invoicing.totalDue = 0;
            this.state.invoicing.paidCount = 0;
            this.state.invoicing.overdueCount = 0;
            return;
        }

        const invoices = await this.orm.searchRead(
            model,
            [["move_type", "=", "out_invoice"], ["state", "!=", "cancel"]],
            [
                "id",
                "name",
                "partner_id",
                "amount_total",
                "amount_residual",
                "invoice_date",
                "invoice_date_due",
                "invoice_origin",
                "state",
                "payment_state",
            ],
            { order: "invoice_date desc", limit: 20 }
        );

        const now = new Date();
        let totalAmount = 0;
        let totalDue = 0;
        let paidCount = 0;
        let overdueCount = 0;
        const recentInvoices = [];
        for (const invoice of invoices) {
            totalAmount += invoice.amount_total || 0;
            totalDue += invoice.amount_residual || 0;
            const paymentState = invoice.payment_state || invoice.state;
            if (paymentState === "paid") {
                paidCount += 1;
            }
            const dueDate = invoice.invoice_date_due ? new Date(invoice.invoice_date_due) : null;
            if (dueDate && dueDate < now && !["paid", "reversed"].includes(paymentState)) {
                overdueCount += 1;
            }
            const origin = invoice.invoice_origin || "";
            const originUpper = origin.toUpperCase();
            let type = "-";
            if (originUpper.startsWith("POS/") || originUpper.includes(" POS")) {
                type = "POS";
            } else if (originUpper.startsWith("SO")) {
                type = "Sale";
            }
            recentInvoices.push({
                key: `invoice-${invoice.id}`,
                name: invoice.name,
                partner: invoice.partner_id ? invoice.partner_id[1] : "-",
                amount: invoice.amount_total || 0,
                date: invoice.invoice_date || invoice.invoice_date_due,
                dueDate: invoice.invoice_date_due,
                origin,
                type,
                status: paymentState,
            });
        }

        this.state.invoicing.invoices = invoices;
        this.state.invoicing.recentInvoices = recentInvoices;
        this.state.invoicing.totalAmount = totalAmount;
        this.state.invoicing.totalDue = totalDue;
        this.state.invoicing.paidCount = paidCount;
        this.state.invoicing.overdueCount = overdueCount;
    }

    async loadEmailMarketingData() {
        if (this.state.sampleData.enabled) {
            return;
        }
        this.state.emailMarketing.loading = true;
        try {
            const templates = await this.fetchEmailTemplates();
            this.applyEmailMarketingTemplates(templates);
        } finally {
            this.state.emailMarketing.loading = false;
        }
    }

    applyEmailMarketingTemplates(templates) {
        const tags = this.getEmailTemplateTags(templates);
        const stats = this.getEmailTemplateStats(templates);
        this.state.emailMarketing.templates = templates;
        this.state.emailMarketing.tags = ["all", ...tags];
        this.state.emailMarketing.stats = stats;
        this.state.emailMarketing.selectedTag = "all";
        this.state.emailMarketing.query = "";
        this.state.emailMarketing.loaded = true;
        this.applyEmailTemplateFilter();
        if (!this.state.emailMarketing.selectedId && this.state.emailMarketing.filtered.length) {
            this.state.emailMarketing.selectedId = this.state.emailMarketing.filtered[0].id;
        }
    }

    async fetchEmailTemplates() {
        if (!(await this.modelExists("mailing.mailing"))) {
            return this.getFallbackEmailTemplates();
        }
        const fields = [
            "id",
            "name",
            "subject",
            "body_html",
            "campaign_id",
            "user_id",
            "mailing_type",
            "create_date",
            "write_date",
            "state",
            "care_is_template",
            "care_template_category",
        ];
        const records = await this.orm.searchRead(
            "mailing.mailing",
            [["care_is_template", "=", true]],
            fields,
            {
            order: "write_date desc",
            limit: 120,
            }
        );
        if (!records.length) {
            return this.getFallbackEmailTemplates();
        }
        return records.map((record, index) => this.normalizeEmailTemplate(record, index));
    }

    normalizeEmailTemplate(record, index) {
        const themeList = ["teal", "sunset", "royal", "mint", "coral", "ink"];
        const subject = record.subject || record.name || "Untitled";
        const preview = this.stripHtml(record.body_html || "").slice(0, 140) || subject;
        const tags = this.buildEmailTemplateTags(record, subject);
        return {
            id: record.id,
            name: record.name || "Untitled",
            subject,
            preview,
            tags,
            campaign: record.campaign_id ? record.campaign_id[1] : "-",
            author: record.user_id ? record.user_id[1] : "-",
            mailingType: record.mailing_type || "email",
            state: record.state || "draft",
            createDate: record.create_date || null,
            writeDate: record.write_date || null,
            theme: themeList[index % themeList.length],
        };
    }

    stripHtml(html) {
        return (html || "").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
    }

    buildEmailTemplateTags(record, subject) {
        const tags = [];
        if (record.care_template_category) {
            tags.push(record.care_template_category);
            return tags;
        }
        const subjectText = (subject || "").toLowerCase();
        if (record.mailing_type === "sms") {
            tags.push("sms");
        }
        if (subjectText.includes("sale") || subjectText.includes("discount") || subjectText.includes("offer")) {
            tags.push("promotion");
        }
        if (subjectText.includes("welcome") || subjectText.includes("hello")) {
            tags.push("welcome");
        }
        if (subjectText.includes("event") || subjectText.includes("webinar")) {
            tags.push("event");
        }
        if (subjectText.includes("update") || subjectText.includes("news")) {
            tags.push("newsletter");
        }
        if (!tags.length) {
            tags.push("general");
        }
        return tags;
    }

    getEmailTemplateTags(templates) {
        const tagSet = new Set();
        for (const template of templates) {
            (template.tags || []).forEach((tag) => tagSet.add(tag));
        }
        return Array.from(tagSet);
    }

    getEmailTemplateStats(templates) {
        const now = new Date();
        let recent = 0;
        let withCampaign = 0;
        let lastUpdated = null;
        for (const template of templates) {
            const writeDate = template.writeDate || template.createDate;
            if (template.campaign && template.campaign !== "-") {
                withCampaign += 1;
            }
            if (writeDate) {
                const dt = new Date(writeDate);
                if (!Number.isNaN(dt.getTime())) {
                    if (!lastUpdated || dt > lastUpdated) {
                        lastUpdated = dt;
                    }
                    const days = (now - dt) / 86400000;
                    if (days <= 30) {
                        recent += 1;
                    }
                }
            }
        }
        return {
            total: templates.length,
            recent,
            withCampaign,
            lastUpdated: lastUpdated ? this.formatDate(lastUpdated.toISOString().slice(0, 10)) : "-",
        };
    }

    applyEmailTemplateFilter() {
        const query = (this.state.emailMarketing.query || "").toLowerCase().trim();
        const tag = this.state.emailMarketing.selectedTag || "all";
        const filtered = this.state.emailMarketing.templates.filter((template) => {
            const matchTag = tag === "all" || (template.tags || []).includes(tag);
            if (!matchTag) {
                return false;
            }
            if (!query) {
                return true;
            }
            const haystack = `${template.name || ""} ${template.subject || ""} ${template.preview || ""}`
                .toLowerCase();
            return haystack.includes(query);
        });
        this.state.emailMarketing.filtered = filtered;
        if (
            this.state.emailMarketing.selectedId &&
            !filtered.some((template) => template.id === this.state.emailMarketing.selectedId)
        ) {
            this.state.emailMarketing.selectedId = filtered.length ? filtered[0].id : null;
        }
    }

    onEmailSearchInput(ev) {
        this.state.emailMarketing.query = ev.target.value || "";
        this.applyEmailTemplateFilter();
    }

    onEmailTagChange(ev) {
        this.state.emailMarketing.selectedTag = ev.target.value || "all";
        this.applyEmailTemplateFilter();
    }

    selectEmailTemplate(templateId) {
        this.state.emailMarketing.selectedId = templateId;
    }

    // Generic row selection used for single-click visual feedback
    selectRow(type, id) {
        this.state.selectedRow = { type, id };
    }

    async useSelectedEmailTemplate() {
        const templateId = this.state.emailMarketing.selectedId;
        if (!templateId) {
            return;
        }
        const action = await this.orm.call("mailing.mailing", "action_care_use_template", [templateId]);
        if (action) {
            this.action.doAction(action);
        }
    }

    getSelectedEmailTemplate() {
        const id = this.state.emailMarketing.selectedId;
        return this.state.emailMarketing.templates.find((template) => template.id === id) || null;
    }

    getFallbackEmailTemplates() {
        return [
            {
                id: 100001,
                name: "Blank template",
                subject: "Start from scratch",
                preview: "Build a new campaign with your own layout and branding.",
                tags: ["general"],
                campaign: "-",
                author: "Marketing",
                mailingType: "mail",
                state: "draft",
                createDate: null,
                writeDate: null,
                theme: "teal",
            },
            {
                id: 100002,
                name: "Productivity issue",
                subject: "The productivity issue",
                preview: "Guide your audience with a story-driven product update and CTA.",
                tags: ["newsletter"],
                campaign: "Quarterly Digest",
                author: "Marketing",
                mailingType: "mail",
                state: "ready",
                createDate: null,
                writeDate: null,
                theme: "sunset",
            },
            {
                id: 100003,
                name: "Signal digest",
                subject: "All the signals you need",
                preview: "A multi-section digest layout with bold hero and feature blocks.",
                tags: ["newsletter"],
                campaign: "Monthly Signals",
                author: "Marketing",
                mailingType: "mail",
                state: "draft",
                createDate: null,
                writeDate: null,
                theme: "royal",
            },
            {
                id: 100004,
                name: "Feedback request",
                subject: "We would love your feedback",
                preview: "Ask for reviews with ratings and a clean, centered CTA block.",
                tags: ["event", "general"],
                campaign: "Customer Love",
                author: "Marketing",
                mailingType: "mail",
                state: "draft",
                createDate: null,
                writeDate: null,
                theme: "mint",
            },
            {
                id: 100005,
                name: "Anniversary",
                subject: "Happy one year anniversary",
                preview: "Celebrate milestones with short copy and a rewards highlight.",
                tags: ["promotion"],
                campaign: "Retention",
                author: "Marketing",
                mailingType: "mail",
                state: "ready",
                createDate: null,
                writeDate: null,
                theme: "coral",
            },
        ];
    }

    onTrackingEmailInput(ev) {
        this.state.trackingEmail = ev.target.value || "";
    }

    onTrackingJsonInput(ev) {
        this.state.trackingJson = ev.target.value || "";
    }

    async sendTrackingJson() {
        let payload;
        try {
            payload = JSON.parse(this.state.trackingJson || "{}");
        } catch (error) {
            this.notification.add("Invalid JSON payload.", { type: "danger" });
            return;
        }

        const payloads = Array.isArray(payload) ? payload : [payload];
        if (!payloads.length) {
            this.notification.add("Empty payload.", { type: "warning" });
            return;
        }

        if (!(await this.modelExists("care.customer.event"))) {
            this.notification.add("Tracking model is not available.", { type: "danger" });
            return;
        }

        for (const item of payloads) {
            if (!item || typeof item !== "object") {
                this.notification.add("Each payload item must be an object.", { type: "danger" });
                return;
            }
            if (this.state.trackingEmail && !item.email) {
                item.email = this.state.trackingEmail;
            }
            await this.orm.call("care.customer.event", "create_from_payload", [item]);
        }

        this.notification.add("Tracking event saved.", { type: "success" });
        await this.loadTrackingEvents();
    }

    getCustomerTypeLabel(customerType) {
        const labels = {
            retail: "Retail",
            member: "Member",
            vip: "VIP",
            agent: "Agent",
        };
        return labels[customerType] || customerType || "Unknown";
    }

    getCustomerSegmentLabel(segment) {
        const labels = {
            new: "New",
            returning: "Returning",
            vip: "VIP",
            inactive: "Inactive",
        };
        return labels[segment] || segment || "Unknown";
    }

    getProgramTypeLabel(programType) {
        const labels = {
            loyalty: "Loyalty",
            ewallet: "E-Wallet",
            promotion: "Promotion",
            promo_code: "Promo Code",
            buy_x_get_y: "Buy X Get Y",
            next_order_coupons: "Next Order Coupon",
            gift_card: "Gift Card",
            coupons: "Coupons",
        };
        return labels[programType] || programType || "Unknown";
    }

    getPointTypeLabel(pointType) {
        const labels = {
            earn: "Earn",
            redeem: "Redeem",
            adjust: "Adjust",
            expire: "Expire",
        };
        return labels[pointType] || pointType || "Unknown";
    }

    getCoinTypeLabel(txType) {
        const labels = {
            earn: "Earn",
            spend: "Spend",
            adjust: "Adjust",
        };
        return labels[txType] || txType || "Unknown";
    }

    async getNativeLoyaltyAction(xmlId) {
        try {
            return await this.orm.call("ir.actions.actions", "_for_xml_id", [xmlId]);
        } catch {
            return null;
        }
    }

    async openLoyaltyPrograms() {
        const action = await this.getNativeLoyaltyAction("loyalty.loyalty_program_discount_loyalty_action");
        if (action) {
            return this.action.doAction(action);
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Loyalty & Discounts",
            res_model: "loyalty.program",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    async openCreateLoyaltyProgram() {
        const action = await this.getNativeLoyaltyAction("loyalty.loyalty_program_discount_loyalty_action");
        if (action) {
            const formViews = (action.views || []).filter((view) => view && view[1] === "form");
            return this.action.doAction({
                ...action,
                view_mode: "form",
                views: formViews.length ? formViews : action.views,
                res_id: false,
                target: "current",
            });
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Create Program",
            res_model: "loyalty.program",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    getProgramStatus(program) {
        if (!program.active) {
            return "Inactive";
        }
        const today = new Date();
        const start = program.date_from ? new Date(program.date_from) : null;
        const end = program.date_to ? new Date(program.date_to) : null;
        if (start && today < start) {
            return "Upcoming";
        }
        if (end && today > end) {
            return "Ended";
        }
        return "Running";
    }

    formatRuleSummary(rule) {
        const parts = [];
        if (rule.minimum_amount !== undefined && rule.minimum_amount !== null) {
            parts.push(`Min $${this.formatCurrency(rule.minimum_amount)}`);
        }
        if (rule.minimum_qty !== undefined && rule.minimum_qty !== null) {
            parts.push(`Min qty ${rule.minimum_qty}`);
        }
        if (rule.rule_type) {
            parts.push(`Type ${rule.rule_type}`);
        }
        if (rule.reward_point_amount !== undefined && rule.reward_point_amount !== null) {
            parts.push(`Points ${rule.reward_point_amount}`);
        }
        return parts.length ? parts.join(" | ") : rule.display_name || "Rule";
    }

    formatRewardSummary(reward) {
        const parts = [];
        if (reward.reward_type) {
            parts.push(`${reward.reward_type}`);
        }
        if (reward.discount !== undefined && reward.discount !== null) {
            parts.push(`Discount ${reward.discount}`);
        }
        if (reward.discount_mode) {
            parts.push(`${reward.discount_mode}`);
        }
        if (reward.discount_apply_on) {
            parts.push(`${reward.discount_apply_on}`);
        }
        if (reward.free_shipping) {
            parts.push("Free shipping");
        }
        if (reward.gift_product_id) {
            parts.push(`Gift ${reward.gift_product_id[1]}`);
        }
        return parts.length ? parts.join(" | ") : reward.display_name || "Reward";
    }

    openInteraction(interactionId) {
        if (this.state.sampleData.enabled) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Customer Interaction",
            res_model: "care.customer.interaction",
            res_id: interactionId,
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openCreateInteraction() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "New Interaction",
            res_model: "care.customer.interaction",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    // Generic opener for a model record
    openRecord(resModel, resId) {
        if (this.state.sampleData.enabled) {
            return;
        }
        if (!resModel || !resId) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: resModel,
            res_model: resModel,
            res_id: resId,
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openOrderFromKey(orderKey) {
        if (this.state.sampleData.enabled) {
            return;
        }
        if (!orderKey) {
            return;
        }
        const parts = String(orderKey).split('-');
        if (parts.length < 2) {
            return;
        }
        const modelPrefix = parts[0];
        const id = parseInt(parts[1], 10);
        if (!id) {
            return;
        }
        if (modelPrefix === 'sale') {
            this.openRecord('sale.order', id);
        } else if (modelPrefix === 'pos') {
            this.openRecord('pos.order', id);
        }
    }

    openPointTx(id) {
        this.openRecord('loyalty.point', id);
    }

    openCoinTx(id) {
        this.openRecord('care.customer.coin.tx', id);
    }

    openLoyaltyProgram(id) {
        this.openRecord('loyalty.program', id);
    }

    openMailingTemplate(id) {
        this.openRecord('mailing.mailing', id);
    }

    openCustomerProfile(id) {
        this.openRecord('care.customer.profile', id);
    }

    openPartner(id) {
        this.openRecord('res.partner', id);
    }

    openDeal(id) {
        this.openRecord('crm.lead', id);
    }

    openTrackingEvent(id) {
        this.openRecord('care.customer.event', id);
    }

    openInvoice(id) {
        this.openRecord('account.move', id);
    }

    openInvoiceFromKey(invoiceKey) {
        if (!invoiceKey) {
            return;
        }
        const parts = String(invoiceKey).split('-');
        if (parts.length < 2) {
            return;
        }
        const id = parseInt(parts[1], 10);
        if (!id) {
            return;
        }
        this.openInvoice(id);
    }

    async setInteractionOutcome(interactionId, outcome) {
        if (this.state.sampleData.enabled) {
            return;
        }
        await this.orm.write("care.customer.interaction", [interactionId], {
            outcome,
        });
        await this.loadInteractionData();
    }

    getOutcomeButtonClass(baseClass, currentOutcome, expectedOutcome) {
        return `${baseClass}${currentOutcome === expectedOutcome ? " ccd_outcome_selected" : ""}`;
    }

    buildMonthlySeries(opportunities) {
        const now = new Date();
        const months = [];
        for (let i = 11; i >= 0; i -= 1) {
            const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
            months.push({
                key: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`,
                label: d.toLocaleDateString("en-GB", { month: "short" }),
                value: 0,
            });
        }

        for (const lead of opportunities) {
            if (!lead.create_date) {
                continue;
            }
            const date = new Date(lead.create_date);
            const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
            const bucket = months.find((m) => m.key === key);
            if (bucket) {
                bucket.value += lead.expected_revenue || 0;
            }
        }

        return months;
    }

    buildOwnerSeries(leads) {
        const counts = new Map();
        for (const lead of leads) {
            const owner = lead.user_id ? lead.user_id[1] : "Unassigned";
            counts.set(owner, (counts.get(owner) || 0) + 1);
        }

        return Array.from(counts.entries())
            .map(([label, value]) => ({ label, value }))
            .sort((a, b) => b.value - a.value)
            .slice(0, 6);
    }

    buildDistribution(leads, fieldName) {
        const counts = new Map();
        for (const lead of leads) {
            const field = lead[fieldName];
            const label = field ? field[1] : "Other";
            counts.set(label, (counts.get(label) || 0) + 1);
        }

        const total = Array.from(counts.values()).reduce((sum, value) => sum + value, 0) || 1;

        return Array.from(counts.entries())
            .map(([label, value]) => ({
                label,
                value,
                percent: Math.round((value / total) * 100),
            }))
            .sort((a, b) => b.value - a.value)
            .slice(0, 6);
    }

    getCurrentMonthTotal(opportunities) {
        const now = new Date();
        return opportunities.reduce((sum, lead) => {
            if (!lead.create_date) {
                return sum;
            }
            const date = new Date(lead.create_date);
            if (date.getFullYear() === now.getFullYear() && date.getMonth() === now.getMonth()) {
                return sum + (lead.expected_revenue || 0);
            }
            return sum;
        }, 0);
    }

    formatCurrency(value) {
        const number = Math.round(value || 0);
        return number.toLocaleString("en-US");
    }

    getLinePath(series) {
        const width = 600;
        const height = 160;
        const maxValue = Math.max(...series.map((item) => item.value), 1);
        return series
            .map((item, index) => {
                const x = (index / (series.length - 1)) * width;
                const y = height - (item.value / maxValue) * height;
                return `${index === 0 ? "M" : "L"} ${x} ${y}`;
            })
            .join(" ");
    }

    getBarHeight(value, maxValue) {
        if (!maxValue) {
            return 0;
        }
        return Math.round((value / maxValue) * 100);
    }

    getBarWidth(value, maxValue) {
        if (!maxValue) {
            return 0;
        }
        return Math.round((value / maxValue) * 100);
    }

    getSeriesColor(index, colors) {
        if (!colors || !colors.length) {
            return "#5a4dff";
        }
        return colors[index % colors.length];
    }

    getGaugeStyle() {
        const value = this.state.monthlyGoal.value;
        const target = this.state.monthlyGoal.target || 1;
        const percent = Math.min(Math.round((value / target) * 100), 100);
        return `background: conic-gradient(var(--ccd-accent) 0% ${percent}%, #e9eef5 ${percent}% 100%);`;
    }

    getDonutStyle(series, colors) {
        let offset = 0;
        const stops = series.map((item, index) => {
            const color = colors[index % colors.length];
            const next = offset + item.percent;
            const segment = `${color} ${offset}% ${next}%`;
            offset = next;
            return segment;
        });
        const background = stops.length ? stops.join(", ") : "#e9eef5 0% 100%";
        return `background: conic-gradient(${background});`;
    }

    getTierBadgeClass(tierName) {
        const key = (tierName || "").toLowerCase();
        if (key.includes("diamond")) {
            return "ccd_tier_diamond";
        }
        if (key.includes("platinum")) {
            return "ccd_tier_platinum";
        }
        if (key.includes("gold")) {
            return "ccd_tier_gold";
        }
        if (key.includes("silver")) {
            return "ccd_tier_silver";
        }
        if (key.includes("bronze")) {
            return "ccd_tier_bronze";
        }
        if (key.includes("vip")) {
            return "ccd_tier_vip";
        }
        return "ccd_tier_default";
    }

    openCustomerList() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Customer Profiles",
            res_model: "care.customer.profile",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openPartnerList() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Customers",
            res_model: "res.partner",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: [["customer_rank", ">", 0]],
            target: "current",
        });
    }

    openCreateCustomer() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Create Customer Profile",
            res_model: "care.customer.profile",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openTierList() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Customer Tiers",
            res_model: "care.customer.tier",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openPointTxList() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Loyalty Point Ledger",
            res_model: "loyalty.point",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openCoinTxList() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Coin Transactions",
            res_model: "care.customer.coin.tx",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openSaleOrders() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Sales Orders",
            res_model: "sale.order",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openPosOrders() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "POS Orders",
            res_model: "pos.order",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openInvoiceList() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Customer Invoices",
            res_model: "account.move",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain: [["move_type", "=", "out_invoice"]],
        });
    }

    async runAutoUpgrade() {
        await this.orm.call("care.customer.profile", "action_apply_tier_all", []);
        await this.loadCustomerData();
    }

    async openEmailMarketing() {
        await this.switchTab("email_marketing");
    }

    async openEmailMarketingApp() {
        if (!(await this.modelExists("mailing.mailing"))) {
            this.notification.add("Email Marketing module is not installed.", { type: "warning" });
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Email Marketing",
            res_model: "mailing.mailing",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    openCallCenter() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "CRM Activities",
            res_model: "mail.activity",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain: [["res_model", "=", "res.partner"]],
        });
    }

    getInvoiceStatusLabel(status) {
        const labels = {
            draft: "Draft",
            posted: "Validated",
            in_payment: "In payment",
            paid: "Paid",
            partial: "Partial",
            not_paid: "Unpaid",
            reversed: "Reversed",
            cancel: "Cancelled",
        };
        return labels[status] || status || "-";
    }

    getInvoiceBadgeClass(status) {
        if (!status) {
            return "ccd_badge_posted";
        }
        const key = String(status).toLowerCase().replace(/\s+/g, '_');
        switch (key) {
            case 'paid':
                return 'ccd_badge_paid';
            case 'in_payment':
            case 'in-payment':
                return 'ccd_badge_in_payment';
            case 'partial':
                return 'ccd_badge_partial';
            case 'not_paid':
            case 'not-paid':
            case 'unpaid':
                return 'ccd_badge_not_paid';
            case 'reversed':
                return 'ccd_badge_reversed';
            case 'cancel':
            case 'cancelled':
                return 'ccd_badge_cancel';
            case 'posted':
            default:
                return 'ccd_badge_posted';
        }
    }

    getPointBadgeClass(pointType) {
        if (pointType === "earn") {
            return "ccd_badge_running";
        }
        if (pointType === "redeem" || pointType === "expire") {
            return "ccd_badge_ended";
        }
        return "ccd_badge_upcoming";
    }

    getCoinBadgeClass(txType) {
        if (txType === "earn") {
            return "ccd_badge_running";
        }
        if (txType === "spend") {
            return "ccd_badge_ended";
        }
        return "ccd_badge_upcoming";
    }

    formatDate(value) {
        if (!value) {
            return "-";
        }
        return new Date(value).toLocaleDateString("en-GB");
    }

    formatDateTime(value) {
        if (!value) {
            return "-";
        }
        return new Date(value).toLocaleString("en-GB", { hour: "2-digit", minute: "2-digit" });
    }
}

CareCustomerDashboard.template = "care_customer_dashboard.CareCustomerDashboard";

registry.category("actions").add("care_customer_dashboard.dashboard", CareCustomerDashboard);
