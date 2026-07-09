# -*- coding: utf-8 -*-
{
    "name": "Trang chủ thương mại điện tử PILI 3D",
    "version": "1.0.0",
    "summary": "Trang chủ thời trang 3D cho website và thương mại điện tử PILI",
    "category": "Website/Website",
    "author": "FusionDream Team",
    "website": "https://pili.vn",
    "license": "LGPL-3",
    "depends": ["website_sale", "pili_inventory"],
    "data": [
        "views/pili_homepage_templates.xml",
    ],
    "post_init_hook": "_post_init_setup_homepage",
    "assets": {
        "pili_home_3d.assets_homepage": [
            "pili_home_3d/static/src/css/base/fonts.css",
            "pili_home_3d/static/src/css/base/tokens.css",
            "pili_home_3d/static/src/css/layout/shell.css",
            "pili_home_3d/static/src/css/components/hero.css",
            "pili_home_3d/static/src/css/components/collection.css",
            "pili_home_3d/static/src/css/components/story.css",
            "pili_home_3d/static/src/css/components/highlight.css",
            "pili_home_3d/static/src/css/components/cta.css",
            "pili_home_3d/static/src/css/components/navigation.css",
            "pili_home_3d/static/src/css/components/loader-door.css",
            "pili_home_3d/static/src/css/layout/responsive.css",
            "pili_home_3d/static/src/js/pili_home_3d_loader.js",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
