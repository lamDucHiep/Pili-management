from odoo import models, fields

class ProductSkuType(models.Model):
    _name = 'product.sku.type'
    _description = 'Loại sản phẩm (SKU)'
    _order = 'sequence, id'

    name = fields.Char(string='Tên loại sản phẩm', required=True, translate=True)
    code = fields.Char(string='Mã loại', required=True, size=5, help='Mã ngắn dùng cho SKU (VD: AO, QU, PK)')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Mã loại phải là duy nhất!'),
    ]


class ProductSkuModel(models.Model):
    _name = 'product.sku.model'
    _description = 'Kiểu dáng sản phẩm (SKU)'
    _order = 'sequence, id'

    name = fields.Char(string='Tên kiểu dáng', required=True, translate=True)
    code = fields.Char(string='Mã kiểu dáng', required=True, size=10, help='Mã ngắn dùng cho SKU (VD: THUN, SOMI, SHORT)')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Mã kiểu dáng phải là duy nhất!'),
    ]
