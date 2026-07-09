# Copyright 2024 Wokwy - quochuy.software@gmail.com
{
    'name': 'Product SKU Automation',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Automated SKU generation based on Gender, Type, and Attributes',
    'description': """
        This module provides automated SKU (Internal Reference) generation for products:
        - Adds Gender (Men/Women/Unisex) field to products
        - Adds short codes to attribute values (Color, Size)
        - Auto-generates SKU in format: [Gender]-[Type][Model]-[Color]-[Size]
    """,
    'author': 'Wokwy support by claude.ai',
    'website': '',
    'depends': ['product', 'sale_management'],
    'data': [
        'security/ir.model.access.csv',
        'data/category_data.xml',
        'data/product_barcode_data.xml',
        'views/product_template_views.xml',
        'views/product_attribute_views.xml',
        'views/product_variant_views.xml',
    ],

    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
