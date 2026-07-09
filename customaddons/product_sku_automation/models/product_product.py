import base64
import hashlib
import requests
from odoo import models, fields, api


class ProductProduct(models.Model):
    """Extension of product.product to auto-generate SKU and manage image URLs"""
    _inherit = 'product.product'

    # Image URL fields
    image_url = fields.Char(
        string='Link hình ảnh chính',
        help='URL hình ảnh chính của biến thể. Nhập link và nhấn "Tải hình từ URL"'
    )
    image_url_2 = fields.Char(string='Link hình 2')
    image_url_3 = fields.Char(string='Link hình 3')
    image_url_4 = fields.Char(string='Link hình 4')
    image_url_5 = fields.Char(string='Link hình 5')

    # @api.model
    # def _generate_ean13(self, text):
    #     prefix = '893'
    #     seed = str(text or '').strip() or 'PRODUCT'
    #     hash_value = hashlib.md5(seed.encode('utf-8')).hexdigest()
    #     numeric = str(int(hash_value[:10], 16) % (10 ** 9)).zfill(9)
    #     base_number = (prefix + numeric)[:12]
    #
    #     digits = [int(char) for char in base_number]
    #     odd_sum = sum(digits[::2])
    #     even_sum = sum(digits[1::2])
    #     total = odd_sum + even_sum * 3
    #     check_digit = (10 - (total % 10)) % 10
    #     return f'{base_number}{check_digit}'
    #
    # def _get_barcode_seed(self):
    #     self.ensure_one()
    #     seed_parts = [
    #         self.default_code,
    #         self.product_tmpl_id.sku_prefix,
    #         self.product_tmpl_id.sku_product_code,
    #         self.display_name,
    #         self.id,
    #     ]
    #     return '|'.join(str(part).strip() for part in seed_parts if part)
    #
    # def _find_available_barcode(self, seed_text):
    #     self.ensure_one()
    #     base_seed = seed_text or f'PRODUCT|{self.id}'
    #     for attempt in range(1000):
    #         candidate_seed = base_seed if attempt == 0 else f'{base_seed}|{attempt}'
    #         candidate = self._generate_ean13(candidate_seed)
    #         duplicate = self.search([
    #             ('barcode', '=', candidate),
    #             ('id', '!=', self.id),
    #         ], limit=1)
    #         if not duplicate:
    #             return candidate
    #     return self._generate_ean13(f'{base_seed}|fallback|{self.id}')
    #
    # def _ensure_barcodes(self, force_regenerate=False):
    #     for product in self:
    #         if product.barcode and not force_regenerate:
    #             duplicate = self.search([
    #                 ('barcode', '=', product.barcode),
    #                 ('id', '!=', product.id),
    #             ], limit=1)
    #             if not duplicate:
    #                 continue
    #         product.barcode = product._find_available_barcode(product._get_barcode_seed())

    # @api.model
    # def action_backfill_product_barcodes(self):
    #     self.search([])._ensure_barcodes(force_regenerate=True)
    #     return True

    @api.model_create_multi
    def create(self, vals_list):
        products = super().create(vals_list)
        # for product in products:
        #     product._generate_sku()
        # products._ensure_barcodes()
        for product in products:
            # Auto-download image if URL provided
            if product.image_url:
                product._download_image_from_url()
        return products

    def write(self, vals):
        res = super().write(vals)
        # Regenerate SKU if variant attributes change
        if 'product_template_attribute_value_ids' in vals:
            for product in self:
                product._generate_sku()
        # if any(field in vals for field in ['product_template_attribute_value_ids', 'default_code', 'barcode', 'active', 'product_tmpl_id']):
        #     self._ensure_barcodes(force_regenerate='default_code' in vals or 'product_template_attribute_value_ids' in vals)
        return res

    def _generate_sku(self):
        """Generate SKU based on template prefix and attribute values"""
        for product in self:
            sku_parts = []

            # Get prefix from template
            if product.product_tmpl_id.sku_prefix:
                sku_parts.append(product.product_tmpl_id.sku_prefix)

            # Get attribute codes sorted by position
            attribute_codes = []
            for ptav in product.product_template_attribute_value_ids:
                attr = ptav.attribute_id
                attr_value = ptav.product_attribute_value_id
                if attr.include_in_sku and attr_value.sku_code:
                    attribute_codes.append((attr.sku_position, attr_value.sku_code.upper()))

            # Sort by position and add to SKU
            attribute_codes.sort(key=lambda x: x[0])
            for _, code in attribute_codes:
                sku_parts.append(code)

            # Set the SKU
            if sku_parts:
                product.default_code = ''.join(sku_parts)

    def action_regenerate_sku(self):
        """Manual action to regenerate SKU"""
        self._generate_sku()
        # self._ensure_barcodes(force_regenerate=True)
        return True

    def action_download_image_from_url(self):
        """Download image from URL and save to product"""
        for product in self:
            product._download_image_from_url()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Thành công!',
                'message': 'Đã tải hình ảnh từ URL.',
                'type': 'success',
                'sticky': False,
            }
        }

    def _download_image_from_url(self):
        """Download image from URL and set as product image"""
        for product in self:
            if product.image_url:
                try:
                    response = requests.get(product.image_url, timeout=10)
                    if response.status_code == 200:
                        product.image_1920 = base64.b64encode(response.content)
                except Exception:
                    pass  # Silently fail if download fails
