# -*- coding: utf-8 -*-
{
    'name': 'Pili App Version Manager',
    'summary': 'Manage minimum supported app versions for iOS / Android from Odoo',
    'version': '1.0.0',
    'category': 'Tools',
    'depends': ['base'],
    'data': [
        'security/app_version_security.xml',
        'security/ir.model.access.csv',
        'views/app_version_views.xml',
        'data/app_version_data.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
