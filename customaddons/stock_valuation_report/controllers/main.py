# -*- coding: utf-8 -*-
import json
from odoo import http
from odoo.http import request, content_disposition


from odoo.addons.portal.controllers.portal import CustomerPortal

class StockValuationReportController(http.Controller):

    @http.route('/xlsx_report/stock_valuation', type='http', auth='user', methods=['POST'], csrf=False)
    def get_report_xlsx(self, model, options, output_format, report_name, **kw):
        data = json.loads(options)
        report_obj = request.env[model].sudo()
        if output_format == 'xlsx':
            response = request.make_response(
                None,
                headers=[
                    ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                    ('Content-Disposition', content_disposition(report_name + '.xlsx')),
                ],
            )
            report_obj.get_xlsx_report(data, response)
            return response
        return request.not_found()

class StockValuationPortal(CustomerPortal):

    @http.route(['/my/stock_valuation/<int:report_id>'], type='http', auth="user", website=True)
    def portal_stock_valuation(self, report_id, **kw):
        user_lang = request.env.user.lang
        if user_lang:
            request.update_context(lang=user_lang)

        report_wizard = request.env['sh.stock.valuation.report.wizard'].sudo().browse(report_id)
        if not report_wizard.exists():
            return request.not_found()

        values = {
            'report_wizard': report_wizard,
            'page_name': 'stock_valuation',
            'pdf_url': f'/report/pdf/stock_valuation_report.report_stock_valuation/{report_id}',
            'html_url': f'/report/html/stock_valuation_report.report_stock_valuation/{report_id}',
        }
        # Render the custom portal template
        return request.render('stock_valuation_report.portal_stock_valuation_page', values)
