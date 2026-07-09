# -*- coding: utf-8 -*-

from odoo import models, fields


class PiliProductStyle(models.Model):
    _name = "pili.product.style"
    _description = "Pili Product Style Tag"

    name = fields.Char(string="Style Name", required=True)
    code = fields.Char(string="Style Code")

    _sql_constraints = [
        ("name_unique", "unique(name)", "Style name must be unique!"),
    ]


class PiliOutfitRule(models.Model):
    _name = "pili.outfit.rule"
    _description = "Pili Manual Outfit Matching Rule"
    _order = "priority desc, id desc"

    name = fields.Char(string="Rule Name", required=True)
    
    # Base filter criteria
    base_category_ids = fields.Many2many(
        "product.category", 
        "pili_outfit_rule_base_categ_rel", 
        "rule_id", "categ_id", 
        string="Base Categories",
        help="Applies to products in these categories"
    )
    base_style_ids = fields.Many2many(
        "pili.product.style", 
        "pili_outfit_rule_base_style_rel", 
        "rule_id", "style_id", 
        string="Base Styles",
        help="Applies to products with these styles"
    )
    base_color_family = fields.Selection(
        [
            ("red", "Red / Đỏ"),
            ("blue", "Blue / Xanh dương"),
            ("green", "Green / Xanh lá"),
            ("yellow", "Yellow / Vàng"),
            ("black", "Black / Đen"),
            ("white", "White / Trắng"),
            ("grey", "Grey / Xám"),
            ("brown", "Brown / Nâu"),
            ("pink", "Pink / Hồng"),
            ("orange", "Orange / Cam"),
            ("purple", "Purple / Tím"),
            ("beige", "Beige / Be"),
            ("multicolor", "Multicolor / Đa sắc"),
        ],
        string="Base Color Family",
    )

    # Recommended matching criteria
    recommended_category_ids = fields.Many2many(
        "product.category", 
        "pili_outfit_rule_rec_categ_rel", 
        "rule_id", "categ_id", 
        string="Recommended Categories",
        required=True,
        help="Recommend products in these categories"
    )
    recommended_style_ids = fields.Many2many(
        "pili.product.style", 
        "pili_outfit_rule_rec_style_rel", 
        "rule_id", "style_id", 
        string="Recommended Styles",
        help="Recommend products with these styles"
    )
    recommended_color_family = fields.Selection(
        [
            ("red", "Red / Đỏ"),
            ("blue", "Blue / Xanh dương"),
            ("green", "Green / Xanh lá"),
            ("yellow", "Yellow / Vàng"),
            ("black", "Black / Đen"),
            ("white", "White / Trắng"),
            ("grey", "Grey / Xám"),
            ("brown", "Brown / Nâu"),
            ("pink", "Pink / Hồng"),
            ("orange", "Orange / Cam"),
            ("purple", "Purple / Tím"),
            ("beige", "Beige / Be"),
            ("multicolor", "Multicolor / Đa sắc"),
        ],
        string="Recommended Color Family",
    )

    priority = fields.Integer(string="Priority", default=10, help="Higher priority rules run first")
    active = fields.Boolean(string="Active", default=True)
