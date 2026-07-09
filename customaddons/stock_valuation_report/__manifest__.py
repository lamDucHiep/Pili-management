# -*- coding: utf-8 -*-
{
    'name': 'Stock Valuation Report',
    'version': '19.0.2.0.0',
    'summary': 'Stock Valuation Report with PDF and XLS export',
    'description': """
Stock Valuation Report by Period, Warehouse, Product, and Category.
Supports viewing inside Odoo list view, printing PDF, and exporting to Excel XLSX.
Author: Hunter_WiuBiu
""",
    'category': 'Warehouse',
    'author': 'Hunter_WiuBiu',
    'license': 'OPL-1',
    'depends': [
        'stock_account',
        'stock',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/stock_valuation_report_wizard_view.xml',
        'views/menu_views.xml',
        'views/stock_valuation_portal_template.xml',
        'reports/stock_valuation_report_pdf_template.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'stock_valuation_report/static/src/js/xlsx_report_action.js',
        ],
    },
    'external_dependencies': {
        'python': ['xlsxwriter'],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
