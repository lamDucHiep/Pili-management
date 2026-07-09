"""
End-to-end test of pili_goship_connector module.

Test 1: Auto-create on confirm with valid gateway response
Test 2: Auto-create on confirm with gateway error
Test 3: Idempotency (confirm twice should not create duplicates)
Test 4: Manual retry button
Test 5: Parse rate key from client_order_ref (with double-prefix legacy format)
"""
import unittest
from contextlib import contextmanager

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestPiliGoshipConnector(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.SaleOrder = cls.env['sale.order']
        cls.Partner = cls.env['res.partner']
        cls.Product = cls.env['product.product']
        cls.Shipment = cls.env['pili.goship.shipment']
        cls.ShipmentClient = cls.env['pili.goship.client']
        cls.Param = cls.env['ir.config_parameter'].sudo()

        # Setup config so client doesn't bail out
        cls.Param.set_param('pili_goship_connector.gateway_base_url', 'http://test-gateway:3002')
        cls.Param.set_param('pili_goship_connector.internal_token', 'test-token-abc123')

        # Create test partner
        cls.partner = cls.Partner.create({
            'name': 'Test Customer',
            'email': 'test@example.com',
        })

        # Create test product
        cls.product = cls.Product.create({
            'name': 'Test Product',
            'list_price': 100,
            'type': 'consu',
        })

    def _create_sale_order(
        self,
        state='draft',
        client_order_ref=None,
        rate_key_value=None,
    ):
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100,
            })],
        })
        if state == 'sale':
            order.action_confirm()
        if client_order_ref is not None:
            order.write({'client_order_ref': client_order_ref})
        if (
            rate_key_value is not None
            and 'pili_goship_shipping_rate_key' in order._fields
        ):
            order.write({'pili_goship_shipping_rate_key': rate_key_value})
        return order

    def test_01_parse_rate_key_from_pili_field(self):
        """Test rate key is extracted from the dedicated field when present."""
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100,
            })],
            'pili_goship_shipping_rate_key': 'MTJfMTdfMTU2Mw==',
        })
        key = self.Shipment._extract_shipping_rate_key(order)
        self.assertEqual(key, 'rate:MTJfMTdfMTU2Mw==')

    def test_02_parse_rate_key_from_client_order_ref(self):
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100,
            })],
            'client_order_ref': 'GoShip | GHTK | Tiết kiệm | rate:MTJfMTdfMTU2Mw==',
        })
        key = self.Shipment._extract_shipping_rate_key(order)
        self.assertEqual(key, 'rate:MTJfMTdfMTU2Mw==')

    def test_03_parse_rate_key_double_prefix_legacy(self):
        """Old gateway code wrote 'rate:rate:XYZ' — parser must handle it."""
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100,
            })],
            'client_order_ref': (
                'GoShip | GHTK | Tiết kiệm | rate:rate:MTJfMTdfMTU2Mw=='
            ),
        })
        key = self.Shipment._extract_shipping_rate_key(order)
        self.assertEqual(key, 'rate:MTJfMTdfMTU2Mw==')

    def test_04_parse_rate_key_from_note(self):
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100,
            })],
            'note': '<p>GoShip | rate:ABC==</p>',
        })
        key = self.Shipment._extract_shipping_rate_key(order)
        self.assertEqual(key, 'rate:ABC==')

    def test_05_parse_rate_key_missing(self):
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100,
            })],
            'client_order_ref': 'no rate key here',
        })
        key = self.Shipment._extract_shipping_rate_key(order)
        self.assertFalse(key)

    @contextmanager
    def _mock_client_ok(
        self,
        tracking='TRACK123',
        carrier='GHTK',
        service='Tiết kiệm',
        fee=44050,
    ):
        response = {
            'ok': True,
            'status': 200,
            'body': '{}',
            'data': {
                'success': True,
                'data': {
                    'order_id': 1,
                    'order_name': 'S00001',
                    'order_state': 'sale',
                    'picking_id': 1,
                    'picking_name': 'WH/OUT/00001',
                    'shipping_rate_key': 'rate:MTJfMTdfMTU2Mw==',
                    'shipment': {
                        'id': 'SH12345',
                        'code': 'SH12345',
                        'tracking_number': tracking,
                        'carrier': carrier,
                        'carrier_short_name': 'ghtk',
                        'carrier_logo': 'https://example.com/logo.png',
                        'service_name': service,
                        'fee': fee,
                        'status': 'created',
                        'status_text': 'Đã tạo vận đơn',
                        'raw': {'id': 'SH12345'},
                    },
                },
            },
        }
        # Patch the registry-level method so the call from anywhere in the
        # request path uses our mock.
        Client = self.registry.get('pili.goship.client')
        original = Client.create_shipment
        Client.create_shipment = lambda *a, **kw: response
        try:
            yield
        finally:
            Client.create_shipment = original

    @contextmanager
    def _mock_client_error(self, error='Gateway unreachable', status=502):
        response = {'ok': False, 'status': status, 'body': None, 'error': error}
        Client = self.registry.get('pili.goship.client')
        original = Client.create_shipment
        Client.create_shipment = lambda *a, **kw: response
        try:
            yield
        finally:
            Client.create_shipment = original

    def test_10_auto_create_on_confirm_success(self):
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | Tiết kiệm | rate:MTJfMTdfMTU2Mw==',
        )
        # Order is still draft, so confirm and assert auto-create
        with self._mock_client_ok():
            order.action_confirm()
        order.invalidate_recordset()
        self.assertEqual(order.state, 'sale')
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(shipments), 1)
        s = shipments[0]
        self.assertEqual(s.state, 'created')
        self.assertEqual(s.tracking_code, 'TRACK123')
        self.assertEqual(s.carrier, 'GHTK')
        self.assertEqual(s.service_name, 'Tiết kiệm')
        self.assertEqual(s.fee, 44050)
        self.assertEqual(s.created_via, 'auto_confirm')

    def test_11_auto_create_on_confirm_gateway_error(self):
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | Tiết kiệm | rate:MTJfMTdfMTU2Mw==',
        )
        with self._mock_client_error(error='GoShip 500', status=500):
            order.action_confirm()
        order.invalidate_recordset()
        # Confirm must NOT be blocked by GoShip failure
        self.assertEqual(order.state, 'sale')
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(shipments), 1)
        s = shipments[0]
        self.assertEqual(s.state, 'failed')
        self.assertIn('GoShip 500', s.error_message)
        # Sale order fields are populated via the computed last_status
        self.assertEqual(order.pili_goship_last_status, 'failed')

    def test_12_idempotency_on_double_confirm(self):
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | Tiết kiệm | rate:MTJfMTdfMTU2Mw==',
        )
        with self._mock_client_ok():
            order.action_confirm()
        # Order is already 'sale'. Calling action_confirm again on a confirmed
        # order raises UserError in Odoo 19; instead test the retry path which
        # should NOT create a duplicate created record.
        with self._mock_client_ok(tracking='TRACK999'):
            order.action_create_pili_goship_shipment()
        order.invalidate_recordset()
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        # First confirm: 1 created. Manual retry after create: no duplicate.
        self.assertEqual(len(shipments.filtered(lambda s: s.state == 'created')), 1)
        self.assertEqual(
            shipments.filtered(lambda s: s.state == 'created').tracking_code,
            'TRACK123',
        )

    def test_13_manual_retry_after_failure(self):
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | Tiết kiệm | rate:MTJfMTcfMTU2Mw==',
        )
        with self._mock_client_error():
            order.action_confirm()
        # Simulate fix and manual retry
        with self._mock_client_ok(tracking='TRACK_RETRY'):
            order.action_create_pili_goship_shipment()
        order.invalidate_recordset()
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        created = shipments.filtered(lambda s: s.state == 'created')
        self.assertEqual(len(created), 1)
        self.assertEqual(created.tracking_code, 'TRACK_RETRY')
        self.assertEqual(created.created_via, 'manual_retry')

    def test_14_no_rate_key_in_order(self):
        """Order confirmed without a rate key still creates a failed shipment."""
        order = self._create_sale_order(state='draft', client_order_ref='no rate key')
        with self._mock_client_error(error='No shipping rate key', status=400):
            order.action_confirm()
        order.invalidate_recordset()
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(shipments), 1)
        self.assertEqual(shipments.state, 'failed')

    def test_15_draft_order_not_auto_created(self):
        order = self._create_sale_order(state='draft', client_order_ref='rate:XYZ')
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(shipments), 0)

    # ------------------------------------------------------------------
    # New tests for apply_external_status, refresh, toggle, find_by_code
    # ------------------------------------------------------------------

    @contextmanager
    def _mock_client_get_status(
        self,
        status='picking_up',
        status_text='Đang lấy hàng',
        tracking='TRACK_NEW',
    ):
        response = {
            'ok': True,
            'status': 200,
            'body': '{}',
            'data': {
                'success': True,
                'data': {
                    'shipment': {
                        'code': 'SH12345',
                        'status': status,
                        'status_text': status_text,
                        'tracking_number': tracking,
                        'carrier': 'GHTK',
                        'carrier_logo': 'https://example.com/logo.png',
                        'fee': 44050,
                    },
                },
            },
        }
        Client = self.registry.get('pili.goship.client')
        original_create = Client.create_shipment
        original_get = getattr(Client, 'get_shipment_status', None)
        Client.get_shipment_status = lambda *a, **kw: response
        try:
            yield
        finally:
            Client.create_shipment = original_create
            if original_get is None:
                del Client.get_shipment_status
            else:
                Client.get_shipment_status = original_get

    def test_20_apply_external_status_updates_fields(self):
        """apply_external_status writes new status/tracking/carrier."""
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | Tiết kiệm | rate:MTJfMTdfMTU2Mw==',
        )
        with self._mock_client_ok(tracking='TRACK_INIT'):
            order.action_confirm()
        order.invalidate_recordset()
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        s = shipments.filtered(lambda sh: sh.state == 'created')[:1]
        self.assertTrue(bool(s))
        payload = {
            'status': 'delivering',
            'status_text': 'Đang giao hàng',
            'tracking_number': 'TRACK_UPDATED',
            'carrier': 'GHN',
            'carrier_logo': 'https://example.com/ghn.png',
        }
        result = s.apply_external_status(payload)
        self.assertTrue(result.get('updated'))
        s.invalidate_recordset()
        self.assertEqual(s.status, 'delivering')
        self.assertEqual(s.status_text, 'Đang giao hàng')
        self.assertEqual(s.tracking_code, 'TRACK_UPDATED')
        self.assertEqual(s.carrier, 'GHN')

    def test_21_apply_external_status_idempotent(self):
        """apply_external_status returns updated=False when nothing changed."""
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | Tiết kiệm | rate:MTJfMTdfMTU2Mw==',
        )
        with self._mock_client_ok(tracking='TRACK123', carrier='GHTK'):
            order.action_confirm()
        order.invalidate_recordset()
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        s = shipments.filtered(lambda sh: sh.state == 'created')[:1]
        result = s.apply_external_status({
            'status': s.status,
            'status_text': s.status_text,
            'tracking_number': s.tracking_code,
            'carrier': s.carrier,
        })
        self.assertFalse(result.get('updated'))

    def test_22_apply_external_status_normalizes_null_sentinels(self):
        """NULL/0/empty strings from XML-RPC are treated as 'no value'."""
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | rate:MTJfMTdfMTU2Mw==',
        )
        with self._mock_client_ok(tracking='TRACK123'):
            order.action_confirm()
        order.invalidate_recordset()
        s = self.Shipment.search([
            ('sale_order_id', '=', order.id),
            ('state', '=', 'created'),
        ])[:1]
        result = s.apply_external_status({
            'status': '',
            'status_text': 'NULL',
            'tracking_number': '0',
            'carrier': '',
        })
        self.assertFalse(result.get('updated'))

    def test_23_find_by_code_by_shipment_code(self):
        """find_by_code locates a shipment by its GoShip shipment code."""
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | rate:MTJfMTdfMTU2Mw==',
        )
        with self._mock_client_ok():
            order.action_confirm()
        order.invalidate_recordset()
        found = self.Shipment.find_by_code('SH12345')
        self.assertTrue(bool(found))
        self.assertEqual(found.sale_order_id.id, order.id)

    def test_24_find_by_code_fallback_tracking(self):
        """find_by_code falls back to tracking_code when shipment_code misses."""
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | rate:MTJfMTdfMTU2Mw==',
        )
        with self._mock_client_ok(tracking='TRACK999'):
            order.action_confirm()
        order.invalidate_recordset()
        found = self.Shipment.find_by_code(None, tracking='TRACK999')
        self.assertTrue(bool(found))

    def test_25_find_by_code_no_match(self):
        """find_by_code returns empty recordset when nothing matches."""
        found = self.Shipment.find_by_code('NONEXISTENT')
        self.assertFalse(bool(found))

    def test_26_refresh_status_via_mock_client(self):
        """action_refresh_status pulls status from gateway and updates record."""
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | rate:MTJfMTdfMTU2Mw==',
        )
        with self._mock_client_ok():
            order.action_confirm()
        order.invalidate_recordset()
        s = self.Shipment.search([
            ('sale_order_id', '=', order.id),
            ('state', '=', 'created'),
        ])[:1]
        with self._mock_client_get_status(
            status='delivered',
            status_text='Đã giao hàng',
        ):
            action = s.action_refresh_status()
        s.invalidate_recordset()
        self.assertEqual(s.status_text, 'Đã giao hàng')
        self.assertEqual(action['type'], 'ir.actions.client')
        self.assertEqual(action['params']['type'], 'success')

    def test_27_auto_create_toggle_off(self):
        """When auto_create is off, confirming an order does NOT create a shipment."""
        self.Param.set_param('pili_goship_connector.auto_create_on_confirm', 'false')
        order = self._create_sale_order(
            state='draft',
            client_order_ref='GoShip | GHTK | rate:MTJfMTdfMTU2Mw==',
        )
        # Manually mock to catch any unexpected calls
        with self._mock_client_ok():
            order.action_confirm()
        order.invalidate_recordset()
        self.assertEqual(order.state, 'sale')
        shipments = self.Shipment.search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(shipments), 0)
        # Restore default
        self.Param.set_param('pili_goship_connector.auto_create_on_confirm', 'true')

    def test_28_tracking_display_clean_null(self):
        """tracking_display shows 'Chưa có mã' for NULL/0/empty tracking on created."""
        order = self._create_sale_order()
        s = self.Shipment.create({
            'sale_order_id': order.id,
            'state': 'draft',
        })
        # Manually set tracking_code to the literal "NULL" sentinel
        s.tracking_code = 'NULL'
        s.state = 'created'
        s.invalidate_recordset()
        self.assertEqual(s.tracking_display, 'Chưa có mã')

    def test_29_tracking_display_real_code(self):
        """tracking_display passes through a real tracking code."""
        order = self._create_sale_order()
        s = self.Shipment.create({
            'sale_order_id': order.id,
            'state': 'draft',
        })
        s.tracking_code = 'GHTK123456789'
        s.state = 'created'
        s.invalidate_recordset()
        self.assertEqual(s.tracking_display, 'GHTK123456789')

    def test_30_runtime_config_is_bounded_to_gateway_user(self):
        self.Param.set_param('pili_goship_connector.gateway_user_id', self.env.user.id)
        self.Param.set_param('pili_goship_connector.enabled', 'true')
        self.Param.set_param('pili_goship_connector.api_token', 'secret-token')
        self.Param.set_param('pili_goship_connector.warehouse_phone', '0900000000')
        self.Param.set_param('pili_goship_connector.warehouse_street', '12 Test')
        self.Param.set_param('pili_goship_connector.warehouse_city', 'Hà Nội')
        self.Param.set_param('pili_goship_connector.warehouse_district', 'Ba Đình')

        config = self.env['res.config.settings'].get_pili_goship_runtime_config()
        self.assertTrue(config['configured'])
        self.assertTrue(config['enabled'])
        self.assertEqual(config['token'], 'secret-token')

        regular_user = new_test_user(
            self.env,
            login='goship-config-denied',
            groups='base.group_user',
        )
        with self.assertRaises(AccessError):
            self.env['res.config.settings'].with_user(
                regular_user,
            ).get_pili_goship_runtime_config()


if __name__ == '__main__':
    unittest.main()
