# -*- coding: utf-8 -*-
from odoo import api, models, fields


class ProductCategory(models.Model):
    _inherit = "product.category"

    pili_category_code = fields.Char("Pili Category Code")