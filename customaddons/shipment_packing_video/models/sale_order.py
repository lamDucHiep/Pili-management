# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    packing_video_ids = fields.One2many(
        "shipment.packing.video",
        "sale_order_id",
        string="Packing Videos",
    )
    packing_video_count = fields.Integer(compute="_compute_packing_video_count")

    @api.depends("packing_video_ids")
    def _compute_packing_video_count(self):
        for order in self:
            order.packing_video_count = len(order.packing_video_ids)

    def action_view_packing_videos(self):
        action = self.env["ir.actions.actions"]._for_xml_id(
            "shipment_packing_video.action_shipment_packing_video"
        )
        action["domain"] = [("sale_order_id", "in", self.ids)]
        if len(self) == 1:
            action["context"] = {
                "default_sale_order_id": self.id,
            }
        return action
