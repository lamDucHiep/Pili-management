# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request

class PiliArtPage(http.Controller):
    @http.route('/art', type='http', auth='public', website=True, sitemap=True)
    def art_page(self, **kw):
        # Lấy một số sản phẩm để hiển thị trên art grid
        products = request.env['product.template'].search([('is_published', '=', True)], limit=12)
        values = {
            'products': products,
        }
        return request.render('pili_home_3d.art_page_template', values)
