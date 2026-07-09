import odoo
from odoo import api, SUPERUSER_ID
import sys

# Connection parameters
db = 'Pili'

# Initialize Odoo
# We assume the config is already loaded from /etc/odoo/odoo.conf or env
registry = odoo.modules.registry.Registry(db)
with registry.cursor() as cr:
    env = api.Environment(cr, SUPERUSER_ID, {})
    
    # Hierarchy
    hierarchy = {
        'Khám phá': ['Bộ sưu tập mới', 'Giáng sinh'],
        'Nam': {
            'Áo': ['Áo Polos', 'Áo Tank Tops', 'Áo T-shirt', 'Áo Croptops'],
            'Quần': ['Quần Shorts']
        },
        'Nữ': ['Áo', 'Quần', 'Đầm', 'Chân váy'],
        'Phụ kiện': []
    }

    def create_categories(name, children, parent_id=None):
        cat_obj = env['product.category']
        
        # Check if exists
        cat = cat_obj.search([('name', '=', name), ('parent_id', '=', parent_id)], limit=1)
        if not cat:
            cat = cat_obj.create({'name': name, 'parent_id': parent_id})
            print(f"Created category: {name}")
        else:
            print(f"Skipping existing category: {name}")
        
        if isinstance(children, list):
            for child_name in children:
                create_categories(child_name, [], cat.id)
        elif isinstance(children, dict):
            for child_name, grand_children in children.items():
                create_categories(child_name, grand_children, cat.id)

    print("Starting category initialization...")
    for root_name, subs in hierarchy.items():
        create_categories(root_name, subs)
    
    env.cr.commit()
    print("Category initialization complete.")
