# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    packing_video_ids = fields.One2many(
        "shipment.packing.video",
        "picking_id",
        string="Packing Videos",
    )
    packing_video_count = fields.Integer(compute="_compute_packing_video_count")

    @api.depends("packing_video_ids")
    def _compute_packing_video_count(self):
        for picking in self:
            picking.packing_video_count = len(picking.packing_video_ids)

    def action_view_packing_videos(self):
        action = self.env["ir.actions.actions"]._for_xml_id(
            "shipment_packing_video.action_shipment_packing_video"
        )
        action["domain"] = [("picking_id", "in", self.ids)]
        if len(self) == 1:
            action["context"] = {
                "default_picking_id": self.id,
                "default_sale_order_id": self.sale_id.id,
                "default_tracking_code": getattr(self, "carrier_tracking_ref", False),
            }
        return action
