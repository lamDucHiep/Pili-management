# -*- coding: utf-8 -*-

from odoo import models
from odoo.addons.product.report.product_label_report import _prepare_data

class ReportPiliInventoryPiliBarcode(models.AbstractModel):
    _name = 'report.product_barcode_fsd.pili_barcode'
    _description = 'Product Label Report Pili Product Barcode'

    def _get_report_values(self, docids, data):
        return _prepare_data(self.env, docids, data)