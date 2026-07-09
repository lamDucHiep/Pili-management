# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TikTokOrderSyncWizard(models.TransientModel):
    _name = "tiktok.order.sync.wizard"
    _description = "TikTok Order Sync Wizard"

    shop_id = fields.Many2one("tiktok.shop", required=True, ondelete="cascade")
    date_from = fields.Datetime(required=True, default=lambda self: fields.Datetime.now())
    date_to = fields.Datetime()
    status = fields.Char()
    limit = fields.Integer(default=50)
    force_update_existing = fields.Boolean(default=False)
    create_missing_orders = fields.Boolean(default=True)

    def action_sync_orders(self):
        self.ensure_one()
        if not self.shop_id:
            raise UserError(_("TikTok shop is required."))
        summary = TikTokService(self.env, self.shop_id.config_id, shop=self.shop_id).sync_orders_for_shop(
            self.shop_id,
            since=self.date_from,
            until=self.date_to,
            status=self.status or False,
            limit=max(1, self.limit or 50),
            force_update_existing=self.force_update_existing,
            create_missing_orders=self.create_missing_orders,
            manual=True,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok Orders"),
                "message": _(
                    "Order sync finished. Created: %(created)s, Updated: %(updated)s, Skipped: %(skipped)s, Errors: %(errors)s"
                )
                % summary,
                "type": "success" if not summary["errors"] else "warning",
                "sticky": False,
                "next": {
                    "type": "ir.actions.act_window",
                    "res_model": "tiktok.order.binding",
                    "name": _("TikTok Orders"),
                    "view_mode": "list,form",
                    "views": [(False, "list"), (False, "form")],
                    "domain": [("shop_id", "=", self.shop_id.id)],
                    "target": "current",
                },
            },
        }
