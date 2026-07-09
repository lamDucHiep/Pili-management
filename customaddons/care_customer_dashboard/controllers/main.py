# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class CareLoyaltyController(http.Controller):

    @http.route(["/shop/care/redeem_points"], type="json", auth="public", website=True)
    def redeem_points(self, points=0, **post):
        try:
            order = getattr(request, "cart", None)
            if not order and hasattr(request, "website"):
                order = request.website._get_and_cache_current_cart()
                
            if not order or not order.partner_id:
                return {"error": "Order or partner not found."}

            order.write({"care_loyalty_points_redeemed": points})
            order._apply_points_redemption()
            return {"success": True}
        except Exception as e:
            return {"error": str(e)}

    @http.route(["/shop/care/redeem_coins"], type="json", auth="public", website=True)
    def redeem_coins(self, coins=0, **post):
        try:
            order = getattr(request, "cart", None)
            if not order and hasattr(request, "website"):
                order = request.website._get_and_cache_current_cart()
                
            if not order or not order.partner_id:
                return {"error": "Order or partner not found."}

            order.write({"care_coin_redeemed": coins})
            order._apply_coin_redemption()
            return {"success": True}
        except Exception as e:
            return {"error": str(e)}
