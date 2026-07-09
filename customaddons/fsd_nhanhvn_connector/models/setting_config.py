# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError
import requests
import json

class SettingConfig(models.Model):
    _name = 'setting.config'
    _description = 'Setting'

    name = fields.Char(string="Configuration Name", required=True)
    active = fields.Boolean(string="Active", default=True)

    api_url_base = fields.Char(string="API URL Base", required=True, default="https://open.nhanh.vn/api")
    app_id = fields.Char(string="Application ID", required=True)
    secret_key = fields.Char(string="Secret Key", required=True)
    business_id = fields.Char(string="Business ID", required=True)

    access_token = fields.Char(string="Access Token", required=True)
    access_token_expired = fields.Datetime(string='Token Expiry Date', copy=False)
    api_test_response = fields.Text(string="API Test Response")

    warehouse_mapping_ids = fields.One2many('nhanh.warehouse.mapping', 'backend_id', string='Warehouse Mapping')

    state = fields.Selection([
        ('draft', 'New'),
        ('confirmed', 'Confirmed'),
        ('failed', 'Connection Failed')
    ], default='draft', string='Connection Status', readonly=True)


    def action_test_fetch_products_v3(self):
        self.ensure_one()
        base_url = self.api_url_base.rstrip('/')
        url = f"{base_url}/product/list?appId={self.app_id}&businessId={self.business_id}"

        headers = {
            "Authorization": self.access_token,
            "Content-Type": "application/json"
        }
        body_payload = {
            "filters": {
                "status": [1, 2]
            },
            "paginator": {
                "size": 3,
                "sort": {"id": "desc"},
                "next": ""
            }
        }

        try:
            response = requests.post(url, json=body_payload, headers=headers, timeout=15)
            if response.status_code == 200:
                result = response.json()
                self.write({
                    'state': 'confirmed',
                    'api_test_response': _("CONNECTION SUCCESSFUL (HTTP 200)!\n\nRaw data returned from Nhanh.vn:\n%s") % json.dumps(result, ensure_ascii=False, indent=4)
                })
            else:
                self.write({
                    'state': 'failed',
                    'api_test_response': _("HTTP connection error %s\nError content: %s") % (response.status_code, response.text)
                })

        except requests.exceptions.RequestException as e:
            self.write({
                'state': 'failed',
                'api_test_response': _("Could not connect to Nhanh.vn server: %s") % str(e)
            })
            raise UserError(_("Network connection error when calling Nhanh.vn API!"))

    def action_sync_nhanh_depots(self):
        self.ensure_one()
        import requests
        base_url = self.api_url_base.rstrip('/')
        url = f"{base_url}/business/depot?appId={self.app_id}&businessId={self.business_id}"

        headers = {
            "Authorization": self.access_token,
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(url, json={}, headers=headers, timeout=15)
            if response.status_code != 200:
                raise UserError(_("Cannot connect to Nhanh.vn API. HTTP Status: %s") % response.status_code)

            result = response.json()
            if result.get('code') != 1:
                raise UserError(_("Nhanh error: %s") % result.get('messages', _('Could not retrieve warehouse list')))

            depots_data = result.get('data', [])
            WarehouseObj = self.env['stock.warehouse']

            wizard_lines = []

            for depot in depots_data:
                depot_id = str(depot.get('id'))
                depot_name = depot.get('name', '').strip()
                matched_warehouse_id = False
                status = 'Not Found'

                if depot_name:
                    warehouse = WarehouseObj.search([('name', 'ilike', depot_name)], limit=1)
                    if warehouse:
                        matched_warehouse_id = warehouse.id
                        status = 'Matched'

                wizard_lines.append((0, 0, {
                    'nhanh_depot_id': depot_id,
                    'nhanh_depot_name': depot_name,
                    'odoo_warehouse_id': matched_warehouse_id,
                    'status': status,
                    'is_selected': True
                }))

            wizard = self.env['nhanh.sync.depot.wizard'].create({
                'backend_id': self.id,
                'line_ids': wizard_lines
            })
            return {
                'name': _('Nhanh.vn Warehouse Mapping Preview'),
                'type': 'ir.actions.act_window',
                'res_model': 'nhanh.sync.depot.wizard',
                'view_mode': 'form',
                'res_id': wizard.id,
                'target': 'new',
            }
        except Exception as e:
            raise UserError(_("API execution error: %s") % str(e))

    def action_update_odoo_quant_from_nhanh(self):
        self.ensure_one()
        base_url = self.api_url_base.rstrip('/')
        url = f"{base_url}/product/list?appId={self.app_id}&businessId={self.business_id}"

        headers = {
            "Authorization": self.access_token,
            "Content-Type": "application/json"
        }

        body_payload = {
            "filters": {"status": [1, 2]},
            "paginator": {"size": 50, "sort": {"id": "desc"}, "next": ""}
        }

        try:
            response = requests.post(url, json=body_payload, headers=headers, timeout=15)
        except Exception as e:
            raise UserError(_("Cannot connect to Nhanh.vn system. Error details: %s") % str(e))

        if response.status_code != 200:
            raise UserError(_("Nhanh.vn API connection error: System returned HTTP code %s") % response.status_code)

        result = response.json()
        if result.get('code') != 1:
            raise UserError(_("Nhanh.vn rejected the request with message: %s") % result.get('messages', _('Unknown reason')))

        products_data = result.get('data', [])
        ProductObj = self.env['product.product']
        MappingObj = self.env['nhanh.warehouse.mapping']

        wizard_lines_data = []

        for p_data in products_data:
            barcode = p_data.get('barcode')
            nhanh_product_name = p_data.get('name')
            if not barcode:
                continue

            # 1. Tìm sản phẩm Odoo bằng Barcode
            odoo_product = ProductObj.search([('barcode', '=', barcode)], limit=1)

            inventory_node = p_data.get('inventory', {})
            depots_list = inventory_node.get('depots', [])

            for depot in depots_list:
                nhanh_depot_id = str(depot.get('id'))
                remain_qty = float(depot.get('remain', 0))

                # 2. Tìm cấu hình mapping kho để lấy thông tin tên kho Nhanh và kho Odoo
                mapping = MappingObj.search([
                    ('backend_id', '=', self.id),
                    ('nhanh_depot_id', '=', nhanh_depot_id)
                ], limit=1)

                is_selected = False
                status = _("Product not found")
                remain_qty_cur = 0.0
                odoo_product_id = False
                odoo_warehouse_id = False
                nhanh_depot_name = mapping.nhanh_depot_name if mapping else f"ID: {nhanh_depot_id}"

                if odoo_product:
                    odoo_product_id = odoo_product.id
                    if mapping and mapping.odoo_warehouse_id:
                        warehouse = mapping.odoo_warehouse_id
                        odoo_warehouse_id = warehouse.id
                        remain_qty_cur = odoo_product.with_context(location=warehouse.lot_stock_id.id).qty_available
                        status = "OK"
                        is_selected = True
                    else:
                        status = _("Warehouse mapping not configured")

                wizard_lines_data.append((0, 0, {
                    'is_selected': is_selected,
                    'barcode': barcode,
                    'nhanh_product_name': nhanh_product_name,
                    'remain_qty': remain_qty,
                    'nhanh_depot_id': nhanh_depot_id,
                    'nhanh_depot_name': nhanh_depot_name,
                    'remain_qty_cur': remain_qty_cur,
                    'status': status,
                    'odoo_product_id': odoo_product_id,
                    'odoo_warehouse_id': odoo_warehouse_id,
                }))

        if not wizard_lines_data:
            raise UserError(_("No valid product data returned from Nhanh.vn."))

        wizard = self.env['nhanh.sync.quant.wizard'].create({
            'line_ids': wizard_lines_data
        })

        return {
            'name': _('Preview inventory data from Nhanh.vn'),
            'type': 'ir.actions.act_window',
            'res_model': 'nhanh.sync.quant.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }
