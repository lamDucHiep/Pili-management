{
    "name": "PILI GoShip Connector",
    "version": "19.0.1.5.6",
    "category": "Inventory/Delivery",
    "summary": "Bridge Odoo sale orders to the api-gateway GoShip integration",
    "author": "Pili Fashion",
    "license": "LGPL-3",
    "depends": [
        "sale_management",
        "sale_stock",
        "stock_delivery",
        "shipment_packing_video",
        "mobile_api",
        "website_sale",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/checkout_step_data.xml",
        "views/pili_goship_shipment_views.xml",
        "views/sale_order_views.xml",
        "views/res_config_settings_views.xml",
        "views/portal_templates.xml",
        "data/address_directory_sync.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "pili_goship_connector/static/src/css/checkout_goship.css",
            "pili_goship_connector/static/src/css/checkout_goship_address_fix.css",
            "pili_goship_connector/static/src/js/address_form.js",
            "pili_goship_connector/static/src/js/checkout_goship.js",
        ],
    },
    "test": [
        "tests/test_goship_connector.py",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
