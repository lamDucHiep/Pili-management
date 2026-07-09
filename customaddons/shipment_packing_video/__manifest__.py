# -*- coding: utf-8 -*-
{
    "name": "Shipment Packing Video",
    "version": "19.0.1.1.0",
    "category": "Inventory/Delivery",
    "summary": "Store packing evidence videos linked to Odoo shipments",
    "author": "Pili Fashion",
    "license": "LGPL-3",
    "depends": ["sale_management", "sale_stock", "stock", "stock_delivery"],
    "data": [
        "security/ir.model.access.csv",
        "views/shipment_packing_video_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
