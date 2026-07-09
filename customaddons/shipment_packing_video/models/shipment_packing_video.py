# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ShipmentPackingVideo(models.Model):
    _name = "shipment.packing.video"
    _description = "Shipment Packing Video"
    _order = "create_date desc, id desc"
    _rec_name = "name"

    name = fields.Char(compute="_compute_name", store=True)
    tracking_code = fields.Char(required=True, index=True)
    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sale Order",
        index=True,
        ondelete="set null",
    )
    picking_id = fields.Many2one(
        "stock.picking",
        string="Picking",
        index=True,
        ondelete="set null",
    )
    video_filename = fields.Char(required=True)
    video_url = fields.Char(string="Video URL", required=True)
    mimetype = fields.Char()
    file_size = fields.Integer()
    start_time = fields.Datetime()
    end_time = fields.Datetime()
    duration_seconds = fields.Integer(compute="_compute_duration_seconds", store=True)
    recorded_by_id = fields.Many2one(
        "res.users",
        string="Recorded By",
        ondelete="set null",
    )
    source = fields.Selection(
        [("employee_app", "Employee App")],
        default="employee_app",
        required=True,
    )
    api_reference = fields.Char(index=True)
    note = fields.Text()

    @api.depends("tracking_code", "sale_order_id", "picking_id")
    def _compute_name(self):
        for record in self:
            reference = record.picking_id.name or record.sale_order_id.name or record.tracking_code
            record.name = "Packing video - %s" % reference

    @api.depends("start_time", "end_time")
    def _compute_duration_seconds(self):
        for record in self:
            if not record.start_time or not record.end_time:
                record.duration_seconds = 0
                continue

            delta = fields.Datetime.to_datetime(record.end_time) - fields.Datetime.to_datetime(record.start_time)
            record.duration_seconds = max(0, int(delta.total_seconds()))
