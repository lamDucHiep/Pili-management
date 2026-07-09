# -*- coding: utf-8 -*-
import json

from odoo import fields, models


class TikTokApiLog(models.Model):
    _name = "tiktok.api.log"
    _description = "TikTok API Log"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True)
    config_id = fields.Many2one(
        "tiktok.shop.config",
        string="Configuration",
        ondelete="set null",
    )
    shop_id = fields.Many2one("tiktok.shop", string="Shop", ondelete="set null")
    endpoint = fields.Char()
    method = fields.Char()
    request_payload = fields.Text()
    response_payload = fields.Text()
    status_code = fields.Integer()
    error_message = fields.Text()
    duration_ms = fields.Integer(string="Duration (ms)")

    def _serialize_log_payload(self, payload):
        if payload in (None, False):
            return False
        if isinstance(payload, str):
            return payload
        return json.dumps(payload, ensure_ascii=False, indent=2, default=str)
