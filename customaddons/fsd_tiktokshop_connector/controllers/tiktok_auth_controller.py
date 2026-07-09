# -*- coding: utf-8 -*-
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class TikTokAuthController(http.Controller):
    @http.route(
        "/tiktokshop/auth/callback",
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
    )
    def tiktok_auth_callback(self, **kwargs):
        state = kwargs.get("state") or ""
        config = request.env["tiktok.shop.config"]._find_by_oauth_state(state)
        if not config:
            return request.make_response(
                "TikTok authorization failed: invalid or expired state/API key. Please retry from Odoo.",
                headers=[("Content-Type", "text/plain; charset=utf-8")],
                status=400,
            )
        try:
            shop = config.process_authorization_callback(kwargs)
            message = "TikTok authorization completed for %s." % shop.name
            status = 200
        except Exception as err:
            _logger.exception("TikTok authorization callback failed for config %s", config.id)
            config.sudo().write({"auth_message": str(err)})
            message = "TikTok authorization failed. Please retry from Odoo."
            status = 400
        return request.make_response(
            message,
            headers=[("Content-Type", "text/plain; charset=utf-8")],
            status=status,
        )
