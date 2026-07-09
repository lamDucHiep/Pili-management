import re
import unicodedata

from odoo import models, fields, api


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    gender = fields.Selection([
        ('M', 'Nam'),
        ('W', 'Nữ'),
        ('U', 'Unisex'),
    ], string='Giới tính', default='U', help='Giới tính sản phẩm')

    sku_type_id = fields.Many2one(
        'product.sku.type',
        string='Loại sản phẩm',
        help='Chọn loại sản phẩm để lấy mã SKU (VD: Áo, Quần, Phụ kiện)'
    )

    brand_prefix = fields.Char(
        string='Mã thương hiệu',
        default='P',
        help='Tiền tố thương hiệu. Theo chuẩn Pili đặt là P'
    )

    supplier_symbol = fields.Char(
        string='Ký hiệu NCC',
        size=10,
        help='Ký hiệu nhà cung cấp (VD: NIA, ABC)'
    )

    sku_product_code = fields.Char(
        string='Mã SP nội bộ',
        size=20,
        readonly=True,
        copy=False,
        help='Tự sinh từ External ID sản phẩm (fallback: PT<id>), dùng để tạo SKU'
    )

    sku_year = fields.Char(
        string='Năm',
        size=4,
        default=lambda self: str(fields.Date.today().year),
        help='Năm áp dụng cho SKU (VD: 2026)'
    )

    sku_model_id = fields.Many2one(
        'product.sku.model',
        string='Kiểu dáng',
        help='Chọn kiểu dáng để lấy mã SKU (VD: Thun, Sơ mi, Short)'
    )

    sku_prefix = fields.Char(
        string='Tiền tố SKU',
        compute='_compute_sku_prefix',
        store=True,
        help='Tiền tố SKU theo công thức: P + NCC + Mã SP + Loại + Giới tính + Năm'
    )

    @api.depends('brand_prefix', 'supplier_symbol', 'sku_product_code', 'sku_type_id', 'gender', 'sku_year')
    def _compute_sku_prefix(self):
        for template in self:
            parts = []

            brand = template._normalize_sku_piece(template.brand_prefix)
            supplier = template._normalize_sku_piece(template.supplier_symbol)
            product_code = template._normalize_sku_piece(template.sku_product_code)
            type_code = template._normalize_sku_piece(template.sku_type_id.code if template.sku_type_id else '')
            gender = template._normalize_sku_piece(template.gender)
            year = template._extract_year_suffix(template.sku_year)

            for piece in [brand, supplier, product_code, type_code, gender, year]:
                if piece:
                    parts.append(piece)

            template.sku_prefix = ''.join(parts) if parts else ''
    @api.model
    def _extract_year_suffix(self, value):
        normalized = self._normalize_sku_piece(value)
        if not normalized:
            return ''
        return normalized[-2:] if len(normalized) >= 2 else normalized

    def _sync_sku_product_code(self):
        for template in self:
            code = template._code_from_external_id() or f'PT{template.id}'
            normalized_code = template._normalize_sku_piece(code)
            if template.sku_product_code != normalized_code:
                template.with_context(allow_sku_product_code_write=True).write({'sku_product_code': normalized_code})

    def _code_from_external_id(self):
        xmlid = self.get_external_id().get(self.id) or ''
        return xmlid.split('.')[-1] if xmlid else ''

    @api.model
    def _normalize_sku_piece(self, value):
        if not value:
            return ''
        value = str(value).strip().upper()
        value = unicodedata.normalize('NFKD', value)
        value = value.encode('ascii', 'ignore').decode('ascii')
        value = re.sub(r'[^A-Z0-9]+', '', value)
        return value

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.pop('sku_product_code', None)
        templates = super().create(vals_list)
        templates._sync_sku_product_code()
        # templates._update_variant_skus()
        return templates

    def write(self, vals):
        if 'sku_product_code' in vals and not self.env.context.get('allow_sku_product_code_write'):
            vals = dict(vals)
            vals.pop('sku_product_code', None)
        res = super().write(vals)
        if any(field in vals for field in ['brand_prefix', 'supplier_symbol', 'sku_type_id', 'gender', 'sku_year', 'collection_id', 'sku_model_id']):
            self._sync_sku_product_code()
            # self._update_variant_skus()
        return res

    def _update_variant_skus(self):
        """Trigger SKU regeneration for all variants"""
        for template in self:
            variants = template.product_variant_ids
            variants._generate_sku()
            # variants._ensure_barcodes(force_regenerate=True)
