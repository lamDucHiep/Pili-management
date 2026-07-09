import odoo
from odoo import api, SUPERUSER_ID

# Connection parameters
db = 'Pili'

registry = odoo.modules.registry.Registry(db)
with registry.cursor() as cr:
    env = api.Environment(cr, SUPERUSER_ID, {})
    
    # 1. Force delete all Stock Moves and Quants (Inventory)
    print("Deleting stock movements and inventory data...")
    # unlink() stock moves first
    moves = env['stock.move'].search([])
    moves._action_cancel() # Cancel if needed
    moves.unlink()
    
    # Clear quants (real stock records)
    quants = env['stock.quant'].search([])
    quants.unlink()
    
    # Clear valuation layers if any
    layers = env['stock.valuation.layer'].search([])
    layers.unlink()

    # 2. Delete all Product Variants and Templates
    print("Deleting all products...")
    # Sort to avoid constraint issues during sequential deletion
    templates = env['product.template'].search([])
    templates.unlink()
    
    env.cr.commit()
    print("Database is now clean of test products and stock history. Ready for manual entry!")
