# -*- coding: utf-8 -*-
{
    "name": "Care Customer Dashboard",
    "version": "1.0",
    "summary": "Customer care, promotions, and loyalty for fashion retail",
    "description": "Customer care, promotions, vouchers, and loyalty with Sale/POS integration.",
    "category": "Sales/CRM",
    "author": "Pili Fashion",
    "license": "LGPL-3",
    "depends": ["web", "crm", "mail", "sale_management", "point_of_sale", "sale_loyalty", "mass_mailing", "website_sale", "pili_shop_3d"],
    "data": [
        "security/care_customer_groups.xml",
        "security/ir.model.access.csv",
        "data/care_customer_product_data.xml",
        "data/care_customer_tier_data.xml",
        "data/mailing_templates.xml",
        "data/care_customer_cron_data.xml",
        "views/website_loyalty_templates.xml",
        "views/res_config_settings_views.xml",
        "views/res_partner_views.xml",
        "views/care_customer_interaction_views.xml",
        "views/care_customer_tier_views.xml",
        "views/care_customer_event_views.xml",
        "views/care_customer_event_wizard_views.xml",
        "views/care_customer_care_wizard_views.xml",
        "views/care_customer_profile_views.xml",
        "views/care_customer_snapshot_views.xml",
        "views/care_customer_coin_views.xml",
        "views/care_customer_redeem_views.xml",
        "views/loyalty_point_views.xml",
        "views/loyalty_program_views.xml",
        "views/sale_order_views.xml",
        "views/pos_order_views.xml",
        "views/care_customer_dashboard_views.xml",
        "views/care_customer_menu_views.xml"
    ],
    "assets": {
        "web.assets_backend": [
            "care_customer_dashboard/static/src/components/**/*"
        ],
        "point_of_sale.assets": [
            "care_customer_dashboard/static/src/pos/**/*"
        ],
        "web.assets_frontend": [
            "care_customer_dashboard/static/src/js/website_loyalty.js",
            "care_customer_dashboard/static/src/css/website_loyalty.css",
        ],
    },
    "installable": True,
    "application": True
}
