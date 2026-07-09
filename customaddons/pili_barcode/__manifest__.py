# -*- coding: utf-8 -*-
{
    'name': 'Pili Barcode',
    'version': '19.0.1.0.0',
    'category': 'Warehouse',
    'summary': 'High performance Barcode Support in Stock Picking for Receipt Workflow.',
    'description': """Enhances inventory scanning workflow for pili_inventory with batch RPC and custom UI.""",
    'author': 'Fusion Dream',
    'website': 'https://pili.vn',
    'depends': ['inventory_barcode_scanning', 'pili_inventory'],
    'data': [
        'views/pili_barcode_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'pili_barcode/static/src/js/barcode_scanner.js',
            'pili_barcode/static/src/js/barcode_cache.js',
            'pili_barcode/static/src/js/barcode_scanner_field.js',
            'pili_barcode/static/src/js/form_controller_patch.js',
            'pili_barcode/static/src/xml/barcode_scanner_field.xml',
            'pili_barcode/static/src/scss/barcode_scanner_field.scss',
        ],
    },  
    'license': 'AGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
