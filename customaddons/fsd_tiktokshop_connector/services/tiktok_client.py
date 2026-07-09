# -*- coding: utf-8 -*-
import json
import logging
import time

from odoo.exceptions import UserError

from .tiktok_exceptions import TikTokAPIError
from .tiktok_signer import TikTokSigner

_logger = logging.getLogger(__name__)


class TikTokAPIClient:
    """Base client responsible for signing, logging, and error handling."""

    SENSITIVE_KEYS = {
        "access_token",
        "app_secret",
        "authorization",
        "refresh_token",
        "sign",
        "signature",
        "x-tts-access-token",
    }

    def __init__(self, env, config, shop=None):
        self.env = env
        self.config = config
        self.shop = shop
        self.signer = TikTokSigner(config.app_secret)

    @classmethod
    def from_config(cls, env, config, shop=None):
        if config.client_mode == "real":
            from .tiktok_real_client import TikTokRealClient

            return TikTokRealClient(env, config, shop=shop)
        from .tiktok_mock_client import TikTokMockClient

        return TikTokMockClient(env, config, shop=shop)

    def build_url(self, path):
        base_url = (self.config.api_base_url or "").rstrip("/")
        normalized_path = "/" + (path or "").lstrip("/")
        if not base_url:
            raise UserError("TikTok API base URL is not configured.")
        return "%s%s" % (base_url, normalized_path)

    def build_headers(self, method, path, params=None, body=None):
        params = dict(params or {})
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "Odoo TikTok Shop Connector/19.0",
        }
        if self.config.app_key:
            headers["x-tts-app-key"] = self.config.app_key
        if self.shop and self.shop.access_token:
            headers["x-tts-access-token"] = self.shop.access_token
        headers["x-tts-sign"] = self.sign_request(
            method=method,
            path=path,
            params=params,
            body=body,
        )
        return headers

    def sign_request(self, method, path, params=None, body=None):
        del method
        return self.signer.sign_request(path=path, params=params, body=body)

    def request(self, method, path, params=None, body=None):
        params = params or {}
        body = body or {}
        url = self.build_url(path)
        headers = self.build_headers(method=method, path=path, params=params, body=body)
        started_at = time.time()
        response_data = None
        response_status = None
        error_message = None

        try:
            response_status, response_data = self._perform_request(
                method=method,
                url=url,
                path=path,
                params=params,
                body=body,
                headers=headers,
            )
            self._raise_for_error_response(response_status, response_data)
            return response_data
        except UserError as err:
            error_message = str(err)
            raise
        except Exception as err:
            error_message = str(err)
            _logger.exception("TikTok request failed for %s %s", method, path)
            raise UserError("TikTok API request failed: %s" % err) from err
        finally:
            duration_ms = int((time.time() - started_at) * 1000)
            self._log_api_call(
                method=method,
                path=path,
                params=params,
                body=body,
                headers=headers,
                response_status=response_status,
                response_data=response_data,
                error_message=error_message,
                duration_ms=duration_ms,
            )

    def create_product(self, payload):
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to create a product.")
        return self.request(
            "POST",
            "/product/202309/products",
            params={"shop_cipher": self.shop.shop_cipher},
            body=payload,
        )

    def edit_product(self, product_id, payload):
        if not product_id:
            raise UserError("TikTok product ID is required to edit product.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to edit product.")
        return self.request(
            "PUT",
            "/product/202309/products/%s" % product_id,
            params={"shop_cipher": self.shop.shop_cipher},
            body=payload,
        )

    def partial_edit_product(self, product_id, payload):
        if not product_id:
            raise UserError("TikTok product ID is required to partially edit product.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to partially edit product.")
        return self.request(
            "POST",
            "/product/202309/products/%s/partial_edit" % product_id,
            params={"shop_cipher": self.shop.shop_cipher},
            body=payload,
        )

    def get_product(self, product_id):
        if not product_id:
            raise UserError("TikTok product ID is required to get product detail.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to get product detail.")
        return self.request(
            "GET",
            "/product/202309/products/%s" % product_id,
            params={"shop_cipher": self.shop.shop_cipher},
        )

    def activate_product(self, product_id):
        if not product_id:
            raise UserError("TikTok product ID is required to activate product.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to activate product.")
        return self.request(
            "POST",
            "/product/202309/products/activate",
            params={"shop_cipher": self.shop.shop_cipher},
            body={"product_ids": [product_id]},
        )

    def deactivate_product(self, product_id):
        if not product_id:
            raise UserError("TikTok product ID is required to deactivate product.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to deactivate product.")
        return self.request(
            "DELETE",
            "/product/202309/products",
            params={"shop_cipher": self.shop.shop_cipher},
            body={"product_ids": [product_id], "operation": "DEACTIVATE"},
        )

    def delete_product(self, product_id):
        if not product_id:
            raise UserError("TikTok product ID is required to delete product.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to delete product.")
        return self.request(
            "POST",
            "/product/202309/products",
            params={"shop_cipher": self.shop.shop_cipher},
            body={"product_ids": [product_id], "operation": "DELETE"},
        )

    def recover_product(self, product_id):
        if not product_id:
            raise UserError("TikTok product ID is required to recover product.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to recover product.")
        return self.request(
            "GET",
            "/product/202309/products/recover",
            params={"shop_cipher": self.shop.shop_cipher, "product_ids": product_id},
        )

    def update_inventory(self, product_id, payload):
        if not product_id:
            raise UserError("TikTok product ID is required to update inventory.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to update inventory.")
        return self.request(
            "POST",
            "/product/202309/products/%s/inventory/update" % product_id,
            params={"shop_cipher": self.shop.shop_cipher},
            body=payload,
        )

    def update_price(self, product_id, payload):
        if not product_id:
            raise UserError("TikTok product ID is required to update price.")
        if not self.shop or not self.shop.shop_cipher:
            raise UserError("TikTok shop context is required to update price.")
        return self.request(
            "POST",
            "/product/202309/products/%s/prices/update" % product_id,
            params={"shop_cipher": self.shop.shop_cipher},
            body=payload,
        )

    def upload_product_image(self, image_binary, filename=None, mimetype=None):
        del image_binary
        del filename
        del mimetype
        raise NotImplementedError()

    def _perform_request(self, method, url, path, params=None, body=None, headers=None):
        del method
        del url
        del path
        del params
        del body
        del headers
        raise NotImplementedError()

    def _raise_for_error_response(self, status_code, response_data):
        if status_code and status_code >= 400:
            message = self._extract_error_message(response_data) or "TikTok API returned an HTTP error."
            raise TikTokAPIError(
                message,
                code=self._extract_error_code(response_data) or status_code,
                category=self._classify_http_error(status_code),
            )
        if isinstance(response_data, dict):
            response_code = response_data.get("code")
            if response_code not in (None, 0, "0"):
                message = self._extract_error_message(response_data) or "TikTok API returned an error."
                raise TikTokAPIError(
                    message,
                    code=response_code,
                    category=self._classify_api_error(response_data),
                )

    def _extract_error_message(self, response_data):
        if not isinstance(response_data, dict):
            return None
        return (
            response_data.get("message")
            or response_data.get("msg")
            or response_data.get("error", {}).get("message")
        )

    def _extract_error_code(self, response_data):
        if not isinstance(response_data, dict):
            return None
        return response_data.get("code") or response_data.get("error", {}).get("code")

    def _classify_http_error(self, status_code):
        if status_code in (401, 403):
            return "auth_error"
        if status_code == 429:
            return "rate_limit_error"
        if status_code >= 500:
            return "network_error"
        return "api_error"

    def _classify_api_error(self, response_data):
        message = (self._extract_error_message(response_data) or "").lower()
        code = str(self._extract_error_code(response_data) or "").lower()
        if "token" in message or "authorize" in message or "auth" in code:
            return "auth_error"
        if "rate" in message or "too many" in message or code == "429":
            return "rate_limit_error"
        if "network" in message or "timeout" in message:
            return "network_error"
        if "invalid" in message or "required" in message or "missing" in message:
            return "validation_error"
        return "api_error"

    def _log_api_call(
        self,
        method,
        path,
        params,
        body,
        headers,
        response_status,
        response_data,
        error_message,
        duration_ms,
    ):
        request_payload = {
            "url": self.build_url(path),
            "params": params,
            "body": body,
            "headers": headers,
            "auth_context": {
                "app_key": self.config.app_key,
                "app_secret": self.config.app_secret,
                "access_token": self.shop.access_token if self.shop else None,
            },
        }
        self.env["tiktok.api.log"].sudo().create(
            {
                "name": "%s %s" % (method.upper(), path),
                "config_id": self.config.id,
                "shop_id": self.shop.id if self.shop else False,
                "endpoint": path,
                "method": method.upper(),
                "request_payload": self._serialize_for_log(request_payload),
                "response_payload": self._serialize_for_log(response_data),
                "status_code": response_status or 0,
                "error_message": error_message,
                "duration_ms": duration_ms,
            }
        )

    def _log_manual_api_call(
        self,
        method,
        path,
        request_payload,
        response_status=None,
        response_data=None,
        error_message=None,
        duration_ms=0,
    ):
        self.env["tiktok.api.log"].sudo().create(
            {
                "name": "%s %s" % (method.upper(), path),
                "config_id": self.config.id,
                "shop_id": self.shop.id if self.shop else False,
                "endpoint": path,
                "method": method.upper(),
                "request_payload": self._serialize_for_log(request_payload),
                "response_payload": self._serialize_for_log(response_data),
                "status_code": response_status or 0,
                "error_message": error_message,
                "duration_ms": duration_ms,
            }
        )

    def _serialize_for_log(self, payload):
        masked_payload = self._mask_sensitive_data(payload)
        return json.dumps(masked_payload, sort_keys=True, ensure_ascii=False, indent=2)

    def _mask_sensitive_data(self, value, key_name=None):
        if isinstance(value, dict):
            return {
                key: self._mask_sensitive_data(
                    nested_value,
                    key_name=key,
                )
                for key, nested_value in value.items()
            }
        if isinstance(value, list):
            return [self._mask_sensitive_data(item, key_name=key_name) for item in value]
        if isinstance(value, tuple):
            return [self._mask_sensitive_data(item, key_name=key_name) for item in value]
        if key_name and key_name.lower() in self.SENSITIVE_KEYS:
            return self._mask_string(value)
        return value

    def _mask_string(self, value):
        value = "" if value is None else str(value)
        if len(value) <= 4:
            return "****"
        return "%s****%s" % (value[:2], value[-2:])
