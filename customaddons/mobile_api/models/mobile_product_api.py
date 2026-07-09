

import re
import time

from odoo import _, api, models
from odoo.exceptions import UserError, ValidationError

EXCLUDED_CATEGORY_NAMES = {
    "deliveries",
    "noi bo",
    "expense",
    "expenses",
    "service",
    "services",
    "goods",
}


class MobileProductAPI(models.AbstractModel):
    _name = "mobile.product.api"
    _description = "Mobile Product API"
    _inherit = "mobile.base.api"

    @api.model
    def _strip_html(self, text):
        if not text:
            return ""
        return re.sub(r"<[^>]+>", "", str(text)).strip()

    @api.model
    def _mobile_catalog_domain(self, category_id=None, search=None):
        domain = [
            ("active", "=", True),
            ("sale_ok", "=", True),
            ("list_price", ">", 1000),
            ("image_1920", "!=", False),
        ]
        if category_id:
            domain.append(("categ_id", "child_of", int(category_id)))
        if search:
            search_domain = [
                "|",
                "|",
                ("name", "ilike", search),
                ("default_code", "ilike", search),
                ("barcode", "ilike", search),
            ]
            domain.extend(search_domain)
        return domain

    @api.model
    def _serialize_product_summary(self, tmpl):
        image_data = tmpl.image_256 or tmpl.image_128 or False
        if image_data:
            image_b64 = image_data if isinstance(image_data, str) else image_data.decode("utf-8")
            image_url = f"data:image/png;base64,{image_b64}"
        else:
            image_url = ""
        return {
            "id": tmpl.id,
            "name": tmpl.name or "",
            "list_price": tmpl.list_price,
            "sales_count": tmpl.sales_count or 0,
            "description_sale": self._strip_html(tmpl.description_sale or ""),
            "categ_id": tmpl.categ_id.id if tmpl.categ_id else False,
            "currency_id": tmpl.currency_id.id if tmpl.currency_id else False,
            "qty_available": tmpl.qty_available or 0,
            "image_1920": image_url,
            "discount": 0,
            "public_categ_ids": tmpl.public_categ_ids.ids if tmpl.public_categ_ids else [],
        }

    @api.model
    def list(self, categoryId=None, limit=20, page=1, order=None, search=None):
        limit = min(int(limit or 20), 200)
        page = max(int(page or 1), 1)
        offset = (page - 1) * limit
        domain = self._mobile_catalog_domain(
            category_id=categoryId, search=search,
        )
        safe_order = "id desc"
        if order in ("id", "name", "list_price", "create_date", "write_date"):
            safe_order = f"{order} desc"
        total = self.env["product.template"].sudo().search_count(domain)
        templates = self.env["product.template"].sudo().search(
            domain, order=safe_order, limit=limit, offset=offset,
        )
        data = [self._serialize_product_summary(t) for t in templates]
        return {
            "success": True,
            "data": data,
            "total": total,
            "page": page,
            "limit": limit,
        }

    @api.model
    def categories(self):
        cats = self.env["product.category"].sudo().search([], limit=100)
        data = []
        for cat in cats:
            name_lower = (cat.name or "").strip().lower()
            if name_lower in EXCLUDED_CATEGORY_NAMES:
                continue
            data.append({"id": cat.id, "name": cat.name, "image_128": ""})
        return {"success": True, "data": data}

    @api.model
    def best_selling(self, limit=10):
        return self.list(limit=limit, order="id desc")

    @api.model
    def featured(self, section=None, limit=8):
        limit = min(int(limit or 8), 100)
        domain = self._mobile_catalog_domain()
        if section == "men":
            domain.append(("categ_id.name", "ilike", "NAM"))
        elif section == "women":
            domain.append(("categ_id.name", "ilike", "NỮ"))
        templates = self.env["product.template"].sudo().search(
            domain, order="id desc", limit=limit,
        )
        data = [
            {
                "id": t.id,
                "name": t.name or "",
                "list_price": t.list_price,
                "categ_id": t.categ_id.id if t.categ_id else False,
                "sales_count": t.sales_count or 0,
                "qty_available": t.qty_available or 0,
                "image_1920": (
                    f"data:image/png;base64,{t.image_256.decode('utf-8') if isinstance(t.image_256, bytes) else t.image_256}"
                    if t.image_256
                    else (
                        f"data:image/png;base64,{t.image_128.decode('utf-8') if isinstance(t.image_128, bytes) else t.image_128}"
                        if t.image_128
                        else ""
                    )
                ),
            }
            for t in templates
        ]
        return {"success": True, "data": data}

    @api.model
    def detail(self, id=None):
        if not id:
            return {"success": False, "error": "id_required"}
        tmpl = self.env["product.template"].sudo().browse(int(id))
        if not tmpl.exists():
            return {"success": False, "error": "not_found"}
        variants = self.env["product.product"].sudo().search(
            [("product_tmpl_id", "=", tmpl.id)],
        )
        variant_data = []
        for v in variants:
            # Use product.attribute.value IDs so they match attributeLines.values[].id.
            # Variants store product.template.attribute.value IDs which mobile cannot
            # cross-match with the attribute picker options.
            attr_value_ids = (
                v.product_template_attribute_value_ids.product_attribute_value_id.ids
                if v.product_template_attribute_value_ids
                else []
            )
            variant_data.append(
                {
                    "id": v.id,
                    "display_name": v.display_name or "",
                    "default_code": v.default_code or "",
                    "barcode": v.barcode or "",
                    "qty_available": v.qty_available or 0,
                    "free_qty": v.free_qty if "free_qty" in v._fields else 0,
                    "virtual_available": v.virtual_available or 0,
                    "lst_price": v.lst_price,
                    "image_variant_128": v.image_variant_128 or False,
                    "attribute_value_ids": attr_value_ids,
                },
            )
        attribute_lines = []
        for line in tmpl.attribute_line_ids:
            attr = line.attribute_id
            values = []
            for val in line.value_ids:
                values.append(
                    {
                        "id": val.id,
                        "name": val.name or "",
                        "html_color": val.html_color or "",
                    },
                )
            attribute_lines.append(
                {
                    "id": line.id,
                    "attribute_id": [attr.id, attr.name or ""],
                    "values": values,
                },
            )
        images = []
        if tmpl.image_1920:
            tmpl_b64 = tmpl.image_1920 if isinstance(tmpl.image_1920, str) else tmpl.image_1920.decode("utf-8")
            images.append({"uri": f"data:image/png;base64,{tmpl_b64}"})
        for v in variants:
            if v.image_variant_1024:
                var_b64 = v.image_variant_1024 if isinstance(v.image_variant_1024, str) else v.image_variant_1024.decode("utf-8")
                images.append({"uri": f"data:image/png;base64,{var_b64}"})
        stock_quantity = 0
        for v in variants:
            free_qty = v.free_qty if "free_qty" in v._fields else 0
            virtual = v.virtual_available or 0
            stock_qty = v.qty_available or 0
            stock_quantity = max(
                stock_quantity,
                max(0, int(free_qty or virtual or stock_qty or 0)),
            )
        if not stock_quantity:
            stock_quantity = max(0, int(tmpl.qty_available or 0))
        rating_stats = self.env["rating.rating"].get_product_rating_stats(
            [tmpl.id],
        )
        stats = rating_stats.get(tmpl.id, {})
        return {
            "success": True,
            "data": {
                "id": tmpl.id,
                "name": tmpl.name or "",
                "list_price": tmpl.list_price,
                "description_sale": self._strip_html(tmpl.description_sale or ""),
                "image_128": tmpl.image_128 or False,
                "currency_id": tmpl.currency_id.id if tmpl.currency_id else False,
                "sales_count": tmpl.sales_count or 0,
                "categ_id": tmpl.categ_id.id if tmpl.categ_id else False,
                "default_code": tmpl.default_code or "",
                "barcode": tmpl.barcode or "",
                "weight": tmpl.weight or 0,
                "variants": variant_data,
                "attributeLines": attribute_lines,
                "images": images,
                "stock_quantity": stock_quantity,
                "rating_avg": stats.get("avg", 0),
                "rating_count": stats.get("count", 0),
            },
        }

    @api.model
    def image(self, model=None, id=None, field=None):
        if not model or not id or not field:
            return {"success": False, "error": "missing_params"}
        if model not in ("product.template", "product.product"):
            return {"success": False, "error": "invalid_model"}
        allowed_fields = {
            "image_128",
            "image_256",
            "image_512",
            "image_1024",
            "image_1920",
            "image_variant_128",
            "image_variant_256",
            "image_variant_512",
            "image_variant_1024",
        }
        if field not in allowed_fields:
            return {"success": False, "error": "invalid_field"}
        record = self.env[model].sudo().browse(int(id))
        if not record.exists():
            return {"success": False, "error": "not_found"}
        image_data = record[field] if field in record._fields else False
        if not image_data:
            return {"success": False, "error": "no_image"}
        return {
            "success": True,
            "data": image_data if isinstance(image_data, str) else image_data.decode("utf-8"),
        }

    @api.model
    def _resolve_variant(self, template_id, variant_id=None):
        if variant_id:
            variant = self.env["product.product"].sudo().browse(int(variant_id))
            if not variant.exists() or variant.product_tmpl_id.id != int(template_id):
                return None
            return variant
        return self.env["product.product"].sudo().search(
            [("product_tmpl_id", "=", int(template_id))], order="id asc", limit=1,
        )

    @api.model
    def _check_stock(self, variant, quantity):
        free_qty = getattr(variant, "free_qty", None)
        if free_qty is None:
            free_qty = variant.virtual_available or variant.qty_available
        available = max(0, int(free_qty or 0))
        if available <= 0:
            return {"ok": False, "error": "OUT_OF_STOCK"}
        if quantity > available:
            return {"ok": False, "error": "INSUFFICIENT_STOCK", "available": available}
        return {"ok": True, "available": available}

    @api.model
    def _get_customer_partner(self):
        user = self._current_user()
        if not user:
            return self.env["res.partner"]
        return user.partner_id

    @api.model
    def _get_shipping_address(self, address_id=None):
        partner = self._get_customer_partner()
        if not partner or not partner.exists():
            return self.env["res.partner"]
        if address_id:
            addr = self.env["res.partner"].sudo().browse(int(address_id))
            if addr.exists() and addr.parent_id.id == partner.id and addr.type == "delivery":
                return addr
        default_addr = self.env["res.partner"].sudo().search(
            [("parent_id", "=", partner.id), ("type", "=", "delivery")],
            order="id desc",
            limit=1,
        )
        return default_addr or partner

    @api.model
    def _build_sale_order_lines(self, items):
        lines = []
        for item in items:
            tmpl_id = item.get("templateId")
            qty = int(item.get("quantity") or 1)
            if not tmpl_id or qty <= 0:
                continue
            variant = self._resolve_variant(tmpl_id, item.get("variantId"))
            if not variant:
                continue
            stock = self._check_stock(variant, qty)
            if not stock["ok"]:
                raise ValidationError(
                    _("Product %s: %s") % (variant.display_name, stock["error"]),
                )
            lines.append(
                [
                    0,
                    0,
                    {
                        "product_id": variant.id,
                        "name": variant.display_name,
                        "product_uom_qty": qty,
                        "product_uom_id": variant.uom_id.id,
                        "price_unit": variant.lst_price,
                    },
                ],
            )
        return lines

    @api.model
    @api.model
    def _get_shipping_product(self):
        product = self.env["product.product"].sudo().search(
            [
                "|",
                "|",
                ("default_code", "in", ["SHIP", "SHIPPING"]),
                ("default_code", "ilike", "GHN"),
                ("default_code", "ilike", "GHTK"),
            ],
            limit=1,
        )
        if product:
            return product
        return self.env["product.product"].sudo().search(
            [
                ("type", "=", "service"),
                "|",
                ("name", "ilike", "vận chuyển"),
                ("name", "ilike", "shipping"),
            ],
            limit=1,
        )

    @api.model
    def _shipping_line_command(self, shipping_rate_key=None, address_id=None, items=None):
        if not shipping_rate_key:
            return False
        cached = self.env["mobile.shipment.api"].sudo().get_cached_rate(
            shipping_rate_key,
            address_id,
            items,
        )
        if not cached:
            raise ValidationError(_("Shipping rate expired. Please re-select a shipping method."))
        option = cached.get("option") or {}
        fee = float(option.get("fee") or 0)
        product = self._get_shipping_product()
        if not product:
            raise ValidationError(_("Shipping product is not configured"))
        name = "Phí vận chuyển"
        carrier = option.get("carrier_name") or ""
        service = option.get("service_name") or ""
        if carrier or service:
            name = "%s - %s" % (name, " ".join(part for part in (carrier, service) if part))
        return (
            0,
            0,
            {
                "product_id": product.id,
                "name": name,
                "product_uom_qty": 1,
                "product_uom_id": product.uom_id.id,
                "price_unit": fee,
            },
        )

    @api.model
    def _create_draft_sale_order(self, items, address_id=None, shipping_rate_key=None):
        partner = self._get_customer_partner()
        if not partner or not partner.exists():
            raise ValidationError(_("Customer not found"))
        lines = self._build_sale_order_lines(items)
        if not lines:
            raise ValidationError(_("No valid items to add"))
        shipping_line = self._shipping_line_command(
            shipping_rate_key,
            address_id,
            items,
        )
        if shipping_line:
            lines.append(shipping_line)
        shipping_addr = self._get_shipping_address(address_id)
        vals = {
            "partner_id": partner.id,
            "partner_invoice_id": partner.id,
            "partner_shipping_id": shipping_addr.id or partner.id,
            "origin": "PILI Mobile App",
            "client_order_ref": f"APP-{int(time.time())}",
            "order_line": lines,
        }
        if shipping_rate_key and "pili_goship_shipping_rate_key" in self.env["sale.order"]._fields:
            vals["pili_goship_shipping_rate_key"] = shipping_rate_key
        return self.env["sale.order"].sudo().create(vals)

    @api.model
    def _apply_promotion_and_rewards(self, order, promotion_code=None):
        if promotion_code:
            result = order.pili_mobile_apply_promotion_code(promotion_code)
            if not result.get("success"):
                raise ValidationError(
                    result.get("error", "Promotion code failed"),
                )
        order.pili_mobile_apply_automatic_rewards()

    @api.model
    def _serialize_sale_order_quote(self, order, items=None, promotion_code=None):
        lines_data = []
        for line in order.order_line:
            lines_data.append(
                {
                    "id": line.id,
                    "product_id": line.product_id.id if line.product_id else False,
                    "product_name": line.name or "",
                    "name": line.name or "",
                    "quantity": line.product_uom_qty,
                    "unit_price": line.price_unit,
                    "discount": line.discount or 0,
                    "subtotal": line.price_subtotal,
                    "tax": line.price_tax,
                    "total": line.price_total,
                    "is_reward_line": bool(line.is_reward_line) if hasattr(line, "is_reward_line") else False,
                    "reward_id": line.reward_id.id if hasattr(line, "reward_id") and line.reward_id else False,
                    "coupon_id": line.coupon_id.id if hasattr(line, "coupon_id") and line.coupon_id else False,
                },
            )
        reward_amount = 0
        if hasattr(order, "reward_amount"):
            reward_amount = order.reward_amount or 0
        coupons = []
        if hasattr(order, "applied_coupon_ids") and order.applied_coupon_ids:
            for card in order.applied_coupon_ids:
                coupons.append(
                    {
                        "id": card.id,
                        "code": card.code or "",
                        "program_id": card.program_id.id if card.program_id else False,
                        "points": card.points if hasattr(card, "points") else 0,
                    },
                )
        shipping_fee = sum(
            line.price_subtotal
            for line in order.order_line
            if line.product_id and line.product_id.type == "service"
            and (line.product_id.default_code in ("SHIP", "SHIPPING", "GHN", "GHTK")
                 or "phí vận chuyển" in (line.name or "").lower())
        )
        product_subtotal = order.amount_untaxed - shipping_fee
        return {
            "order_id": order.id,
            "order_name": order.name,
            "product": items[0] if items and len(items) == 1 else None,
            "items": items or [],
            "lines": lines_data,
            "subtotal": product_subtotal,
            "tax_amount": order.amount_tax,
            "tax_rate": 0,
            "shipping_fee": shipping_fee,
            "total": order.amount_total,
            "reward_amount": reward_amount,
            "promotion": {
                "code": promotion_code or None,
                "coupons": coupons,
                "discount_amount": reward_amount,
            },
        }

    @api.model
    def quote_preview(self, templateId=None, variantId=None, quantity=1,
                      promotionCode=None, addressId=None, shippingRateKey=None):
        if not templateId:
            return {"success": False, "error": "templateId_required"}
        quantity = int(quantity or 1)
        if quantity <= 0:
            return {"success": False, "error": "invalid_quantity"}
        items = [{"templateId": templateId, "variantId": variantId, "quantity": quantity}]
        try:
            order = self._create_draft_sale_order(
                items,
                address_id=addressId,
                shipping_rate_key=shippingRateKey,
            )
            self._apply_promotion_and_rewards(order, promotionCode)
            result = self._serialize_sale_order_quote(order, items, promotionCode)
            order.sudo().unlink()
            return {"success": True, "data": result}
        except ValidationError as exc:
            return {"success": False, "error": str(exc)}
        except (UserError, Exception) as exc:
            if "order" in dir() and order:
                order.sudo().unlink()
            return {"success": False, "error": str(exc)}

    @api.model
    def cart_preview(self, items=None, promotionCode=None,
                     addressId=None, shippingRateKey=None):
        if not items or not isinstance(items, list):
            return {"success": False, "error": "items_required"}
        normalized = []
        for item in items:
            tmpl_id = item.get("templateId")
            if not tmpl_id:
                continue
            qty = min(int(item.get("quantity") or 1), 99)
            if qty <= 0:
                continue
            normalized.append(
                {
                    "templateId": tmpl_id,
                    "variantId": item.get("variantId"),
                    "quantity": qty,
                },
            )
        if not normalized:
            return {"success": False, "error": "cart_empty"}
        try:
            order = self._create_draft_sale_order(
                normalized,
                address_id=addressId,
                shipping_rate_key=shippingRateKey,
            )
            self._apply_promotion_and_rewards(order, promotionCode)
            result = self._serialize_sale_order_quote(order, normalized, promotionCode)
            order.sudo().unlink()
            return {"success": True, "data": result}
        except ValidationError as exc:
            return {"success": False, "error": str(exc)}
        except (UserError, Exception) as exc:
            if "order" in dir() and order:
                order.sudo().unlink()
            return {"success": False, "error": str(exc)}

    @api.model
    def apply_promotion(self, **kwargs):
        return self.quote_preview(**kwargs)

    @api.model
    def buy(self, templateId=None, variantId=None, quantity=1,
            promotionCode=None, addressId=None, shippingRateKey=None):
        if not templateId:
            return {"success": False, "error": "templateId_required"}
        quantity = int(quantity or 1)
        items = [{"templateId": templateId, "variantId": variantId, "quantity": quantity}]
        try:
            order = self._create_draft_sale_order(
                items,
                address_id=addressId,
                shipping_rate_key=shippingRateKey,
            )
            self._apply_promotion_and_rewards(order, promotionCode)
            order_data = {
                "id": order.id,
                "name": order.name,
                "state": order.state,
                "amount_total": order.amount_total,
                "partner_id": order.partner_id.id,
                "order_line": order.order_line.ids,
            }
            return {"success": True, "order": order_data}
        except ValidationError as exc:
            return {"success": False, "error": str(exc)}
        except (UserError, Exception) as exc:
            return {"success": False, "error": str(exc)}

    @api.model
    def cart_buy(self, items=None, promotionCode=None, addressId=None,
                 shippingRateKey=None, paymentMethod=None):
        if not items or not isinstance(items, list):
            return {"success": False, "error": "items_required"}
        normalized = []
        for item in items:
            tmpl_id = item.get("templateId")
            if not tmpl_id:
                continue
            qty = min(int(item.get("quantity") or 1), 99)
            if qty <= 0:
                continue
            normalized.append(
                {
                    "templateId": tmpl_id,
                    "variantId": item.get("variantId"),
                    "quantity": qty,
                },
            )
        if not normalized:
            return {"success": False, "error": "cart_empty"}
        try:
            order = self._create_draft_sale_order(
                normalized,
                address_id=addressId,
                shipping_rate_key=shippingRateKey,
            )
            self._apply_promotion_and_rewards(order, promotionCode)
            order_data = {
                "id": order.id,
                "name": order.name,
                "state": order.state,
                "amount_total": order.amount_total,
                "partner_id": order.partner_id.id,
                "order_line": order.order_line.ids,
            }
            result = {"success": True, "order": order_data}
            if paymentMethod == "payos":
                payment_result = self.env["payment.transaction"].create_payos_checkout(
                    order.id,
                    return_url="/api/v1/payments/payos/return",
                    cancel_url="/api/v1/payments/payos/cancel",
                )
                result["payment"] = payment_result
            return result
        except ValidationError as exc:
            return {"success": False, "error": str(exc)}
        except (UserError, Exception) as exc:
            return {"success": False, "error": str(exc)}
