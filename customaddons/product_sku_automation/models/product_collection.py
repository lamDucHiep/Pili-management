from odoo import models, fields


class ProductCollection(models.Model):
    """Model to manage product collections"""
    _name = 'product.collection'
    _description = 'Bộ sưu tập sản phẩm'

    name = fields.Char(string='Tên bộ sưu tập', required=True, translate=True)
    code = fields.Char(
        string='Mã bộ sưu tập',
        required=True,
        size=5,
        help='Mã ngắn cho SKU (VD: BS = Back to School, RS = Retro Splash)'
    )
    active = fields.Boolean(default=True)
    description = fields.Text(string='Mô tả', translate=True)
    product_count = fields.Integer(
        string='Số sản phẩm',
        compute='_compute_product_count'
    )

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Mã bộ sưu tập phải là duy nhất!'),
    ]

    def _compute_product_count(self):
        for collection in self:
            collection.product_count = self.env['product.template'].search_count([
                ('collection_id', '=', collection.id)
            ])

    def name_get(self):
        return [(rec.id, f'[{rec.code}] {rec.name}') for rec in self]
