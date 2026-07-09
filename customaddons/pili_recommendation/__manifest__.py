# -*- coding: utf-8 -*-
{
    'name': 'Pili Recommendation Engine',
    'summary': 'Recommendation Engine for Pili E-commerce using rule-based and vector search',
    'version': '1.0.0',
    'category': 'Sales',
    'depends': ['product', 'sale', 'website_sale'],
    'data': [
        'security/recommendation_security.xml',
        'security/ir.model.access.csv',
        'views/recommendation_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
