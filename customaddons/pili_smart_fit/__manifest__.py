# -*- coding: utf-8 -*-
{
    "name": "Pili Smart Fit Logs",
    "version": "19.0.1.0.0",
    "category": "Sales",
    "summary": "Store SmartFit try-on requests and results from the mobile middleware",
    "author": "Pili Fashion",
    "license": "LGPL-3",
    "depends": ["product", "web"],
    "assets": {
        "web.assets_backend": [
            "pili_smart_fit/static/src/components/smart_fit_dashboard/smart_fit_dashboard.js",
            "pili_smart_fit/static/src/components/smart_fit_dashboard/smart_fit_dashboard.xml",
            "pili_smart_fit/static/src/components/smart_fit_dashboard/smart_fit_dashboard.scss",
        ],
    },
    "data": [
        "security/ir.model.access.csv",
        "views/smart_fit_log_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
