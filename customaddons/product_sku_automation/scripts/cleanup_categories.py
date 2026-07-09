import odoo
from odoo import api, SUPERUSER_ID

# Connection parameters
db = 'Pili'

registry = odoo.modules.registry.Registry(db)
with registry.cursor() as cr:
    env = api.Environment(cr, SUPERUSER_ID, {})
    
    # We want to clear all product categories except for the ones linked to products
    # or just clear the ones we created in the initial hardcoded phases.
    # To be safe and give the user a clean slate as requested:
    
    cats = env['product.category'].search([('id', '>', 1)]) # Usually ID 1 is "All"
    print(f"Found {len(cats)} categories to potentially remove.")
    
    for cat in cats.sorted(lambda r: r.id, reverse=True): # Delete children first
        try:
            name = cat.display_name
            cat.unlink()
            print(f"Deleted category: {name}")
        except Exception as e:
            print(f"Could not delete {cat.display_name}: {e} (Likely in use by products)")

    env.cr.commit()
    print("Cleanup complete. Please refresh your dashboard.")
