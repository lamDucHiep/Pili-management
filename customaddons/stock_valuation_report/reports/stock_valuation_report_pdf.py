# -*- coding: utf-8 -*-
from odoo import api, models, _


class StockValuationReportPdf(models.AbstractModel):
    _name = 'report.stock_valuation_report.report_stock_valuation'
    _description = 'Stock Valuation PDF Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        if not data or not data.get('lines'):
            wizard = self.env['sh.stock.valuation.report.wizard'].browse(docids)[0]
            if not wizard.line_ids:
                wizard._prepare_report_lines()
            form = {
                'start_date': wizard.start_date,
                'end_date': wizard.end_date,
                'company_id': [wizard.company_id.id, wizard.company_id.name] if wizard.company_id else False,
                'warehouse_id': [wizard.warehouse_id.id, wizard.warehouse_id.name] if wizard.warehouse_id else False,
                'group_by': wizard.group_by,
            }
            lines = []
            for l in wizard.line_ids:
                lines.append({
                    'product_id': l.product_id.id,
                    'category_id': l.category_id.id,
                    'product_uom_id': l.product_uom_id.id,
                    'beginning_qty': l.beginning_qty,
                    'beginning_value': l.beginning_value,
                    'in_qty': l.in_qty,
                    'out_qty': l.out_qty,
                    'in_value': l.in_value,
                    'out_value': l.out_value,
                    'ending_qty': l.ending_qty,
                    'ending_value': l.ending_value,
                    'product_name': l.product_id.name or '',
                    'category_name': l.category_id.display_name or '',
                    'uom_name': l.product_uom_id.name or '',
                    'default_code': l.default_code or '',
                    'beginning_price': l.beginning_price,
                    'in_price': l.in_price,
                    'out_price': l.out_price,
                    'average_cost': l.average_cost,
                })
        else:
            form = data.get('form', {})
            lines = data.get('lines', [])
            for line in lines:
                product = self.env['product.product'].browse(line.get('product_id'))
                category = self.env['product.category'].browse(line.get('category_id'))
                uom = self.env['uom.uom'].browse(line.get('product_uom_id'))
                line['product_name'] = product.name or ''
                line['category_name'] = category.display_name or ''
                line['uom_name'] = uom.name or ''

        # Compute totals
        totals = {}
        for key in ['beginning_qty', 'beginning_value', 'in_qty', 'out_qty',
                    'in_value', 'out_value', 'ending_qty', 'ending_value']:
            totals[key] = sum(l.get(key, 0.0) for l in lines)

        # Company and warehouse names
        company_name = ''
        company_data = form.get('company_id')
        if isinstance(company_data, list) and len(company_data) > 1:
            company_name = company_data[1]
        elif isinstance(company_data, int):
            company_name = self.env['res.company'].browse(company_data).name
        else:
            company_name = self.env.company.name

        warehouse_name = ''
        warehouse_data = form.get('warehouse_id')
        if isinstance(warehouse_data, list) and len(warehouse_data) > 1:
            warehouse_name = warehouse_data[1]
        elif isinstance(warehouse_data, int):
            warehouse_name = self.env['stock.warehouse'].browse(warehouse_data).name
        else:
            warehouse_name = _('All Warehouses')

        # Grouping lines if required
        group_by = form.get('group_by', 'product')
        grouped_lines = {}
        if group_by == 'category':
            for line in lines:
                categ_name = line.get('category_name', _('Uncategorized'))
                if categ_name not in grouped_lines:
                    grouped_lines[categ_name] = []
                grouped_lines[categ_name].append(line)
        else:
            grouped_lines = {'All Products': lines}

        return {
            'doc_ids': docids,
            'doc_model': 'sh.stock.valuation.report.wizard',
            'data': data,
            'form': form,
            'lines': lines,
            'grouped_lines': grouped_lines,
            'totals': totals,
            'company_name': company_name,
            'warehouse_name': warehouse_name,
            'group_by': group_by,
        }
