# -*- coding: utf-8 -*-
from datetime import timedelta
import json

from odoo import api, fields, models


class PiliSmartFitLog(models.Model):
    _name = "pili.smart.fit.log"
    _description = "Pili SmartFit Log"
    _order = "submitted_at desc, create_date desc, id desc"
    _rec_name = "name"

    name = fields.Char(compute="_compute_name", store=True)
    prediction_id = fields.Char(required=True, index=True)
    status = fields.Char(default="submitted", required=True, index=True)
    category = fields.Char(default="auto")
    product_tmpl_id = fields.Many2one(
        "product.template",
        string="Product",
        index=True,
        ondelete="set null",
    )
    product_variant_id = fields.Many2one(
        "product.product",
        string="Product Variant",
        index=True,
        ondelete="set null",
    )
    product_name_snapshot = fields.Char(string="Product Name Snapshot")
    product_default_code = fields.Char(string="Product Code")
    model_image_url = fields.Char(string="Model Image URL", required=True)
    garment_image_url = fields.Char(string="Garment Image URL", required=True)
    result_image_url = fields.Char(string="Result Image URL")
    result_output_json = fields.Text(string="Result Output JSON")
    error_json = fields.Text(string="Error JSON")
    credits_used = fields.Char(string="Credits Used")
    credits_used_value = fields.Float(
        string="Credits Used Value",
        compute="_compute_dashboard_metrics",
        store=True,
        readonly=True,
    )
    created_by_id = fields.Many2one(
        "res.users",
        string="Created By",
        index=True,
        ondelete="set null",
    )
    creator_partner_id = fields.Many2one(
        "res.partner",
        string="Creator Partner",
        index=True,
        ondelete="set null",
    )
    creator_snapshot_json = fields.Text(string="Creator Snapshot JSON")
    request_payload_json = fields.Text(string="Request Payload JSON")
    submitted_at = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    completed_at = fields.Datetime(index=True)
    processing_seconds = fields.Float(
        string="Processing Time (Seconds)",
        compute="_compute_dashboard_metrics",
        store=True,
        readonly=True,
    )
    source = fields.Selection(
        [("api_midware", "API Middleware")],
        default="api_midware",
        required=True,
    )

    _sql_constraints = [
        (
            "prediction_id_unique",
            "unique(prediction_id)",
            "A SmartFit log already exists for this prediction.",
        ),
    ]

    @api.depends("prediction_id", "status")
    def _compute_name(self):
        for record in self:
            reference = record.prediction_id or record.id or "New"
            record.name = "SmartFit %s - %s" % (reference, record.status or "unknown")

    @api.depends("credits_used", "submitted_at", "completed_at")
    def _compute_dashboard_metrics(self):
        for record in self:
            record.credits_used_value = record._parse_credits_used(record.credits_used)
            if record.submitted_at and record.completed_at:
                duration = record.completed_at - record.submitted_at
                record.processing_seconds = max(duration.total_seconds(), 0.0)
            else:
                record.processing_seconds = 0.0

    @api.model
    def _parse_credits_used(self, value):
        if not value:
            return 0.0
        try:
            return float(value)
        except (TypeError, ValueError):
            pass

        try:
            payload = json.loads(value)
        except (TypeError, ValueError, json.JSONDecodeError):
            return 0.0

        if isinstance(payload, dict):
            for key in ("credits_used", "credits", "amount", "value"):
                try:
                    return float(payload.get(key, 0.0) or 0.0)
                except (TypeError, ValueError):
                    continue
        return 0.0

    @api.model
    def get_dashboard_data(self, period="30"):
        domain = []
        period_days = self._get_dashboard_period_days(period)
        if period_days:
            domain.append(("submitted_at", ">=", fields.Datetime.now() - timedelta(days=period_days)))

        logs = self.search(domain, order="submitted_at asc")
        summary = {
            "total_tryons": len(logs),
            "completed_tryons": len(logs.filtered(lambda log: log.status == "completed")),
            "failed_tryons": len(logs.filtered(lambda log: log.status == "failed")),
            "total_credits_used": sum(logs.mapped("credits_used_value")),
        }

        daily_counts = {}
        for log in logs:
            if not log.submitted_at:
                continue
            day_key = fields.Datetime.to_datetime(log.submitted_at).date().isoformat()
            daily_counts[day_key] = daily_counts.get(day_key, 0) + 1

        top_products = {}
        for log in logs:
            product = log.product_tmpl_id
            if not product:
                continue
            product_data = top_products.setdefault(
                product.id,
                {
                    "product_id": product.id,
                    "product_name": product.display_name,
                    "tryon_count": 0,
                    "credits_used": 0.0,
                },
            )
            product_data["tryon_count"] += 1
            product_data["credits_used"] += log.credits_used_value

        return {
            "summary": summary,
            "daily_tryons": [
                {"date": day_key, "count": count}
                for day_key, count in sorted(daily_counts.items())
            ],
            "top_products": sorted(
                top_products.values(),
                key=lambda item: (-item["tryon_count"], item["product_name"]),
            )[:10],
            "period": period,
        }

    @api.model
    def _get_dashboard_period_days(self, period):
        period_map = {
            "7": 7,
            "30": 30,
            "90": 90,
            "all": 0,
        }
        return period_map.get(str(period), 30)
