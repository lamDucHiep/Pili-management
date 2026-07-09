# -*- coding: utf-8 -*-
import time

import requests

from odoo.exceptions import UserError

from .tiktok_client import TikTokAPIClient
from .tiktok_exceptions import TikTokAPIError


class TikTokRealClient(TikTokAPIClient):
    """Real HTTP client with timeout and light retry for transient failures."""

    RETRYABLE_EXCEPTIONS = (
        requests.exceptions.ConnectionError,
        requests.exceptions.Timeout,
    )

    def upload_product_image(self, image_binary, filename=None, mimetype=None):
        path = "/product/202309/images/upload"
        params = {"shop_cipher": self.shop.shop_cipher}
        method = "POST"
        url = self.build_url(path)
        headers = self.build_headers(method=method, path=path, params=params, body={})
        headers = dict(headers)
        headers.pop("Content-Type", None)
        request_payload = {
            "url": url,
            "params": params,
            "file": {
                "filename": filename,
                "mimetype": mimetype,
                "size": len(image_binary or b""),
            },
        }
        started_at = time.time()
        response_status = None
        response_data = None
        error_message = None
        try:
            response = requests.request(
                method=method,
                url=url,
                params=params,
                files={"data": (filename or "product.jpg", image_binary, mimetype or "image/jpeg")},
                headers=headers,
                timeout=max(1, self.config.request_timeout or 15),
            )
            response_status = response.status_code
            try:
                response_data = response.json()
            except ValueError:
                raise UserError("TikTok API returned an invalid JSON response.")
            self._raise_for_error_response(response_status, response_data)
            return response_data
        except UserError as err:
            error_message = str(err)
            raise
        except self.RETRYABLE_EXCEPTIONS as err:
            error_message = "TikTok API network error: %s" % err
            raise TikTokAPIError(error_message, category="network_error")
        finally:
            self._log_manual_api_call(
                method=method,
                path=path,
                request_payload=request_payload,
                response_status=response_status,
                response_data=response_data,
                error_message=error_message,
                duration_ms=int((time.time() - started_at) * 1000),
            )

    def _perform_request(self, method, url, path, params=None, body=None, headers=None):
        del path
        attempts = max(1, (self.config.retry_count or 0) + 1)
        timeout = max(1, self.config.request_timeout or 15)
        last_error = None
        for attempt in range(1, attempts + 1):
            try:
                response = requests.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    json=body or None,
                    headers=headers,
                    timeout=timeout,
                )
                try:
                    payload = response.json()
                except ValueError:
                    raise UserError("TikTok API returned an invalid JSON response.")
                return response.status_code, payload
            except self.RETRYABLE_EXCEPTIONS as err:
                last_error = err
                if attempt >= attempts:
                    break
        raise TikTokAPIError("TikTok API network error: %s" % last_error, category="network_error")
