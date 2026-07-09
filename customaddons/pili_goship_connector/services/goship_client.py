import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from odoo import api, models

_logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 15


class PiliGoshipClient(models.AbstractModel):
    _name = "pili.goship.client"
    _description = "HTTP client for the api-gateway GoShip integration"

    @api.model
    def _get_config(self):
        Param = self.env["ir.config_parameter"].sudo()
        base_url = Param.get_param("pili_goship_connector.gateway_base_url") or ""
        internal_token = (
            Param.get_param("pili_goship_connector.internal_token") or ""
        )
        timeout = (
            Param.get_param("pili_goship_connector.request_timeout")
            or DEFAULT_TIMEOUT_SECONDS
        )
        return {
            "base_url": base_url.rstrip("/"),
            "internal_token": internal_token,
            "timeout": int(timeout),
        }

    @api.model
    def _request(self, method, path, body=None):
        config = self._get_config()
        if not config["base_url"]:
            msg = (
                "pili_goship_connector.gateway_base_url is not configured "
                "(set it in Settings > Technical > System Parameters)."
            )
            raise ValueError(
                msg,
            )
        if not config["internal_token"]:
            msg = "pili_goship_connector.internal_token is not configured."
            raise ValueError(
                msg,
            )

        url = "%s%s" % (config["base_url"], path)
        payload = None
        headers = {
            "Accept": "application/json",
            "x-pili-internal-token": config["internal_token"],
        }
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        request = urllib.request.Request(
            url,
            data=payload,
            method=method,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=config["timeout"]) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="ignore")
            return {
                "ok": False,
                "status": exc.code,
                "body": raw,
                "error": "HTTP %s from gateway" % exc.code,
            }
        except urllib.error.URLError as exc:
            return {
                "ok": False,
                "status": None,
                "body": None,
                "error": "Gateway unreachable: %s" % (exc.reason or exc),
            }
        except (TimeoutError, ConnectionError) as exc:
            return {
                "ok": False,
                "status": None,
                "body": None,
                "error": "Gateway timeout/connection error: %s" % exc,
            }
        except Exception as exc:  # noqa: BLE001
            _logger.exception(
                "[pili_goship_connector] Unexpected error calling gateway",
            )
            return {
                "ok": False,
                "status": None,
                "body": None,
                "error": "Gateway call failed: %s" % exc,
            }

        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return {
                "ok": False,
                "status": 200,
                "body": raw,
                "error": "Gateway returned non-JSON body",
            }

        return {
            "ok": bool(data.get("success")),
            "status": 200,
            "body": raw,
            "data": data,
        }

    @staticmethod
    def _sanitize_for_xmlrpc(value):
        """Recursively replace ``None`` with empty string so the result can be
        marshalled by the standard ``xmlrpc.client`` (which doesn't allow None
        unless ``allow_none=True`` is set on the client side, and the Odoo
        server-side marshaller does not allow it)."""
        if value is None:
            return ""
        if isinstance(value, dict):
            return {
                key: PiliGoshipClient._sanitize_for_xmlrpc(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [PiliGoshipClient._sanitize_for_xmlrpc(v) for v in value]
        return value

    @api.model
    def create_shipment(self, order_id, shipping_rate_key=None, rate_snapshot=None):
        """Ask the gateway to create (or re-create) a GoShip shipment.

        ``rate_snapshot`` is the JSON dict the gateway stored at quote time
        (carrier/service/fee/address hash/key). When the gateway's in-memory
        rate cache has lost the original entry (TTL expiry, restart) the
        gateway will rebuild the parcel and call ``/rates`` itself to find
        the same carrier + service, so a stale ``shipping_rate_key`` does
        not strand the order.
        """
        body = {}
        if shipping_rate_key:
            body["shipping_rate_key"] = shipping_rate_key
        if rate_snapshot:
            body["rate_snapshot"] = self._sanitize_for_xmlrpc(rate_snapshot)
        result = self._request(
            "POST",
            "/api/v1/shipments/orders/%s/goship" % int(order_id),
            body=body or None,
        )
        # The gateway can signal that the re-quoted fee drifted beyond the
        # configured thresholds with a structured error code. Surface it
        # through ``ok=False`` + ``code`` so the connector can move the
        # shipment to ``needs_review`` instead of marking it failed.
        data = result.get("data") or {}
        if not result.get("ok"):
            error_code = data.get("code")
            if error_code == "NEEDS_REVIEW":
                result["code"] = "NEEDS_REVIEW"
                result["error"] = data.get("error") or result.get("error")
                if isinstance(data.get("data"), dict):
                    result["shipping_rate_key"] = data["data"].get(
                        "shipping_rate_key",
                    ) or shipping_rate_key
                    result["raw"] = data["data"].get("raw") or data
        return self._sanitize_for_xmlrpc(result)

    @api.model
    def get_rates(self, address_id, items, payment_method='cod'):
        body = {
            "address_id": address_id,
            "items": items,
            "payment_method": payment_method,
        }
        result = self._request("POST", "/api/v1/shipments/goship/rates", body=body)
        return self._sanitize_for_xmlrpc(result)

    # ----------------------------------------------------------------
    # Direct GoShip API (no gateway dependency)
    # ----------------------------------------------------------------

    @api.model
    def _get_goship_config(self):
        """Read GoShip API credentials and warehouse info from ir.config_parameter."""
        Param = self.env["ir.config_parameter"].sudo()

        def _p(key, default=""):
            return Param.get_param("pili_goship_connector.%s" % key, default)

        def _int(key, default):
            try:
                return int(_p(key, default) or default)
            except (TypeError, ValueError):
                return default

        return {
            "base_url": (_p("api_base_url", "https://sandbox.goship.io/api/v2") or "").rstrip("/"),
            "token": _p("api_token"),
            "use_mock": str(_p("use_mock", "False")).lower() in ("1", "true", "yes", "on"),
            "warehouse": {
                "name": _p("warehouse_name", "PILI"),
                "phone": _p("warehouse_phone"),
                "street": _p("warehouse_street"),
                "city": _p("warehouse_city"),
                "district": _p("warehouse_district"),
                "ward": _p("warehouse_ward"),
            },
            "defaults": {
                "weight": _int("default_weight", 500),
                "width": _int("default_width", 25),
                "height": _int("default_height", 5),
                "length": _int("default_length", 20),
            },
            "timeout": _int("request_timeout", DEFAULT_TIMEOUT_SECONDS),
        }

    @api.model
    def _goship_request(self, method, path, body=None):
        """HTTP request directly to GoShip API (not via gateway)."""
        cfg = self._get_goship_config()
        if not cfg["base_url"] or not cfg["token"]:
            return {"ok": False, "error": "GoShip API chưa được cấu hình (thiếu URL hoặc token)."}

        url = "%s%s" % (cfg["base_url"], path)
        payload = None
        headers = {
            "Accept": "application/json",
            "Authorization": "Bearer %s" % cfg["token"],
        }
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=payload, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=cfg["timeout"]) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="ignore")
            _logger.warning("[GoShip direct] HTTP %s: %s", exc.code, raw[:500])
            return {"ok": False, "status": exc.code, "error": "GoShip HTTP %s" % exc.code, "body": raw}
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            _logger.warning("[GoShip direct] Connection error: %s", exc)
            return {"ok": False, "error": "GoShip không thể kết nối: %s" % exc}
        except Exception as exc:
            _logger.exception("[GoShip direct] Unexpected error")
            return {"ok": False, "error": str(exc)}

        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return {"ok": False, "error": "GoShip trả về dữ liệu không hợp lệ"}

        return {"ok": True, "data": data}

    @api.model
    def _normalize_vn_name(self, name):
        """Normalize Vietnamese place names for fuzzy matching."""
        import re
        import unicodedata
        s = str(name or "").lower()
        s = unicodedata.normalize("NFD", s)
        s = re.sub(r"[\u0300-\u036f]", "", s)  # strip diacritics
        # Remove common prefixes
        s = re.sub(
            r"^(quan|huyen|thanh pho|tinh|phuong|xa|thi tran|qu\.|h\.|tp\.|q\.|p\.|x\.)\s+",
            "", s, flags=re.IGNORECASE,
        )
        s = re.sub(r"[^a-z0-9]", "", s)
        return s.strip()

    @api.model
    def _resolve_goship_location_ids(self, province_name, district_name=None, ward_name=None):
        """Resolve Vietnamese location names to GoShip city/district/ward IDs.

        Caches results in ir.config_parameter to avoid repeated API calls.
        """
        if not province_name:
            return {}

        # Fetch cities
        cities_result = self._goship_request("GET", "/cities")
        if not cities_result.get("ok"):
            _logger.warning("[GoShip] Cannot fetch cities: %s", cities_result.get("error"))
            return {}

        cities_raw = cities_result["data"]
        cities = cities_raw.get("data", cities_raw.get("cities", []))
        if isinstance(cities, dict):
            cities = cities.get("cities", [])

        target_norm = self._normalize_vn_name(province_name)
        city = None
        for c in cities:
            if self._normalize_vn_name(c.get("name", "")) == target_norm:
                city = c
                break
        if not city:
            _logger.warning("[GoShip] City not found for: %s", province_name)
            return {}

        result = {"city_id": city["id"]}

        if district_name:
            districts_result = self._goship_request("GET", "/cities/%s/districts" % city["id"])
            if districts_result.get("ok"):
                districts_raw = districts_result["data"]
                districts = districts_raw.get("data", districts_raw.get("districts", []))
                if isinstance(districts, dict):
                    districts = districts.get("districts", [])
                d_norm = self._normalize_vn_name(district_name)
                for d in districts:
                    if self._normalize_vn_name(d.get("name", "")) == d_norm:
                        result["district_id"] = d["id"]
                        break

            if ward_name and "district_id" in result:
                wards_result = self._goship_request("GET", "/districts/%s/wards" % result["district_id"])
                if wards_result.get("ok"):
                    wards_raw = wards_result["data"]
                    wards = wards_raw.get("data", wards_raw.get("wards", []))
                    if isinstance(wards, dict):
                        wards = wards.get("wards", [])
                    w_norm = self._normalize_vn_name(ward_name)
                    for w in wards:
                        if self._normalize_vn_name(w.get("name", "")) == w_norm:
                            result["ward_id"] = w["id"]
                            break

        return result

    @api.model
    def _build_parcel(self, order):
        """Build a parcel dict from the sale order lines."""
        cfg = self._get_goship_config()
        defaults = cfg["defaults"]
        total_qty = sum(
            line.product_uom_qty
            for line in order.order_line
            if not line.is_delivery and line.product_id
        )
        total_qty = max(1, int(total_qty))
        return {
            "weight": max(defaults["weight"], defaults["weight"] * total_qty),
            "width": defaults["width"],
            "height": max(defaults["height"], defaults["height"] * (total_qty // 2 + total_qty % 2)),
            "length": defaults["length"],
        }

    @api.model
    def get_rates_direct(self, order):
        """Fetch shipping rates directly from GoShip API, no gateway needed.

        :param order: sale.order record
        :returns: dict with 'ok', 'data' (list of rate options), 'error'
        """
        cfg = self._get_goship_config()

        # --- Mock mode ---
        if cfg.get("use_mock"):
            return self._sanitize_for_xmlrpc({
                "ok": True,
                "data": [
                    {
                        "key": "mock-ghtk-standard",
                        "option": {
                            "carrier_name": "GHTK",
                            "service_name": "Giao hàng tiêu chuẩn",
                            "fee": 28000,
                            "estimated_time": "2-3 ngày",
                        },
                    },
                    {
                        "key": "mock-ghn-express",
                        "option": {
                            "carrier_name": "GHN",
                            "service_name": "Giao hàng nhanh",
                            "fee": 35000,
                            "estimated_time": "1-2 ngày",
                        },
                    },
                    {
                        "key": "mock-spx-economy",
                        "option": {
                            "carrier_name": "Shopee Express",
                            "service_name": "Tiết kiệm",
                            "fee": 22000,
                            "estimated_time": "3-4 ngày",
                        },
                    },
                ],
            })

        # --- Real GoShip API ---
        partner = order.partner_shipping_id
        if not partner:
            return {"ok": False, "error": "Chưa có địa chỉ giao hàng"}

        province_name = partner.state_id.name if partner.state_id else ""
        district_name = partner.district_id.name if hasattr(partner, "district_id") and partner.district_id else ""
        ward_name = partner.ward_id.name if hasattr(partner, "ward_id") and partner.ward_id else ""

        if not province_name:
            return {"ok": False, "error": "Địa chỉ giao hàng thiếu tỉnh/thành phố"}

        # Resolve GoShip location IDs
        location_ids = self._resolve_goship_location_ids(province_name, district_name, ward_name)
        if not location_ids.get("city_id"):
            return {"ok": False, "error": "Không tìm thấy tỉnh/thành phố '%s' trên GoShip" % province_name}

        # Resolve warehouse location
        wh = cfg["warehouse"]
        wh_ids = self._resolve_goship_location_ids(wh["city"], wh["district"], wh.get("ward"))

        # Build parcel
        parcel = self._build_parcel(order)
        order_value = order.amount_total or 0
        parcel["cod"] = str(int(order_value))
        parcel["amount"] = str(int(order_value))

        # Build GoShip payload
        payload = {
            "shipment": {
                "address_from": {
                    "name": wh.get("name", "PILI"),
                    "phone": wh.get("phone", ""),
                    "street": wh.get("street", ""),
                    "city": wh_ids.get("city_id", wh["city"]),
                    "district": wh_ids.get("district_id", wh["district"]),
                },
                "address_to": {
                    "name": partner.name or "",
                    "phone": partner.phone or partner.mobile or "",
                    "street": partner.street or "",
                    "city": location_ids["city_id"],
                    "district": location_ids.get("district_id", ""),
                },
                "parcel": parcel,
                "value": int(order_value),
            },
        }
        # Add ward if resolved
        if wh_ids.get("ward_id"):
            payload["shipment"]["address_from"]["ward"] = wh_ids["ward_id"]
        if location_ids.get("ward_id"):
            payload["shipment"]["address_to"]["ward"] = location_ids["ward_id"]

        _logger.info("[GoShip direct] POST /rates for order %s", order.name)
        result = self._goship_request("POST", "/rates", payload)
        if not result.get("ok"):
            return self._sanitize_for_xmlrpc(result)

        # Parse rates from response
        raw_data = result["data"]
        raw_rates = []
        if isinstance(raw_data, dict):
            raw_rates = raw_data.get("data", raw_data.get("rates", []))
            if isinstance(raw_rates, dict):
                raw_rates = raw_rates.get("rates", [])
        elif isinstance(raw_data, list):
            raw_rates = raw_data

        if not raw_rates:
            return self._sanitize_for_xmlrpc({
                "ok": False,
                "error": "Không có đơn vị vận chuyển hỗ trợ tuyến này",
            })

        options = []
        for rate in raw_rates:
            fee = int(rate.get("total_fee") or rate.get("fee") or rate.get("total_amount") or 0)
            carrier_code = rate.get("carrier_short_name") or rate.get("shipping_carrier") or rate.get("carrier_code") or ""
            carrier_name = rate.get("carrier") or rate.get("carrier_name") or carrier_code or "GoShip"
            service_name = rate.get("service") or rate.get("service_name") or rate.get("name") or carrier_name
            estimated_time = ""
            if isinstance(rate.get("report"), dict):
                estimated_time = rate["report"].get("avg_time_delivery_format", "")
            estimated_time = estimated_time or rate.get("estimated_time") or rate.get("leadtime") or ""

            options.append({
                "key": "goship-%s-%s" % (carrier_code, rate.get("id", "")),
                "option": {
                    "carrier_code": carrier_code,
                    "carrier_name": carrier_name,
                    "service_name": service_name,
                    "fee": fee,
                    "estimated_time": estimated_time,
                },
                "rawRate": rate,
            })

        options = [o for o in options if o["option"]["fee"] >= 0]
        options.sort(key=lambda o: o["option"]["fee"])

        return self._sanitize_for_xmlrpc({"ok": True, "data": options})

    @api.model
    def get_shipment_status(self, shipment_code):
        """Fetch the latest status of a GoShip shipment via the gateway.

        The gateway hits GoShip's search endpoint and returns a normalized
        shipment object (``tracking_number``, ``status``, ``status_text``,
        ``carrier``) wrapped in the standard ``{success, data}`` envelope.
        """
        quoted = urllib.parse.quote(str(shipment_code or ""), safe="")
        result = self._request(
            "POST",
            "/api/v1/shipments/goship/%s/refresh" % quoted,
            body=None,
        )
        return self._sanitize_for_xmlrpc(result)
