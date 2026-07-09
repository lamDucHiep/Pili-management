import odoo
from odoo import api, SUPERUSER_ID

# Connection parameters
db = 'Pili'

registry = odoo.modules.registry.Registry(db)
with registry.cursor() as cr:
    env = api.Environment(cr, SUPERUSER_ID, {})
    
    # Root categories (Parent is usually 'All' which is ID 1)
    parent_all = env['product.category'].browse(1)
    
    # 1. Khám Phá
    cat_kham_pha = env['product.category'].create({'name': 'Khám Phá', 'parent_id': parent_all.id})
    print(f"Created: {cat_kham_pha.name}")
    
    # 2. Nam
    cat_nam = env['product.category'].create({'name': 'Nam', 'parent_id': parent_all.id})
    print(f"Created: {cat_nam.name}")
    
    # 2.1 Nam > Áo
    cat_nam_ao = env['product.category'].create({'name': 'Áo', 'parent_id': cat_nam.id})
    print(f"Created: {cat_nam_ao.display_name}")
    
    # 2.1.1 Nam > Áo > Áo Polos
    env['product.category'].create({'name': 'Áo Polos', 'parent_id': cat_nam_ao.id})
    # 2.1.2 Nam > Áo > Áo T-shirts
    env['product.category'].create({'name': 'Áo T-shirts', 'parent_id': cat_nam_ao.id})
    # 2.1.3 Nam > Áo > Áo Tank Tops
    env['product.category'].create({'name': 'Áo Tank Tops', 'parent_id': cat_nam_ao.id})
    
    # 2.2 Nam > Quần
    env['product.category'].create({'name': 'Quần', 'parent_id': cat_nam.id})
    print(f"Created: Nam / Quần")

    # 3. Nữ
    env['product.category'].create({'name': 'Nữ', 'parent_id': parent_all.id})
    print(f"Created: Nữ")

    # 4. Phụ Kiện
    env['product.category'].create({'name': 'Phụ Kiện', 'parent_id': parent_all.id})
    print(f"Created: Phụ Kiện")

    # 5. Sale
    env['product.category'].create({'name': 'Sale', 'parent_id': parent_all.id})
    print(f"Created: Sale")

    env.cr.commit()
    print("\nInitialization complete! All categories are now available in the Dashboard.")
