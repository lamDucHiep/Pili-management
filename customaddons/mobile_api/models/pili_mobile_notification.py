
from odoo import fields, models


class PiliMobileNotification(models.Model):
    _name = "pili.mobile.notification"
    _description = "Pili Mobile Notification"
    _order = "create_date desc"
    _rec_name = "title"

    partner_id = fields.Many2one(
        "res.partner", string="Recipient", required=True, index=True, ondelete="cascade",
    )
    title = fields.Char(string="Title", required=True)
    body = fields.Text(string="Body")
    notification_type = fields.Selection(
        [
            ("order", "Order"),
            ("shipment", "Shipment"),
            ("promotion", "Promotion"),
            ("system", "System"),
        ],
        string="Type",
        default="system",
    )
    is_read = fields.Boolean(string="Read", default=False, index=True)
    related_model = fields.Char(string="Related Model")
    related_id = fields.Integer(string="Related Record ID")
    create_date = fields.Datetime(string="Created Date", readonly=True, index=True)
