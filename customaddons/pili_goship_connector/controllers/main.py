import json

from odoo import http
from odoo.http import request
from odoo.tools import str2bool

from odoo.addons.website_sale.controllers.main import WebsiteSale


class WebsiteSaleGoship(WebsiteSale):

    def _get_vietnam_country(self):
        return (
            request.env.ref("base.vn", raise_if_not_found=False)
            or request.env["res.country"].sudo().search([("code", "=", "VN")], limit=1)
        )

    def _m2o_id(self, value):
        if not value:
            return False
        if hasattr(value, "id"):
            return value.id
        if isinstance(value, (list, tuple)):
            value = value[0] if value else False
        try:
            return int(value)
        except (TypeError, ValueError):
            return False

    def _model_exists(self, model_name):
        try:
            request.env[model_name]
        except KeyError:
            return False
        return True

    def _empty_recordset(self, model_name):
        return request.env[model_name] if self._model_exists(model_name) else []

    def _partner_field_id(self, partner_sudo, field_name):
        if not partner_sudo or field_name not in partner_sudo._fields:
            return False
        return partner_sudo[field_name].id

    def _ensure_address_directory_for_state(self, state_id=False):
        if not self._model_exists('res.district') or not self._model_exists('mobile.address.api'):
            return
        domain = [('province_id', '=', int(state_id))] if state_id else []
        if request.env['res.district'].sudo().search_count(domain):
            return
        request.env['mobile.address.api'].sudo().sync_dvhcvn()

    def _normalized_vn_state_name(self, state):
        if not state or not self._model_exists('mobile.address.api'):
            return ""
        return request.env['mobile.address.api'].sudo()._normalize_vn_place_name(state.name)

    def _canonical_state_for(self, state):
        if not state or not state.exists() or not self._model_exists('res.district'):
            return state
        normalized_name = self._normalized_vn_state_name(state)
        if not normalized_name:
            return state
        vn_country = self._get_vietnam_country()
        candidates = request.env['res.country.state'].sudo().search([
            ('country_id', '=', vn_country.id),
        ]) if vn_country else request.env['res.country.state'].sudo()
        same_name_states = candidates.filtered(
            lambda candidate: self._normalized_vn_state_name(candidate) == normalized_name
        )
        if not same_name_states:
            return state
        return sorted(
            same_name_states,
            key=lambda candidate: (
                request.env['res.district'].sudo().search_count([
                    ('province_id', '=', candidate.id),
                ]),
                bool(candidate.code),
                -candidate.id,
            ),
            reverse=True,
        )[0]

    def _canonical_country_states(self, country):
        states = country.state_ids if country else request.env['res.country.state']
        if not states or not self._model_exists('mobile.address.api'):
            return states
        canonical_by_name = {}
        for state in states:
            normalized_name = self._normalized_vn_state_name(state)
            if not normalized_name:
                canonical_by_name[state.id] = state
                continue
            canonical = self._canonical_state_for(state)
            canonical_by_name[normalized_name] = canonical
        return request.env['res.country.state'].sudo().browse(
            [state.id for state in canonical_by_name.values()]
        ).sorted('name')

    def _ensure_billing_equals_delivery(self, order_sudo):
        """Always mirror billing address to the selected delivery address."""
        if (
            order_sudo
            and order_sudo.partner_shipping_id
            and order_sudo.partner_invoice_id != order_sudo.partner_shipping_id
        ):
            order_sudo.sudo().write({
                'partner_invoice_id': order_sudo.partner_shipping_id.id,
            })

    def _check_addresses(self, order_sudo):
        """Let /shop/checkout render when the active shipping address is incomplete.

        Odoo's default redirects straight back to /shop/address?partner_id=…, so the
        "Trở lại" link on the address form appears to do nothing. Users should still
        reach the delivery step to pick another saved address. Completeness is enforced
        again on /shop/payment.
        """
        path = (request.httprequest.path or '').rstrip('/')
        if path == '/shop/checkout':
            if order_sudo._is_anonymous_cart():
                return request.redirect('/shop/address')
            return None
        redirection = super()._check_addresses(order_sudo)
        if redirection and path == '/shop/payment':
            request.session['pili_address_incomplete_notice'] = (
                'Địa chỉ giao hàng chưa đầy đủ. '
                'Vui lòng bổ sung Tỉnh/TP, Quận/Huyện và Phường/Xã.'
            )
        return redirection

    def _prepare_checkout_page_values(self, order_sudo, **kwargs):
        values = super()._prepare_checkout_page_values(order_sudo, **kwargs)
        self._ensure_billing_equals_delivery(order_sudo)
        values['use_delivery_as_billing'] = True
        delivery_partner_sudo = order_sudo.partner_shipping_id
        delivery_address_complete = (
            order_sudo.only_services
            or not order_sudo._has_deliverable_products()
            or self._check_delivery_address(delivery_partner_sudo)
        )
        values['pili_delivery_address_complete'] = delivery_address_complete
        values['pili_delivery_address_edit_url'] = (
            f'/shop/address?partner_id={delivery_partner_sudo.id}&address_type=delivery'
            if delivery_partner_sudo and not delivery_address_complete
            else False
        )
        return values

    @http.route(
        '/shop/checkout', type='http', methods=['GET'], auth='public', website=True, sitemap=False,
    )
    def shop_checkout(self, try_skip_step=None, **query_params):
        """Checkout with GoShip shipping instead of Odoo delivery carriers."""
        try_skip_step = str2bool(try_skip_step or 'false')
        order_sudo = request.cart
        request.session['sale_last_order_id'] = order_sudo.id

        if redirection := self._check_cart_and_addresses(order_sudo):
            return redirection

        self._ensure_billing_equals_delivery(order_sudo)

        checkout_page_values = self._prepare_checkout_page_values(
            order_sudo, **query_params,
        )

        can_skip_delivery = True
        if order_sudo._has_deliverable_products():
            can_skip_delivery = False
            checkout_page_values['delivery_methods'] = request.env[
                'delivery.carrier'
            ].sudo()

        checkout_page_values.update(
            request.website._get_checkout_step_values(),
        )
        if try_skip_step and can_skip_delivery:
            return request.redirect(
                checkout_page_values['next_website_checkout_step_href'],
            )

        return request.render('website_sale.checkout', checkout_page_values)

    def _get_default_country(self, order_sudo=False, **kwargs):
        return self._get_vietnam_country() or super()._get_default_country(
            order_sudo=order_sudo, **kwargs,
        )

    def _prepare_address_form_values(self, *args, **kwargs):
        values = super()._prepare_address_form_values(*args, **kwargs)
        values['pili_address_incomplete_notice'] = request.session.pop(
            'pili_address_incomplete_notice', None,
        )

        partner_sudo = values.get('partner_sudo')
        vn_country = self._get_vietnam_country()
        country = values.get('country')
        if vn_country and (
            not country
            or not country.code
            or (not partner_sudo and country.code != "VN")
        ):
            values["country"] = vn_country
            values["country_states"] = self._canonical_country_states(vn_country)
        elif country:
            values["country_states"] = self._canonical_country_states(country)

        state_id = values.get('state_id') or self._partner_field_id(
            partner_sudo, 'state_id',
        )
        if state_id:
            canonical_state = self._canonical_state_for(
                request.env['res.country.state'].sudo().browse(int(state_id)).exists(),
            )
            state_id = canonical_state.id if canonical_state else state_id
        district_id = values.get('district_id') or self._partner_field_id(
            partner_sudo, 'district_id',
        )

        district_ids = self._empty_recordset('res.district')
        if state_id and self._model_exists('res.district'):
            self._ensure_address_directory_for_state(state_id)
            district_ids = request.env['res.district'].sudo().search(
                [('province_id', '=', int(state_id))], order='name',
            )

        ward_ids = self._empty_recordset('res.ward')
        if district_id and self._model_exists('res.ward'):
            ward_ids = request.env['res.ward'].sudo().search(
                [('district_id', '=', int(district_id))], order='name',
            )

        values.update({
            'district_ids': district_ids,
            'ward_ids': ward_ids,
            'district_id': district_id,
            'ward_id': values.get('ward_id') or self._partner_field_id(
                partner_sudo, 'ward_id',
            ),
            'use_delivery_as_billing': True,
        })
        return values

    def _get_mandatory_address_fields(self, country_sudo):
        fields = super()._get_mandatory_address_fields(country_sudo)
        if country_sudo and country_sudo.code == "VN":
            fields |= {"district_id", "ward_id"}
        return fields

    def _validate_address_values(
        self,
        address_values,
        partner_sudo,
        address_type,
        use_delivery_as_billing,
        required_fields,
        **kwargs,
    ):
        invalid_fields, missing_fields, error_messages = super()._validate_address_values(
            address_values,
            partner_sudo,
            address_type,
            use_delivery_as_billing,
            required_fields,
            **kwargs,
        )

        state_id = self._m2o_id(address_values.get("state_id")) or self._partner_field_id(
            partner_sudo, "state_id",
        )
        district_id = self._m2o_id(
            address_values.get("district_id"),
        ) or self._partner_field_id(partner_sudo, "district_id")
        ward_id = self._m2o_id(address_values.get("ward_id")) or self._partner_field_id(
            partner_sudo, "ward_id",
        )

        if state_id and district_id and self._model_exists("res.district"):
            district = request.env["res.district"].sudo().browse(district_id).exists()
            if not district or district.province_id.id != state_id:
                invalid_fields.add("district_id")
                error_messages.append(
                    "Quận / Huyện không thuộc Tỉnh / Thành phố đã chọn.",
                )

        if district_id and ward_id and self._model_exists("res.ward"):
            ward = request.env["res.ward"].sudo().browse(ward_id).exists()
            if not ward or ward.district_id.id != district_id:
                invalid_fields.add("ward_id")
                error_messages.append(
                    "Phường / Xã không thuộc Quận / Huyện đã chọn.",
                )

        return invalid_fields, missing_fields, error_messages

    def _coerce_goship_address_form(self, form_data):
        vn_country = self._get_vietnam_country()
        if vn_country and not form_data.get("country_id"):
            form_data["country_id"] = str(vn_country.id)

        state_id = form_data.get("state_id")
        if state_id and str(state_id).isdigit():
            state = request.env["res.country.state"].sudo().browse(int(state_id)).exists()
            if state:
                form_data["city"] = state.name

    @http.route(
        '/shop/address/submit', type='http', methods=['POST'], auth='public',
        website=True, sitemap=False,
    )
    def shop_address_submit(
        self,
        partner_id=None,
        address_type='billing',
        use_delivery_as_billing=None,
        callback=None,
        **form_data,
    ):
        self._coerce_goship_address_form(form_data)
        set_as_default = str2bool(form_data.get('set_as_default', 'true'))
        order_sudo = request.cart
        previous_shipping_id = (
            order_sudo.partner_shipping_id.id if order_sudo and order_sudo.partner_shipping_id else False
        )
        if order_sudo and order_sudo._has_deliverable_products():
            if address_type == 'delivery':
                use_delivery_as_billing = 'true'
        response = super().shop_address_submit(
            partner_id=partner_id,
            address_type=address_type,
            use_delivery_as_billing=use_delivery_as_billing,
            callback=callback,
            **form_data,
        )
        if not order_sudo or set_as_default:
            return response

        feedback = json.loads(response)
        if feedback.get('redirectUrl') and previous_shipping_id:
            order_sudo._update_address(previous_shipping_id, ['partner_shipping_id'])
            self._ensure_billing_equals_delivery(order_sudo)
        return json.dumps(feedback)

    @http.route('/shop/update_address', type='jsonrpc', auth='public', website=True)
    def shop_update_address(self, partner_id, address_type='billing', **kw):
        result = super().shop_update_address(partner_id, address_type=address_type, **kw)
        order_sudo = request.cart
        if order_sudo and address_type == 'delivery':
            self._ensure_billing_equals_delivery(order_sudo)
        return result

    @http.route(
        ['/shop/get_districts'], type='jsonrpc', auth="public", methods=['POST'], website=True,
    )
    def get_districts(self, state_id, **kw):
        if not str(state_id or "").isdigit() or not self._model_exists('res.district'):
            return []
        self._ensure_address_directory_for_state(state_id)
        state = request.env['res.country.state'].sudo().browse(int(state_id)).exists()
        canonical_state = self._canonical_state_for(state)
        state_id = canonical_state.id if canonical_state else int(state_id)
        return request.env['res.district'].sudo().search_read(
            [('province_id', '=', int(state_id))], ['id', 'name'], order='name',
        )

    @http.route(
        ['/shop/get_wards'], type='jsonrpc', auth="public", methods=['POST'], website=True,
    )
    def get_wards(self, district_id, **kw):
        if not str(district_id or "").isdigit() or not self._model_exists('res.ward'):
            return []
        return request.env['res.ward'].sudo().search_read(
            [('district_id', '=', int(district_id))], ['id', 'name'], order='name',
        )

    @http.route(
        ['/shop/goship/rates'], type='jsonrpc', auth="public", methods=['POST'], website=True,
    )
    def goship_rates(self, **kw):
        order = request.cart
        if not order:
            return {'error': 'Không có đơn hàng'}

        client = request.env['pili.goship.client'].sudo()
        return client.get_rates_direct(order)

    def _goship_order_summary_values(self, order):
        Monetary = request.env['ir.qweb.field.monetary']
        currency = order.currency_id
        return {
            'amount_delivery': Monetary.value_to_html(
                order.amount_delivery, {'display_currency': currency},
            ),
            'amount_untaxed': Monetary.value_to_html(
                order.amount_untaxed, {'display_currency': currency},
            ),
            'amount_tax': Monetary.value_to_html(
                order.amount_tax, {'display_currency': currency},
            ),
            'amount_total': Monetary.value_to_html(
                order.amount_total, {'display_currency': currency},
            ),
        }

    @http.route(
        ['/shop/goship/set_rate'], type='jsonrpc', auth="public", methods=['POST'], website=True,
    )
    def goship_set_rate(self, rate_key, snapshot, fee, **kw):
        order = request.cart
        if not order:
            return {'error': 'Không có đơn hàng', 'success': False}

        snapshot_fee = snapshot.get('fee') if isinstance(snapshot, dict) else None
        if snapshot_fee is not None and float(snapshot_fee) != float(fee):
            return {'error': 'Fee mismatch', 'success': False}

        order.sudo().write({
            'pili_goship_shipping_rate_key': rate_key,
            'carrier_id': False,
        })
        order.sudo().write_pili_goship_rate_snapshot(snapshot)

        order.sudo().order_line.filtered('is_delivery').unlink()

        delivery_product = request.env.ref(
            'delivery.product_product_delivery', raise_if_not_found=False,
        )
        if delivery_product:
            verified_fee = (
                float(snapshot_fee) if snapshot_fee is not None else float(fee)
            )
            service_name = (
                snapshot.get('serviceName', 'GoShip Delivery')
                if isinstance(snapshot, dict) else 'GoShip Delivery'
            )
            order.sudo().write({
                'order_line': [(0, 0, {
                    'product_id': delivery_product.id,
                    'is_delivery': True,
                    'price_unit': verified_fee,
                    'name': service_name,
                })],
            })

        summary = self._goship_order_summary_values(order)
        return {'success': True, **summary}
