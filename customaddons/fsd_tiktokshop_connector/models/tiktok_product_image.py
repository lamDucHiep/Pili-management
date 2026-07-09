# -*- coding: utf-8 -*-
import base64
import hashlib

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TikTokProductImage(models.Model):
    _name = "tiktok.product.image"
    _description = "TikTok Product Image"
    _order = "binding_id, sequence, id"

    binding_id = fields.Many2one("tiktok.product.binding", required=True, ondelete="cascade")
    shop_id = fields.Many2one(related="binding_id.shop_id", store=True, readonly=True)
    product_tmpl_id = fields.Many2one(related="binding_id.product_tmpl_id", store=True, readonly=True)
    odoo_attachment_id = fields.Many2one("ir.attachment", ondelete="set null")
    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    is_main = fields.Boolean(default=False)
    image_scope = fields.Selection(
        [
            ("shared", "Shared"),
            ("variant", "Variant"),
        ],
        required=True,
        default="shared",
    )
    image_hash = fields.Char(index=True)
    tiktok_uri = fields.Char()
    tiktok_image_id = fields.Char()
    product_variant_ids = fields.Many2many(
        "product.product",
        "tiktok_product_image_product_variant_rel",
        "image_id",
        "product_id",
        string="Variant Targets",
    )
    variant_value_ids = fields.Many2many(
        "product.template.attribute.value",
        "tiktok_product_image_ptav_rel",
        "image_id",
        "ptav_id",
        string="Variant Values",
    )
    variant_display_name = fields.Char(compute="_compute_variant_display_name")
    upload_state = fields.Selection(
        [
            ("pending", "Pending"),
            ("uploaded", "Uploaded"),
            ("error", "Error"),
        ],
        required=True,
        default="pending",
    )
    raw_response = fields.Text()
    last_error = fields.Text()
    last_upload_at = fields.Datetime()
    active = fields.Boolean(default=True)

    @api.depends(
        "image_scope",
        "product_variant_ids.display_name",
        "variant_value_ids.name",
    )
    def _compute_variant_display_name(self):
        for image in self:
            if image.image_scope != "variant":
                image.variant_display_name = False
                continue
            if image.variant_value_ids:
                image.variant_display_name = ", ".join(image.variant_value_ids.mapped("name"))
                continue
            image.variant_display_name = ", ".join(image.product_variant_ids.mapped("display_name"))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._mark_parent_binding_need_update()
        return records

    def write(self, vals):
        result = super().write(vals)
        tracked_fields = {
            "active",
            "image_scope",
            "is_main",
            "name",
            "odoo_attachment_id",
            "product_variant_ids",
            "sequence",
            "tiktok_uri",
            "variant_value_ids",
        }
        if tracked_fields.intersection(vals):
            self._mark_parent_binding_need_update()
        return result

    def _mark_parent_binding_need_update(self):
        bindings = self.mapped("binding_id").filtered(
            lambda binding: binding.tiktok_product_id and binding.sync_status == "synced"
        )
        if bindings:
            bindings.with_context(skip_tiktok_need_update=True).write({"sync_status": "need_update"})

    @api.model
    def action_prepare_product_images(self, binding):
        binding.ensure_one()
        payloads = self._collect_odoo_product_images(binding)
        existing_images = binding.image_ids.with_context(active_test=False)
        existing_by_key = {self._build_image_identity_key_from_record(image): image for image in existing_images}
        active_keys = set()
        for payload in payloads:
            identity_key = self._build_image_identity_key(payload)
            active_keys.add(identity_key)
            existing = existing_by_key.get(identity_key)
            values = {
                "binding_id": binding.id,
                "odoo_attachment_id": payload["attachment_id"],
                "name": payload["name"],
                "sequence": payload["sequence"],
                "is_main": payload["is_main"],
                "image_scope": payload["image_scope"],
                "image_hash": payload["image_hash"],
                "active": True,
                "product_variant_ids": [fields.Command.set(payload["product_variant_ids"])],
                "variant_value_ids": [fields.Command.set(payload["variant_value_ids"])],
            }
            if existing:
                existing.write(values)
            else:
                self.create(values)
        stale_images = existing_images.filtered(
            lambda image: self._build_image_identity_key_from_record(image) not in active_keys
        )
        if stale_images:
            stale_images.write({"active": False})
        return binding.image_ids.filtered(lambda image: image.active)

    @api.model
    def _build_image_identity_key(self, payload):
        return (
            payload.get("image_hash") or "",
            payload.get("image_scope") or "shared",
            tuple(sorted(payload.get("product_variant_ids") or [])),
            tuple(sorted(payload.get("variant_value_ids") or [])),
        )

    @api.model
    def _build_image_identity_key_from_record(self, image):
        return self._build_image_identity_key(
            {
                "image_hash": image.image_hash,
                "image_scope": image.image_scope,
                "product_variant_ids": image.product_variant_ids.ids,
                "variant_value_ids": image.variant_value_ids.ids,
            }
        )

    @api.model
    def _collect_odoo_product_images(self, binding):
        binding.ensure_one()
        payloads = []
        template = binding.product_tmpl_id
        sequence = 10
        if template.image_1920:
            payloads.append(
                self._prepare_image_payload_from_binary(
                    binding=binding,
                    binary_value=template.image_1920,
                    name="%s-main" % (template.display_name or template.name),
                    sequence=sequence,
                    is_main=True,
                    image_scope="shared",
                )
            )
            sequence += 10
        if "product.image" in self.env:
            product_images = self.env["product.image"].search(
                [
                    ("product_tmpl_id", "=", template.id),
                ],
                order="sequence, id",
            )
            for product_image in product_images:
                if not product_image.image_1920:
                    continue
                product_variant_ids, variant_value_ids = self._resolve_variant_targets_from_product_image(
                    binding,
                    product_image,
                )
                payloads.append(
                    self._prepare_image_payload_from_binary(
                        binding=binding,
                        binary_value=product_image.image_1920,
                        name=product_image.name or "%s-extra-%s" % (template.name, product_image.id),
                        sequence=sequence,
                        is_main=False,
                        image_scope="variant" if (product_variant_ids or variant_value_ids) else "shared",
                        product_variant_ids=product_variant_ids,
                        variant_value_ids=variant_value_ids,
                    )
                )
                sequence += 10
        variant_payloads = self._collect_variant_product_images(binding, sequence, existing_payloads=payloads)
        payloads.extend(variant_payloads)
        return payloads

    @api.model
    def _collect_variant_product_images(self, binding, sequence, existing_payloads=None):
        binding.ensure_one()
        payloads = []
        covered_variant_ids = set()
        for payload in existing_payloads or []:
            covered_variant_ids.update(payload.get("product_variant_ids") or [])
        grouped_variants = {}
        active_sku_bindings = binding.sku_binding_ids.filtered(lambda item: item.active and item.product_id)
        for sku_binding in active_sku_bindings:
            variant = sku_binding.product_id
            if variant.id in covered_variant_ids or not variant.image_1920:
                continue
            if binding.product_tmpl_id.image_1920 and variant.image_1920 == binding.product_tmpl_id.image_1920:
                continue
            image_hash = hashlib.sha1(base64.b64decode(variant.image_1920)).hexdigest()
            group = grouped_variants.setdefault(
                image_hash,
                {
                    "binary_value": variant.image_1920,
                    "name": "%s-variant-%s" % (binding.product_tmpl_id.name, variant.id),
                    "sequence": sequence,
                    "product_variant_ids": [],
                    "variant_value_ids": set(variant.product_template_attribute_value_ids.ids),
                },
            )
            group["product_variant_ids"].append(variant.id)
            group["variant_value_ids"] &= set(variant.product_template_attribute_value_ids.ids)
        for group in grouped_variants.values():
            payloads.append(
                self._prepare_image_payload_from_binary(
                    binding=binding,
                    binary_value=group["binary_value"],
                    name=group["name"],
                    sequence=group["sequence"],
                    is_main=False,
                    image_scope="variant",
                    product_variant_ids=group["product_variant_ids"],
                    variant_value_ids=sorted(group["variant_value_ids"]),
                )
            )
            sequence += 10
        return payloads

    @api.model
    def _resolve_variant_targets_from_product_image(self, binding, product_image):
        binding.ensure_one()
        sku_variants = binding.sku_binding_ids.filtered(lambda item: item.active and item.product_id).mapped("product_id")
        if not sku_variants:
            return [], []
        target_variants = self.env["product.product"]
        variant_values = self.env["product.template.attribute.value"]
        if "product_variant_ids" in product_image._fields and product_image.product_variant_ids:
            target_variants |= product_image.product_variant_ids.filtered(
                lambda product: product.product_tmpl_id == binding.product_tmpl_id
            )
        if "product_variant_id" in product_image._fields and product_image.product_variant_id:
            target_variants |= product_image.product_variant_id.filtered(
                lambda product: product.product_tmpl_id == binding.product_tmpl_id
            )
        if "product_template_attribute_value_ids" in product_image._fields and product_image.product_template_attribute_value_ids:
            variant_values |= product_image.product_template_attribute_value_ids.filtered(
                lambda value: value.product_tmpl_id == binding.product_tmpl_id
            )
        if "attribute_value_ids" in product_image._fields and product_image.attribute_value_ids:
            matched_values = sku_variants.mapped("product_template_attribute_value_ids").filtered(
                lambda value: value.product_attribute_value_id in product_image.attribute_value_ids
            )
            variant_values |= matched_values
        if variant_values and not target_variants:
            target_variants = sku_variants.filtered(
                lambda product: all(value in product.product_template_attribute_value_ids for value in variant_values)
            )
        if target_variants and not variant_values:
            variant_values = target_variants.mapped("product_template_attribute_value_ids")
        return target_variants.ids, variant_values.ids

    @api.model
    def _prepare_image_payload_from_binary(
        self,
        binding,
        binary_value,
        name,
        sequence,
        is_main,
        image_scope="shared",
        product_variant_ids=None,
        variant_value_ids=None,
    ):
        binary_bytes = base64.b64decode(binary_value)
        image_hash = hashlib.sha1(binary_bytes).hexdigest()
        attachment = self.env["ir.attachment"].search(
            [
                ("res_model", "=", "tiktok.product.binding"),
                ("res_id", "=", binding.id),
                ("checksum", "=", image_hash),
            ],
            limit=1,
        )
        if not attachment:
            attachment = self.env["ir.attachment"].create(
                {
                    "name": "%s.jpg" % name,
                    "datas": binary_value,
                    "mimetype": "image/jpeg",
                    "res_model": "tiktok.product.binding",
                    "res_id": binding.id,
                    "type": "binary",
                }
            )
        return {
            "attachment_id": attachment.id,
            "name": name,
            "sequence": sequence,
            "is_main": is_main,
            "image_scope": image_scope,
            "image_hash": image_hash,
            "product_variant_ids": product_variant_ids or [],
            "variant_value_ids": variant_value_ids or [],
        }

    @api.model
    def _upload_missing_images(self, binding):
        binding.ensure_one()
        service = TikTokService(binding.env, binding.shop_id.config_id, shop=binding.shop_id)
        for image in binding.image_ids.filtered(lambda item: item.active and not item.tiktok_uri).sorted("sequence"):
            self._upload_single_image(image, service=service)
        return True

    @api.model
    def _upload_single_image(self, image, service=None):
        image.ensure_one()
        if image.tiktok_uri:
            return image.tiktok_uri
        if not image.odoo_attachment_id or not image.odoo_attachment_id.datas:
            image.write(
                {
                    "upload_state": "error",
                    "last_error": _("Source image attachment is missing."),
                }
            )
            raise UserError(_("Source image attachment is missing for image %s.") % image.name)
        service = service or TikTokService(image.env, image.shop_id.config_id, shop=image.shop_id)
        filename = image.odoo_attachment_id.name or ("%s.jpg" % image.name)
        mimetype = image.odoo_attachment_id.mimetype or "image/jpeg"
        binary_bytes = base64.b64decode(image.odoo_attachment_id.datas)
        response = service.upload_product_image(
            image.shop_id,
            binary_bytes,
            filename=filename,
            mimetype=mimetype,
        )
        data = response.get("data", {}) if isinstance(response, dict) else {}
        image.write(
            {
                "tiktok_uri": data.get("uri") or data.get("image_uri"),
                "tiktok_image_id": str(data.get("image_id") or data.get("id") or ""),
                "upload_state": "uploaded" if (data.get("uri") or data.get("image_uri")) else "error",
                "raw_response": image.env["tiktok.api.log"]._serialize_log_payload(response),
                "last_error": False if (data.get("uri") or data.get("image_uri")) else _("TikTok image URI missing."),
                "last_upload_at": fields.Datetime.now(),
            }
        )
        if not image.tiktok_uri:
            raise UserError(_("TikTok image upload failed for %s.") % image.name)
        return image.tiktok_uri
