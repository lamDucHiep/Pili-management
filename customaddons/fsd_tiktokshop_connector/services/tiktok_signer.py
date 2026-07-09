# -*- coding: utf-8 -*-
import hashlib
import hmac
import json


class TikTokSigner:
    """Generate deterministic request signatures for TikTok API calls."""

    def __init__(self, app_secret):
        self.app_secret = app_secret or ""

    def sign_request(self, path, params=None, body=None):
        params = params or {}
        serialized_params = "".join(
            "%s%s" % (key, self._stringify_value(params[key]))
            for key in sorted(params)
            if params[key] is not None
        )
        serialized_body = ""
        if body:
            serialized_body = json.dumps(body, sort_keys=True, separators=(",", ":"))
        payload = "%s%s%s" % (path or "", serialized_params, serialized_body)
        return hmac.new(
            self.app_secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _stringify_value(self, value):
        if isinstance(value, (dict, list, tuple)):
            return json.dumps(value, sort_keys=True, separators=(",", ":"))
        return str(value)
