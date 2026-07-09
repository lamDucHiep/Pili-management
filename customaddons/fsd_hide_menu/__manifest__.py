{
    "name": "Hide menu",
    "version": "1.0.2",
    "summary": "Hide menu",
    "sequence": 10,
    "author": "FusionDream Team",
    "license": "LGPL-3",
    "depends": ["base"],
    "assets": {
        "web.assets_backend": [
            "fsd_hide_menu/static/src/components/hierarchy_list/hierarchy_list.js",
            "fsd_hide_menu/static/src/components/hierarchy_list/hierarchy_list.xml",
        ],
    },
    "data": [
        "views/res_user_views.xml",
    ],
    'demo': [
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
