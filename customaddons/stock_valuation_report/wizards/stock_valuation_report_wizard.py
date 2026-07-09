# -*- coding: utf-8 -*-
import io
import json
from datetime import timedelta
import xlsxwriter

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class ShStockValuationReportWizard(models.TransientModel):
    _name = 'sh.stock.valuation.report.wizard'
    _description = 'Stock Valuation Report Wizard'

    name = fields.Char(default='Stock Valuation Report')

    start_date = fields.Date(
        string='Start Date',
        required=True,
        default=lambda self: fields.Date.today().replace(day=1)
    )
    end_date = fields.Date(
        string='End Date',
        required=True,
        default=fields.Date.today
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True
    )
    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Warehouse'
    )
    group_by = fields.Selection([
        ('product', 'Product'),
        ('category', 'Category')
    ], string='Group By Product - Category', default='product', required=True)

    product_ids = fields.Many2many(
        'product.product',
        'stock_valuation_report_wizard_product_rel',
        'wizard_id',
        'product_id',
        string='Products',
        domain=[('is_storable', '=', True)]
    )
    line_ids = fields.One2many(
        'sh.stock.valuation.report.line',
        'wizard_id',
        string='Report Lines'
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id'
    )

    @api.model
    def default_get(self, fields_list):
        res = super(ShStockValuationReportWizard, self).default_get(fields_list)
        
        # Prevent infinite recursion when initializing the temporary wizard
        if self.env.context.get('skip_report_data'):
            return res
            
        if 'start_date' in res and 'end_date' in res and 'company_id' in res:
            try:
                # Auto-populate the report data on initial load using default parameters
                wizard = self.with_context(skip_report_data=True).new(res)
                lines_data = wizard.with_context(skip_report_data=True)._get_report_data()
                if lines_data:
                    res['line_ids'] = [(0, 0, data) for data in lines_data]
            except Exception:
                pass
        return res

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date and record.end_date and record.start_date > record.end_date:
                raise ValidationError(_("Start Date cannot be greater than End Date."))

    def _get_report_data(self):
        self.ensure_one()

        # Build product domain
        product_domain = [('is_storable', '=', True)]
        if self.product_ids:
            product_domain.append(('id', 'in', self.product_ids.ids))

        products = self.env['product.product'].search(product_domain)

        # Build context for warehouse & company filtering
        ctx = {}
        if self.warehouse_id:
            ctx['warehouse_id'] = self.warehouse_id.id
        if self.company_id:
            ctx['allowed_company_ids'] = [self.company_id.id]

        # Date boundaries
        start_dt = fields.Datetime.to_datetime(self.start_date)
        end_dt = fields.Datetime.to_datetime(self.end_date) + timedelta(hours=23, minutes=59, seconds=59)

        # Beginning date is the day before the start date
        beginning_date = self.start_date - timedelta(days=1)
        beginning_dt = fields.Datetime.to_datetime(beginning_date) + timedelta(hours=23, minutes=59, seconds=59)

        # Get location IDs for warehouse filtering on moves
        if self.warehouse_id:
            location_ids = self.env['stock.location'].search([
                ('id', 'child_of', self.warehouse_id.lot_stock_id.id)
            ]).ids
        else:
            company_ids = [self.company_id.id] if self.company_id else self.env.companies.ids
            warehouse_ids = self.env['stock.warehouse'].search([
                ('company_id', 'in', company_ids)
            ])
            location_ids = self.env['stock.location'].search([
                ('id', 'child_of', warehouse_ids.mapped('lot_stock_id').ids)
            ]).ids

        lines_data = []
        for product in products:
            # Beginning qty & value (at the end of day before start_date)
            beginning_qty = product.with_context(**ctx, to_date=beginning_dt).qty_available
            beginning_value = product.with_context(**ctx, to_date=beginning_dt).total_value

            # Ending qty & value (at the end of end_date)
            ending_qty = product.with_context(**ctx, to_date=end_dt).qty_available
            ending_value = product.with_context(**ctx, to_date=end_dt).total_value

            # Search outgoing moves from our warehouse to outside
            out_moves_all = self.env['stock.move'].sudo().search([
                ('product_id', '=', product.id),
                ('state', '=', 'done'),
                ('date', '>=', start_dt),
                ('date', '<=', end_dt),
                ('location_id', 'in', location_ids),
                ('location_dest_id', 'not in', location_ids),
            ])
            
            # Search incoming moves from outside into our warehouse
            in_moves_all = self.env['stock.move'].sudo().search([
                ('product_id', '=', product.id),
                ('state', '=', 'done'),
                ('date', '>=', start_dt),
                ('date', '<=', end_dt),
                ('location_id', 'not in', location_ids),
                ('location_dest_id', 'in', location_ids),
            ])

            in_qty = sum(in_moves_all.mapped('quantity'))
            in_value = sum(in_moves_all.mapped('value'))
            
            out_qty = sum(out_moves_all.mapped('quantity'))
            out_value = abs(sum(out_moves_all.mapped('value')))

            beginning_price = beginning_value / beginning_qty if beginning_qty else 0.0
            in_price = in_value / in_qty if in_qty else 0.0
            out_price = out_value / out_qty if out_qty else 0.0
            average_cost = ending_value / ending_qty if ending_qty else 0.0

            # Skip products with no activity and no stock
            if not any([beginning_qty, ending_qty, in_qty, out_qty]):
                continue

            lines_data.append({
                'product_id': product.id,
                'default_code': product.default_code or '',
                'category_id': product.categ_id.id,
                'product_uom_id': product.uom_id.id,
                
                'beginning_qty': beginning_qty,
                'beginning_price': beginning_price,
                'beginning_value': beginning_value,
                
                'in_qty': in_qty,
                'in_price': in_price,
                'in_value': in_value,
                
                'out_qty': out_qty,
                'out_price': out_price,
                'out_value': out_value,
                
                'ending_qty': ending_qty,
                'average_cost': average_cost,
                'ending_value': ending_value,
            })

        return lines_data

    def _prepare_report_lines(self):
        self.ensure_one()
        self.line_ids.unlink()
        lines_data = self._get_report_data()
        for data in lines_data:
            data['wizard_id'] = self.id
            self.env['sh.stock.valuation.report.line'].create(data)
        return True

    def action_view_report(self):
        self.ensure_one()
        self._prepare_report_lines()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_print_pdf(self):
        self.ensure_one()
        self._prepare_report_lines()
        url = f'/my/stock_valuation/{self.id}'
        return {
            'type': 'ir.actions.act_url',
            'url': url,
            'target': 'new',
        }

    def action_print_xls(self):
        self.ensure_one()
        lines_data = self._get_report_data()
        data = {
            'form': self.read(['start_date', 'end_date', 'company_id', 'warehouse_id', 'group_by', 'product_ids'])[0],
            'lines': lines_data,
        }
        return {
            'type': 'ir.actions.report',
            'data': {
                'model': 'sh.stock.valuation.report.wizard',
                'options': json.dumps(data, default=str),
                'output_format': 'xlsx',
                'report_name': 'Stock Valuation Report',
            },
            'report_type': 'xlsx',
        }

    @api.model
    def get_xlsx_report(self, data, response):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Stock Valuation')

        # Colors & Fonts for Premium Aesthetics
        title_format = workbook.add_format({
            'bold': True,
            'font_name': 'Segoe UI',
            'font_size': 16,
            'align': 'center',
            'valign': 'vcenter',
            'font_color': '#1F4E79'
        })
        info_format = workbook.add_format({
            'font_name': 'Segoe UI',
            'font_size': 10,
            'font_color': '#595959',
            'align': 'left'
        })
        header_format = workbook.add_format({
            'bold': True,
            'font_name': 'Segoe UI',
            'font_size': 10,
            'align': 'center',
            'valign': 'vcenter',
            'border': 1,
            'border_color': '#D9D9D9',
            'bg_color': '#1F4E79',
            'font_color': '#FFFFFF'
        })
        text_format = workbook.add_format({
            'font_name': 'Segoe UI',
            'font_size': 10,
            'border': 1,
            'border_color': '#E0E0E0',
            'align': 'left'
        })
        number_format = workbook.add_format({
            'font_name': 'Segoe UI',
            'font_size': 10,
            'border': 1,
            'border_color': '#E0E0E0',
            'align': 'right',
            'num_format': '#,##0.00'
        })
        total_format = workbook.add_format({
            'bold': True,
            'font_name': 'Segoe UI',
            'font_size': 10,
            'border': 1,
            'border_color': '#D9D9D9',
            'align': 'right',
            'num_format': '#,##0.00',
            'bg_color': '#F2F2F2'
        })
        total_text_format = workbook.add_format({
            'bold': True,
            'font_name': 'Segoe UI',
            'font_size': 10,
            'border': 1,
            'border_color': '#D9D9D9',
            'align': 'left',
            'bg_color': '#F2F2F2'
        })

        # Report Title
        sheet.merge_range('A1:L1', _('STOCK VALUATION REPORT'), title_format)
        sheet.set_row(0, 35)

        # Period and metadata details
        form = data.get('form', {})
        sheet.write('A3', _('Period: %(start)s to %(end)s') % {'start': form.get('start_date', ''), 'end': form.get('end_date', '')}, info_format)
        
        company_name = form.get('company_id', [False, ''])
        company_name = company_name[1] if isinstance(company_name, list) else ''
        
        warehouse_name = form.get('warehouse_id', [False, ''])
        warehouse_name = warehouse_name[1] if isinstance(warehouse_name, list) else _('All Warehouses')
        
        sheet.write('A4', _('Company: %(company)s | Warehouse: %(warehouse)s') % {'company': company_name, 'warehouse': warehouse_name}, info_format)

        # Set headers
        row = 6
        headers = [
            '#', _('Default Code'), _('Product Name'), _('Category'),
            _('Opening Stock - Qty'), _('Opening Stock - Cost'), _('Opening Stock - Value'),
            _('Inward - Qty'), _('Inward - Cost'), _('Inward - Value'),
            _('Outward - Qty'), _('Outward - Cost'), _('Outward - Value'),
            _('Closing Stock - Qty'), _('Closing Stock - Cost'), _('Closing Stock - Value')
        ]
        for col, header in enumerate(headers):
            sheet.write(row, col, header, header_format)
        sheet.set_row(row, 25)

        # Column widths
        sheet.set_column(0, 0, 5)   # #
        sheet.set_column(1, 1, 15)  # Default Code
        sheet.set_column(2, 2, 43)  # Product (Increased width to compensate for UoM)
        sheet.set_column(3, 3, 20)  # Category
        sheet.set_column(4, 15, 15) # Numeric columns

        lines = data.get('lines', [])
        row += 1

        totals = {
            'beginning_qty': 0.0,
            'beginning_value': 0.0,
            'in_qty': 0.0,
            'in_value': 0.0,
            'out_qty': 0.0,
            'out_value': 0.0,
            'ending_qty': 0.0,
            'ending_value': 0.0
        }

        for idx, line in enumerate(lines, 1):
            product = self.env['product.product'].browse(line.get('product_id'))
            category = self.env['product.category'].browse(line.get('category_id'))
            sheet.write(row, 0, idx, text_format)
            sheet.write(row, 1, line.get('default_code', ''), text_format)
            sheet.write(row, 2, product.name or '', text_format)
            sheet.write(row, 3, category.display_name or '', text_format)
            
            sheet.write(row, 4, line.get('beginning_qty', 0.0), number_format)
            sheet.write(row, 5, line.get('beginning_price', 0.0), number_format)
            sheet.write(row, 6, line.get('beginning_value', 0.0), number_format)
            
            sheet.write(row, 7, line.get('in_qty', 0.0), number_format)
            sheet.write(row, 8, line.get('in_price', 0.0), number_format)
            sheet.write(row, 9, line.get('in_value', 0.0), number_format)
            
            sheet.write(row, 10, line.get('out_qty', 0.0), number_format)
            sheet.write(row, 11, line.get('out_price', 0.0), number_format)
            sheet.write(row, 12, line.get('out_value', 0.0), number_format)
            
            sheet.write(row, 13, line.get('ending_qty', 0.0), number_format)
            sheet.write(row, 14, line.get('average_cost', 0.0), number_format)
            sheet.write(row, 15, line.get('ending_value', 0.0), number_format)

            totals['beginning_qty'] += line.get('beginning_qty', 0.0)
            totals['beginning_value'] += line.get('beginning_value', 0.0)
            totals['in_qty'] += line.get('in_qty', 0.0)
            totals['in_value'] += line.get('in_value', 0.0)
            totals['out_qty'] += line.get('out_qty', 0.0)
            totals['out_value'] += line.get('out_value', 0.0)
            totals['ending_qty'] += line.get('ending_qty', 0.0)
            totals['ending_value'] += line.get('ending_value', 0.0)

            row += 1

        # Totals row
        sheet.write(row, 0, '', total_text_format)
        sheet.write(row, 1, _('TOTAL'), total_text_format)
        sheet.write(row, 2, '', total_text_format)
        sheet.write(row, 3, '', total_text_format)
        
        sheet.write(row, 4, totals['beginning_qty'], total_format)
        sheet.write(row, 5, '', total_format)
        sheet.write(row, 6, totals['beginning_value'], total_format)
        
        sheet.write(row, 7, totals['in_qty'], total_format)
        sheet.write(row, 8, '', total_format)
        sheet.write(row, 9, totals['in_value'], total_format)
        
        sheet.write(row, 10, totals['out_qty'], total_format)
        sheet.write(row, 11, '', total_format)
        sheet.write(row, 12, totals['out_value'], total_format)
        
        sheet.write(row, 13, totals['ending_qty'], total_format)
        sheet.write(row, 14, '', total_format)
        sheet.write(row, 15, totals['ending_value'], total_format)
        sheet.set_row(row, 22)

        workbook.close()
        output.seek(0)
        response.stream.write(output.read())
        output.close()


class ShStockValuationReportLine(models.TransientModel):
    _name = 'sh.stock.valuation.report.line'
    _description = 'Stock Valuation Report Line'

    wizard_id = fields.Many2one('sh.stock.valuation.report.wizard', ondelete='cascade', required=True)
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    default_code = fields.Char('Default Code', readonly=True)
    category_id = fields.Many2one('product.category', string='Category', readonly=True)
    product_uom_id = fields.Many2one('uom.uom', string='UoM', readonly=True)
    
    beginning_qty = fields.Float('Opening Stock - Qty', readonly=True, digits='Product Unit')
    beginning_price = fields.Float('Opening Stock - Cost', readonly=True, digits='Product Price')
    beginning_value = fields.Float('Opening Stock - Value', readonly=True, digits='Product Price')
    
    in_qty = fields.Float('Inward - Qty', readonly=True, digits='Product Unit')
    in_price = fields.Float('Inward - Cost', readonly=True, digits='Product Price')
    in_value = fields.Float('Inward - Value', readonly=True, digits='Product Price')
    
    out_qty = fields.Float('Outward - Qty', readonly=True, digits='Product Unit')
    out_price = fields.Float('Outward - Cost', readonly=True, digits='Product Price')
    out_value = fields.Float('Outward - Value', readonly=True, digits='Product Price')
    
    ending_qty = fields.Float('Closing Stock - Qty', readonly=True, digits='Product Unit')
    average_cost = fields.Float('Closing Stock - Cost', readonly=True, digits='Product Price')
    ending_value = fields.Float('Closing Stock - Value', readonly=True, digits='Product Price')
    
    currency_id = fields.Many2one('res.currency', related='wizard_id.currency_id')
