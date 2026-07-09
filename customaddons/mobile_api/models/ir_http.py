"""Inject WSO2 Pili user context and body from HTTP headers.

Headers set by OdooSessionInMediator:
  X-Pili-Uid, X-Pili-Login, X-Pili-Email, X-Pili-Partner-Id  → request context
  X-Pili-Body                                                → transported request body

These headers are the reliable transport channel — the JSON body
is lost through WSO2's passthru transport.
"""

import json
import logging
from io import BytesIO

from odoo import models
from odoo.http import request
from werkzeug.exceptions import BadRequest

_logger = logging.getLogger(__name__)

HEADER_CONTEXT_MAP = [
    ("X-Pili-Uid", "jwt_uid"),
    ("X-Pili-Login", "jwt_login"),
    ("X-Pili-Email", "jwt_email"),
    ("X-Pili-Partner-Id", "jwt_partner_id"),
]
REQUIRED_CONTEXT_HEADERS = ("X-Pili-Uid", "X-Pili-Login")
MOBILE_JSON2_METHOD_ALIASES = {
    ("mobile.address.api", "create"): "create_address",
    ("mobile.address.api", "update"): "update_address",
    ("mobile.address.api", "delete"): "delete_address",
}


def _is_mobile_json2_request():
    return (request.httprequest.path or "").startswith("/json/2/mobile.")


def _collect_pili_context(headers):
    missing = [name for name in REQUIRED_CONTEXT_HEADERS if not headers.get(name)]
    if missing:
        raise BadRequest(
            "Missing required Pili context headers: %s" % ", ".join(missing)
        )

    ctx_update = {}
    for header_name, ctx_key in HEADER_CONTEXT_MAP:
        val = headers.get(header_name)
        if val:
            try:
                ctx_update[ctx_key] = (
                    val if ctx_key in ("jwt_login", "jwt_email") else int(val)
                )
            except ValueError as exc:
                raise BadRequest(f"Invalid integer header {header_name}") from exc
    return ctx_update


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _pre_dispatch(cls, rule, args):
        """Restore request body from X-Pili-Body header BEFORE dispatcher
        parses the JSON body.

        Call order:
          _pre_dispatch  ←  body injection happens HERE
          Json2Dispatcher.dispatch()  →  checks content_length → parses body
          ir.http._dispatch()  →  user context injection

        If body injection ran in _dispatch (after Json2Dispatcher), Odoo
        would already have parsed the empty body and set request.params={}
        before we could restore it.
        """
        headers = request.httprequest.headers
        body = headers.get("X-Pili-Body")
        if body and body != "{}":
            try:
                json.loads(body)  # validate parseable JSON
            except json.JSONDecodeError as exc:
                raise BadRequest("Invalid X-Pili-Body JSON") from exc

            body_bytes = body.encode("utf-8")
            request.httprequest.stream = BytesIO(body_bytes)
            request.httprequest.content_length = len(body_bytes)
            request.httprequest.__dict__.pop("json", None)
            _logger.debug("[PILI-HTTP] Restored body from X-Pili-Body (%d bytes)", len(body))

        if _is_mobile_json2_request():
            ctx_update = _collect_pili_context(headers)
            if ctx_update:
                _logger.debug("[PILI-HTTP] Pre-dispatch context: %s", ctx_update)
                request.update_context(**ctx_update)

        model_name = args.get("__model__")
        method_name = args.get("__method__")
        alias = MOBILE_JSON2_METHOD_ALIASES.get((model_name, method_name))
        if alias:
            args["__method__"] = alias
            path = request.httprequest.path or ""
            if path.endswith(f"/{method_name}"):
                request.httprequest.path = path[: -len(method_name)] + alias
            _logger.debug(
                "[PILI-HTTP] Aliased %s.%s -> %s",
                model_name,
                method_name,
                alias,
            )
        return super()._pre_dispatch(rule, args)

    @classmethod
    def _dispatch(cls, endpoint):
        """Inject Pili user context from custom HTTP headers."""
        headers = request.httprequest.headers
        if _is_mobile_json2_request():
            ctx_update = _collect_pili_context(headers)
            if ctx_update:
                _logger.debug("[PILI-HTTP] Dispatch context: %s", ctx_update)
                request.update_context(**ctx_update)
        return super()._dispatch(endpoint)
