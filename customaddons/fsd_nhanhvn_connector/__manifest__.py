{
    "name": "Nhanh Integration",
    "version": "1.0.2",
    "summary": "Nhanh Integration",
    "sequence": 10,
    "category": "Warehouse",
    "author": "FusionDream Team",
    "license": "LGPL-3",
    "depends": ["base","product","stock"],
    "assets": {

    },
    "data": [
        "security/ir.model.access.csv",
        "wizards/nhanh_sync_quant_wizard.xml",
        "wizards/nhanh_sync_depot_wizard.xml",
        "views/nhanh_warehouse_maping_views.xml",
        "views/setting_config_views.xml",
        "views/menu_views.xml",
    ],
    'demo': [

    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
