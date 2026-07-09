
import hashlib
import json
import logging
import re
import unicodedata
import urllib.error
import urllib.request

from odoo import api, models

_logger = logging.getLogger(__name__)

GOSHIP_API_BASE = "https://api.goship.io/api/v2"
RATE_CACHE = {}


class MobileShipmentAPI(models.AbstractModel):
    _name = "mobile.shipment.api"
    _description = "Mobile Shipment API"
    _inherit = "mobile.base.api"


    @api.model
    def _goship_config(self):
        param = self.env["ir.config_parameter"].sudo()
        return {
            "token": param.get_param("pili_goship_connector.api_token") or "",
            "base_url": param.get_param("pili_goship_connector.api_base_url")
            or GOSHIP_API_BASE,
            "use_mock": param.get_param("pili_goship_connector.use_mock") == "True",
            "expires_in": int(param.get_param("pili_goship_connector.rate_cache_ttl") or 900),
            "warehouse": {
                "name": param.get_param("pili_goship_connector.warehouse_name") or "PILI",
                "phone": param.get_param("pili_goship_connector.warehouse_phone") or "",
                "street": param.get_param("pili_goship_connector.warehouse_street") or "",
                "city": param.get_param("pili_goship_connector.warehouse_city") or "",
                "district": param.get_param("pili_goship_connector.warehouse_district") or "",
                "ward": param.get_param("pili_goship_connector.warehouse_ward") or "",
            },
            "defaults": {
                "weight": int(param.get_param("pili_goship_connector.default_weight") or 500),
                "width": int(param.get_param("pili_goship_connector.default_width") or 25),
                "height": int(param.get_param("pili_goship_connector.default_height") or 5),
                "length": int(param.get_param("pili_goship_connector.default_length") or 20),
            },
        }

    @api.model
    def _goship_request(self, method, path, body=None):
        config = self._goship_config()
        if config["use_mock"] and path == "/rates":
            return {"ok": True, "data": {"rates": self._mock_rates(body)}}
        if not config["token"] and not config["use_mock"]:
            return {"ok": False, "error": "goship_not_configured"}
        url = f"{config['base_url']}{path}"
        headers = {
            "Accept": "application/json",
            "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
            "Content-Type": "application/json",
            "User-Agent": "Pili-Odoo/1.0 (+https://pili.vn)",
        }
        if config["token"]:
            headers["Authorization"] = f"Bearer {config['token']}"
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8") if body else None
        req = urllib.request.Request(url, data=payload, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return {"ok": True, "data": data}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="ignore")
            _logger.warning("GoShip API error %s: %s", exc.code, raw)
            return self._goship_error_payload(exc.code, raw)
        except Exception as exc:
            _logger.warning("GoShip API failed: %s", exc)
            return {
                "ok": False,
                "error": "goship_request_failed",
                "message": str(exc),
            }

    @api.model
    def _goship_error_payload(self, status_code, raw_body):
        message = raw_body or f"GoShip returned HTTP {status_code}"
        error = f"goship_http_{status_code}"
        try:
            payload = json.loads(raw_body or "{}")
        except ValueError:
            payload = {}

        if payload.get("error_code") == 1010 or payload.get("error_name") == "browser_signature_banned":
            error = "goship_cloudflare_blocked"
            message = (
                "GoShip sandbox đang chặn request thật từ server local "
                "(Cloudflare 1010: browser_signature_banned)."
            )
        elif payload.get("message"):
            message = payload["message"]
        elif payload.get("detail"):
            message = payload["detail"]

        return {
            "ok": False,
            "error": error,
            "message": message,
            "status_code": status_code,
        }

    @api.model
    def _mock_rates(self, body=None):
        item_count = len((((body or {}).get("shipment") or {}).get("parcel") or {}).get("items") or [])
        base_fee = 22000 + max(0, item_count - 1) * 6000
        return [
            {
                "key": "mock:goship:standard",
                "provider": "goship",
                "carrier_code": "MOCK_STANDARD",
                "carrier_name": "GoShip Mock",
                "service_name": "Giao hàng tiêu chuẩn",
                "fee": base_fee,
                "estimated_time": "2-4 ngày",
                "success_percent": 98,
            },
            {
                "key": "mock:goship:express",
                "provider": "goship",
                "carrier_code": "MOCK_EXPRESS",
                "carrier_name": "GoShip Mock",
                "service_name": "Giao hàng nhanh",
                "fee": base_fee + 12000,
                "estimated_time": "1-2 ngày",
                "success_percent": 96,
            },
        ]

    @api.model
    def _normalize_rate(self, rate, index=0):
        fee = (
            rate.get("fee")
            or rate.get("total_fee")
            or rate.get("total_amount")
            or rate.get("price")
            or rate.get("amount")
            or 0
        )
        carrier_code = (
            rate.get("carrier_short_name")
            or rate.get("shipping_carrier")
            or rate.get("carrier_code")
            or rate.get("carrier_id")
            or ""
        )
        carrier_name = (
            rate.get("carrier_name")
            or rate.get("carrier")
            or carrier_code
            or "GoShip"
        )
        service_name = rate.get("service_name") or rate.get("service") or rate.get("name") or "Giao hàng"
        raw_key = rate.get("key") or rate.get("id") or rate.get("rate_key") or f"goship:{index}"
        key = "rate:" + hashlib.sha256(str(raw_key).encode("utf-8")).hexdigest()[:32]
        return {
            "key": key,
            "provider": rate.get("provider") or "goship",
            "carrier_code": carrier_code,
            "carrier_name": carrier_name,
            "service_name": service_name,
            "fee": float(fee or 0),
            "estimated_time": (
                ((rate.get("report") or {}).get("avg_time_delivery_format"))
                or rate.get("estimated_time")
                or rate.get("delivery_time")
                or rate.get("leadtime")
                or ""
            ),
            "success_percent": (rate.get("report") or {}).get("success_percent") or rate.get("success_percent"),
        }

    @api.model
    def _cache_rate(self, key, address_id, items, option, raw_rate, payload, payment_method="cod"):
        RATE_CACHE[key] = {
            "key": key,
            "address_id": int(address_id),
            "items": items or [],
            "option": option,
            "raw_rate": raw_rate,
            "payload": payload,
            "payment_method": payment_method,
        }

    @api.model
    def get_cached_rate(self, key=None, address_id=None, items=None):
        if not key:
            return None
        cached = RATE_CACHE.get(key)
        if not cached:
            return None
        if address_id and int(cached.get("address_id") or 0) != int(address_id):
            return None
        return cached

    @api.model
    def _location_names(self, partner):
        province = partner.state_id.name if partner.state_id else (partner.city or "")
        district = ""
        ward = ""
        if "district_id" in partner._fields and partner.district_id:
            district = partner.district_id.name
        if "ward_id" in partner._fields and partner.ward_id:
            ward = partner.ward_id.name
        if (not district or not ward) and partner.street2:
            parts = [part.strip() for part in partner.street2.split(",") if part.strip()]
            if len(parts) >= 3:
                ward = ward or parts[0]
                district = district or parts[1]
                province = province or parts[2]
            elif len(parts) == 2:
                ward = ward or parts[0]
                district = district or parts[1]
        return {
            "province": province,
            "district": district,
            "ward": ward,
        }

    @api.model
    def _normalize_items(self, items):
        normalized = []
        order_value = 0.0
        for item in items or []:
            quantity = max(1, int(item.get("quantity") or 1))
            template_id = item.get("templateId") or item.get("template_id")
            variant_id = item.get("variantId") or item.get("variant_id")
            product = self.env["product.product"].sudo()
            template = self.env["product.template"].sudo()
            if variant_id:
                product = product.browse(int(variant_id))
                template = product.product_tmpl_id if product.exists() else template
            elif template_id:
                template = template.browse(int(template_id))
                product = template.product_variant_id if template.exists() else product
            unit_price = product.lst_price if product and product.exists() else (
                template.list_price if template and template.exists() else 0
            )
            order_value += float(unit_price or 0) * quantity
            normalized.append({
                "templateId": int(template_id or template.id or 0),
                "variantId": int(variant_id or product.id or 0) or None,
                "quantity": quantity,
            })
        return normalized, order_value

    @api.model
    def _rate_items(self, data):
        payload = data.get("data") if isinstance(data, dict) else data
        if isinstance(payload, list):
            return payload
        for candidate in (
            (payload or {}).get("rates"),
            ((payload or {}).get("data") or {}).get("rates"),
            ((payload or {}).get("data") or {}).get("items"),
        ):
            if isinstance(candidate, list):
                return candidate
        return []

    @api.model
    def _collection_items(self, data, keys):
        payload = data.get("data") if isinstance(data, dict) else data
        if isinstance(payload, list):
            return payload
        for key in keys:
            candidate = (payload or {}).get(key)
            if isinstance(candidate, list):
                return candidate
        return []

    @api.model
    def _normalize_vn_name(self, value):
        text = unicodedata.normalize("NFD", str(value or "").lower())
        text = "".join(char for char in text if unicodedata.category(char) != "Mn")
        text = re.sub(r"^(quan|huyen|thanh pho|tinh|phuong|xa|thi tran|qu\.|h\.|tp\.|q\.|p\.|x\.)\s+", "", text)
        return re.sub(r"[^a-z0-9]", "", text).strip()

    @api.model
    def _goship_collection(self, path, keys):
        result = self._goship_request("GET", path)
        if not result.get("ok"):
            return []
        return self._collection_items(result.get("data", {}), keys)

    @api.model
    def _resolve_goship_ids(self, province_name="", district_name="", ward_name=""):
        if not province_name:
            return {}
        cities = self._goship_collection("/cities", ["cities"])
        target_city = self._normalize_vn_name(province_name)
        city = next(
            (item for item in cities if self._normalize_vn_name(item.get("name")) == target_city),
            None,
        )
        if not city:
            return {}
        result = {"city": city.get("id")}
        if district_name:
            districts = self._goship_collection(f"/cities/{city.get('id')}/districts", ["districts"])
            target_district = self._normalize_vn_name(district_name)
            district = next(
                (item for item in districts if self._normalize_vn_name(item.get("name")) == target_district),
                None,
            )
            if district:
                result["district"] = district.get("id")
                if ward_name:
                    wards = self._goship_collection(f"/districts/{district.get('id')}/wards", ["wards"])
                    target_ward = self._normalize_vn_name(ward_name)
                    ward = next(
                        (item for item in wards if self._normalize_vn_name(item.get("name")) == target_ward),
                        None,
                    )
                    if ward:
                        result["ward"] = ward.get("id")
        return result

    @api.model
    def _rate_payload(self, address, items, payment_method="cod"):
        config = self._goship_config()
        warehouse = config["warehouse"]
        defaults = config["defaults"]
        normalized_items, order_value = self._normalize_items(items)
        total_quantity = sum(item["quantity"] for item in normalized_items) or 1
        location = self._location_names(address)
        from_ids = self._resolve_goship_ids(
            warehouse["city"],
            warehouse["district"],
            warehouse["ward"],
        )
        to_ids = self._resolve_goship_ids(
            location["province"],
            location["district"],
            location["ward"],
        )
        cod_amount = order_value if payment_method != "payos" else 0
        parcel = {
            "weight": max(defaults["weight"], defaults["weight"] * total_quantity),
            "width": defaults["width"],
            "height": max(defaults["height"], defaults["height"] * ((total_quantity + 1) // 2)),
            "length": defaults["length"],
            "cod": str(max(0, int(cod_amount))),
            "amount": str(max(0, int(order_value))),
            "items": normalized_items,
        }
        return {
            "shipment": {
                "address_from": {
                    "name": warehouse["name"],
                    "phone": warehouse["phone"],
                    "street": warehouse["street"],
                    "city": from_ids.get("city") or warehouse["city"],
                    "district": from_ids.get("district") or warehouse["district"],
                    "ward": from_ids.get("ward") or warehouse["ward"] or None,
                },
                "address_to": {
                    "name": address.name,
                    "phone": address.phone or "",
                    "street": address.street or "",
                    "city": to_ids.get("city") or location["province"],
                    "district": to_ids.get("district") or location["district"],
                    "ward": to_ids.get("ward") or location["ward"] or None,
                },
                "parcel": parcel,
                "value": int(order_value),
            },
        }

    @api.model
    def get_rates(self, addressId=None, items=None, **kwargs):
        addressId = addressId or kwargs.get("address_id")
        if not addressId or not items:
            return {"success": False, "error": "addressId_and_items_required"}
        config = self._goship_config()
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        addr = self.env["res.partner"].sudo().browse(int(addressId))
        if not addr.exists() or (addr.parent_id.id != partner.id and addr.id != partner.id):
            return {"success": False, "error": "address_not_found"}
        parcel = self._rate_payload(
            addr,
            items,
            kwargs.get("paymentMethod") or kwargs.get("payment_method") or "cod",
        )
        result = self._goship_request("POST", "/rates", body=parcel)
        if not result.get("ok"):
            return {
                "success": False,
                "error": result.get("error", "rates_failed"),
                "message": result.get("message") or result.get("error", "rates_failed"),
            }
        raw_rates = self._rate_items(result.get("data", {}))
        payment_method = kwargs.get("paymentMethod") or kwargs.get("payment_method") or "cod"
        options = []
        for index, rate in enumerate(raw_rates):
            option = self._normalize_rate(rate, index)
            self._cache_rate(option["key"], addr.id, items, option, rate, parcel, payment_method)
            options.append(option)
        return {
            "success": True,
            "data": {
                "options": options,
                "expires_in": config["expires_in"],
                "address": {"id": addr.id},
                "parcel": (parcel.get("shipment") or {}).get("parcel"),
            },
        }

    @api.model
    def create_goship(self, orderId=None, shippingRateKey=None):
        if not orderId:
            return {"success": False, "error": "orderId_required"}
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        order = self.env["sale.order"].sudo().search(
            [("id", "=", int(orderId)), ("partner_id", "=", partner.id)], limit=1,
        )
        if not order:
            return {"success": False, "error": "order_not_found"}
        shipment_model = self.env.get("pili.goship.shipment")
        if not shipment_model:
            return {"success": False, "error": "goship_module_not_installed"}
        try:
            shipment = shipment_model.sudo().create_or_retry_for_order(
                order, created_via="mobile_api",
            )
            if not shipment:
                return {"success": False, "error": "shipment_creation_failed"}
            return {
                "success": True,
                "data": {
                    "id": shipment.id,
                    "shipment_code": shipment.shipment_code if hasattr(shipment, "shipment_code") else "",
                    "tracking_code": shipment.tracking_code if hasattr(shipment, "tracking_code") else "",
                    "carrier": shipment.carrier if hasattr(shipment, "carrier") else "",
                    "service_name": shipment.service_name if hasattr(shipment, "service_name") else "",
                    "status": shipment.status if hasattr(shipment, "status") else "",
                    "state": shipment.state if hasattr(shipment, "state") else "",
                },
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    @api.model
    def refresh_status(self, shipmentCode=None):
        if not shipmentCode:
            return {"success": False, "error": "shipmentCode_required"}
        shipment_model = self.env.get("pili.goship.shipment")
        if not shipment_model:
            return {"success": False, "error": "goship_module_not_installed"}
        shipment = shipment_model.sudo().find_by_code(shipmentCode)
        if not shipment:
            return {"success": False, "error": "shipment_not_found"}
        try:
            shipment.sudo().action_refresh_status()
            return {
                "success": True,
                "data": {
                    "id": shipment.id,
                    "status": shipment.status if hasattr(shipment, "status") else "",
                    "status_code": shipment.status_code if hasattr(shipment, "status_code") else None,
                    "status_text": shipment.status_text if hasattr(shipment, "status_text") else "",
                    "state": shipment.state if hasattr(shipment, "state") else "",
                },
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    @api.model
    def get_by_tracking(self, trackingCode=None):
        if not trackingCode:
            return {"success": False, "error": "trackingCode_required"}
        shipment_model = self.env.get("pili.goship.shipment")
        if not shipment_model:
            return {"success": False, "error": "goship_module_not_installed"}
        shipment = shipment_model.sudo().find_by_code(trackingCode, tracking=trackingCode)
        if not shipment:
            return {"success": False, "error": "not_found"}
        return {
            "success": True,
            "data": {
                "id": shipment.id,
                "shipment_code": shipment.shipment_code if hasattr(shipment, "shipment_code") else "",
                "tracking_code": shipment.tracking_code if hasattr(shipment, "tracking_code") else "",
                "carrier": shipment.carrier if hasattr(shipment, "carrier") else "",
                "service_name": shipment.service_name if hasattr(shipment, "service_name") else "",
                "status": shipment.status if hasattr(shipment, "status") else "",
                "status_code": shipment.status_code if hasattr(shipment, "status_code") else None,
                "status_text": shipment.status_text if hasattr(shipment, "status_text") else "",
                "state": shipment.state if hasattr(shipment, "state") else "",
                "sale_order_id": shipment.sale_order_id.id if hasattr(shipment, "sale_order_id") and shipment.sale_order_id else False,
            },
        }
