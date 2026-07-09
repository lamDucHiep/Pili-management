{
    "name": "PILI PayOS Payment",
    "version": "19.0.1.0.0",
    "category": "Accounting/Payment Providers",
    "summary": "PayOS checkout for PILI mobile sale orders",
    "author": "PILI",
    "depends": ["payment", "website_sale", "sale", "account_payment"],
    "data": [
        "views/payment_payos_templates.xml",
        "views/cart_pending_banner.xml",
        "data/payment_method_data.xml",
        "data/payment_provider_data.xml",
        "data/payment_cron.xml",
        "views/payment_provider_views.xml",
        "views/payment_transaction_views.xml",
        "views/sale_order_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "assets": {
        "web.assets_frontend": [
            "pili_payos_payment/static/src/css/payos_cart.css",
            "pili_payos_payment/static/src/js/payos_cart.js",
        ],
    },
    "installable": True,
    "license": "LGPL-3",
}
