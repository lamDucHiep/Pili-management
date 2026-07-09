
from odoo import api, models


class MobileNotificationAPI(models.AbstractModel):
    _name = "mobile.notification.api"
    _description = "Mobile Notification API"
    _inherit = "mobile.base.api"


    @api.model
    def list(self, limit=50, unreadOnly=None):
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        limit = min(int(limit or 50), 200)
        domain = [("partner_id", "=", partner.id)]
        if unreadOnly:
            domain.append(("is_read", "=", False))
        notifications = self.env["pili.mobile.notification"].sudo().search(
            domain, order="create_date desc", limit=limit,
        )
        data = [
            {
                "id": n.id,
                "title": n.title or "",
                "body": n.body or "",
                "type": n.notification_type or "system",
                "is_read": n.is_read,
                "date": str(n.create_date) if n.create_date else "",
                "related_model": n.related_model or "",
                "related_id": n.related_id or 0,
            }
            for n in notifications
        ]
        unread_count = self.env["pili.mobile.notification"].sudo().search_count(
            [("partner_id", "=", partner.id), ("is_read", "=", False)],
        )
        return {
            "success": True,
            "data": data,
            "unread_count": unread_count,
        }

    @api.model
    def read_all(self):
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        notifications = self.env["pili.mobile.notification"].sudo().search(
            [("partner_id", "=", partner.id), ("is_read", "=", False)],
        )
        count = len(notifications)
        if notifications:
            notifications.write({"is_read": True})
        return {"success": True, "marked_count": count}

    @api.model
    def mark_read(self, id=None):
        if not id:
            return {"success": False, "error": "id_required"}
        partner = self._current_partner()
        if not partner or not partner.exists():
            return {"success": False, "error": "no_partner"}
        notification = self.env["pili.mobile.notification"].sudo().search(
            [("id", "=", int(id)), ("partner_id", "=", partner.id)], limit=1,
        )
        if not notification:
            return {"success": False, "error": "not_found"}
        notification.write({"is_read": True})
        return {"success": True}
