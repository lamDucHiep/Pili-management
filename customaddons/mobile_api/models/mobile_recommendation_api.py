import logging

from odoo import api, models


_logger = logging.getLogger(__name__)


class MobileRecommendationAPI(models.AbstractModel):
    _name = "mobile.recommendation.api"
    _description = "Mobile Recommendation API"
    _inherit = "mobile.base.api"


    @api.model
    def for_you(self, limit=10):
        try:
            limit = max(1, min(int(limit or 10), 50))
        except (TypeError, ValueError):
            limit = 10
        partner = self._current_partner()
        tmpl_model = self.env["product.template"].sudo()

        domain = []
        if partner and partner.exists():
            domain = [("partner_id", "=", partner.id)]
        elif self.env.context.get("jwt_login"):
            domain = [("session_key", "=", self.env.context["jwt_login"])]

        if domain:
            try:
                recent_events = self.env["pili.recommendation.event"].sudo().search(
                    domain,
                    order="timestamp desc",
                    limit=10,
                )
                for event in recent_events:
                    product = event.product_tmpl_id.sudo()
                    if not product.exists():
                        continue
                    result = product.get_co_purchased_products(limit=limit)
                    if result:
                        return {"success": True, "data": result}
            except Exception as exc:
                _logger.warning("Failed to build personalized recommendations: %s", exc)

        return {"success": True, "data": tmpl_model.get_trending_products(limit=limit)}

    @api.model
    def similar(self, id=None, limit=10):
        if not id:
            return {"success": False, "error": "id_required"}
        tmpl = self.env["product.template"].sudo().browse(int(id))
        if not tmpl.exists():
            return {"success": False, "error": "not_found"}
        result = tmpl.get_similar_products(limit=limit)
        return {"success": True, "data": result}

    @api.model
    def trending(self, limit=10):
        result = self.env["product.template"].sudo().get_trending_products(limit=limit)
        return {"success": True, "data": result}

    @api.model
    def outfit(self, id=None, limit=10):
        if not id:
            return {"success": False, "error": "id_required"}
        tmpl = self.env["product.template"].sudo().browse(int(id))
        if not tmpl.exists():
            return {"success": False, "error": "not_found"}
        result = tmpl.get_outfit_products(limit=limit)
        return {"success": True, "data": result}

    @api.model
    def record_event(self, payload=None):
        if not payload or not isinstance(payload, dict):
            return {"success": False, "error": "payload_required"}
        partner = self._current_partner()
        if partner and partner.exists():
            payload.setdefault("partner_id", partner.id)
        else:
            payload.setdefault("partner_id", False)
        payload.setdefault("session_key", self.env.context.get("jwt_login", ""))
        return self.env["product.template"].sudo().record_recommendation_event(payload)

    @api.model
    def record_feedback(self, payload=None):
        if not payload or not isinstance(payload, dict):
            return {"success": False, "error": "payload_required"}
        partner = self._current_partner()
        if partner and partner.exists():
            payload.setdefault("partner_id", partner.id)
        return self.env["product.template"].sudo().record_recommendation_feedback(payload)
