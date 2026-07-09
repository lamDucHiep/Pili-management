# -*- coding: utf-8 -*-

from odoo import models, fields


class PiliRecommendationEvent(models.Model):
    _name = "pili.recommendation.event"
    _description = "Pili Recommendation Event"
    _order = "timestamp desc"

    partner_id = fields.Many2one("res.partner", string="Customer", ondelete="set null")
    session_key = fields.Char(string="Session Key", index=True)
    product_tmpl_id = fields.Many2one("product.template", string="Product Template", required=True, ondelete="cascade")
    event_type = fields.Selection(
        [
            ("view", "View"),
            ("add_to_cart", "Add To Cart"),
            ("purchase", "Purchase"),
            ("search", "Search"),
            ("recommendation_click", "Recommendation Click"),
        ],
        string="Event Type",
        required=True,
        index=True,
    )
    source_screen = fields.Char(string="Source Screen")
    metadata_json = fields.Text(string="Metadata JSON")
    timestamp = fields.Datetime(string="Timestamp", default=fields.Datetime.now, required=True, index=True)
