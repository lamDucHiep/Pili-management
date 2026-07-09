# -*- coding: utf-8 -*-
"""Stock Move Model inheritances."""
from odoo import api, fields, models


class StockMove(models.Model):
    """Inherit stock.move to add computed barcode field."""

    _inherit = 'stock.move'

    barcode = fields.Char(
        compute='_compute_barcode',
        string='Barcode',
        help="Barcode for Scanning Product",
        store=True,
        index=True
    )

    @api.depends('product_id')
    def _compute_barcode(self) -> None:
        """Compute the barcode of the move based on its product."""
        for move in self:
            move.barcode = move.product_id.barcode or False

    @api.onchange('barcode')
    def _onchange_barcode_scan(self) -> None:
        """Assign the product to the move line based on scanned barcode."""
        if self.barcode:
            product = self.env['product.product'].search(
                [('barcode', '=', self.barcode)],
                limit=1
            )
            self.product_id = product

    @api.onchange('product_id')
    def _onchange_product(self) -> None:
        """Synchronize move line barcode when product is changed."""
        self.barcode = self.product_id.barcode or False


