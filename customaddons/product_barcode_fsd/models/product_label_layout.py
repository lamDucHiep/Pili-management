# -*- coding: utf-8 -*-

from odoo import fields, models

class ProductLabelLayout(models.TransientModel):
    _inherit = 'product.label.layout'

    print_format = fields.Selection(
        selection_add=[('pili_barcode', 'Pili Product Barcode')],
        default='pili_barcode',
        ondelete={'pili_barcode': 'set default'},
    )

    def _prepare_report_data(self):
        xml_id, data = super()._prepare_report_data()
        if self.print_format == 'pili_barcode':
            xml_id = 'product_barcode_fsd.action_pili_barcode_report'
        return xml_id, data