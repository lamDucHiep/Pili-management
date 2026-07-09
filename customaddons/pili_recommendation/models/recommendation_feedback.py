# -*- coding: utf-8 -*-

from odoo import models, fields


class PiliRecommendationFeedback(models.Model):
    _name = "pili.recommendation.feedback"
    _description = "Pili Recommendation Feedback"
    _order = "timestamp desc"

    partner_id = fields.Many2one("res.partner", string="Customer", ondelete="set null")
    session_key = fields.Char(string="Session Key", index=True)
    product_tmpl_id = fields.Many2one("product.template", string="Product Template", required=True, ondelete="cascade")
    feedback_type = fields.Selection(
        [
            ("relevant", "Relevant / Phù hợp"),
            ("not_relevant", "Not Relevant / Không phù hợp"),
            ("wrong_style", "Wrong Style / Sai phong cách"),
            ("wrong_color", "Wrong Color / Sai màu sắc"),
            ("already_owned", "Already Owned / Đã sở hữu"),
        ],
        string="Feedback Type",
        required=True,
    )
    context = fields.Char(string="Recommendation Context", help="e.g. similar, outfit, for-you")
    timestamp = fields.Datetime(string="Timestamp", default=fields.Datetime.now, required=True)
