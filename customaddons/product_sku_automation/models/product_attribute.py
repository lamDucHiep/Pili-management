from odoo import models, fields


class ProductAttributeValue(models.Model):
    """Extension of product.attribute.value to add SKU code"""
    _inherit = 'product.attribute.value'

    sku_code = fields.Char(
        string='Mã SKU',
        size=10,
        help='Mã ngắn cho SKU (VD: DO = Đỏ, XL = Size XL)'
    )


class ProductAttribute(models.Model):
    """Extension of product.attribute to mark attributes for SKU generation"""
    _inherit = 'product.attribute'

    include_in_sku = fields.Boolean(
        string='Bao gồm trong SKU',
        default=False,
        help='Nếu chọn, thuộc tính này sẽ được thêm vào mã SKU tự động'
    )

    sku_position = fields.Integer(
        string='Thứ tự SKU',
        default=10,
        help='Vị trí trong SKU (số nhỏ = đứng trước). VD: Màu = 10, Size = 20'
    )
