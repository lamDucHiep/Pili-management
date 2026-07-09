
import base64
import hashlib
import json
import logging
import time
import urllib.error
import urllib.request

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

FASHN_API_BASE = "https://api.fashn.ai/v1"
CLOUDINARY_UPLOAD_URL = "https://api.cloudinary.com/v1_1/{cloud_name}/image/upload"


class MobileSmartfitAPI(models.AbstractModel):
    _name = "mobile.smartfit.api"
    _description = "Mobile SmartFit API"
    _inherit = "mobile.base.api"

    @api.model
    def _fashn_config(self):
        param = self.env["ir.config_parameter"].sudo()
        return {
            "api_key": param.get_param("pili_smartfit.fashn_api_key") or "",
            "base_url": param.get_param("pili_smartfit.fashn_base_url")
            or FASHN_API_BASE,
        }

    @api.model
    def _cloudinary_config(self):
        param = self.env["ir.config_parameter"].sudo()
        return {
            "cloud_name": param.get_param("pili_smartfit.cloudinary_cloud_name") or "",
            "api_key": param.get_param("pili_smartfit.cloudinary_api_key") or "",
            "api_secret": param.get_param("pili_smartfit.cloudinary_api_secret") or "",
        }

    @api.model
    def _fashn_request(self, method, path, body=None):
        config = self._fashn_config()
        if not config["api_key"]:
            return {"ok": False, "error": "fashn_not_configured"}
        url = f"{config['base_url']}{path}"
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config['api_key']}",
        }
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8") if body else None
        req = urllib.request.Request(url, data=payload, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return {"ok": True, "data": data}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="ignore")
            _logger.warning("FASHN API error %s: %s", exc.code, raw)
            return {"ok": False, "error": f"HTTP {exc.code}", "body": raw}
        except Exception as exc:
            _logger.warning("FASHN API failed: %s", exc)
            return {"ok": False, "error": str(exc)}

    @api.model
    def _upload_to_cloudinary(self, image_base64, folder="smartfit"):
        config = self._cloudinary_config()
        if not config["cloud_name"] or not config["api_key"]:
            return None
        url = CLOUDINARY_UPLOAD_URL.format(cloud_name=config["cloud_name"])
        timestamp = int(time.time())
        signature_str = (
            f"folder={folder}&timestamp={timestamp}{config['api_secret']}"
        )
        signature = hashlib.sha1(signature_str.encode()).hexdigest()
        boundary = "----PiliBoundary" + str(int(time.time()))
        body_parts = []
        for key, val in [
            ("folder", folder),
            ("timestamp", str(timestamp)),
            ("api_key", config["api_key"]),
            ("signature", signature),
        ]:
            body_parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; "
                f'name="{key}"\r\n\r\n{val}\r\n',
            )
        body_parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; "
            f'name="file"; filename="image.jpg"\r\n'
            f"Content-Type: image/jpeg\r\n\r\n",
        )
        body_bytes = "".join(body_parts).encode("utf-8")
        body_bytes += base64.b64decode(image_base64)
        body_bytes += f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(
            url,
            data=body_bytes,
            method="POST",
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("secure_url")
        except Exception as exc:
            _logger.warning("Cloudinary upload failed: %s", exc)
            return None

    @api.model
    def upload_credentials(self):
        """Trả về Cloudinary credentials để mobile upload trực tiếp.

        Mobile flow:
          1. GET upload-credentials → { cloud_name, api_key, upload_preset }
          2. POST trực tiếp lên Cloudinary với upload_preset (không cần signature)
          3. POST upload-image → { image_url } → Odoo lưu log
        """
        config = self._cloudinary_config()
        return {
            "success": True,
            "data": {
                "cloud_name": config["cloud_name"],
                "api_key": config["api_key"],
                "upload_preset": config.get("upload_preset", "pili_smartfit"),
                "upload_url": CLOUDINARY_UPLOAD_URL.format(cloud_name=config["cloud_name"]),
            },
        }

    @api.model
    def upload_image(self, image=None, image_url=None, type=None):
        """Lưu log ảnh. Mobile có thể gửi base64 (image) hoặc URL (image_url).

        Standard flow: mobile upload trực tiếp Cloudinary → gửi URL về đây.
        """
        if not image and not image_url:
            return {"success": False, "error": "image_or_image_url_required"}
        partner = self._current_partner()
        partner_id = partner.id if partner and partner.exists() else False

        # Nếu mobile gửi base64 (legacy), upload lên Cloudinary
        if image and not image_url:
            image_url = self._upload_to_cloudinary(image)
            if not image_url:
                return {
                    "success": False,
                    "error": "upload_failed",
                    "message": "Cloudinary not configured or upload failed.",
                }
        log = self.env["pili.smart.fit.log"].sudo().create(
            {
                "partner_id": partner_id,
                "model_image_url": image_url,
                "status": "uploaded",
                "source": "mobile_api",
                "submitted_at": fields.Datetime.now(),
            },
        )
        return {
            "success": True,
            "data": {
                "log_id": log.id,
                "image_url": image_url,
                "type": type or "model",
            },
        }

    @api.model
    def try_on(self, modelImageLogId=None, productId=None, variantId=None):
        if not modelImageLogId or not productId:
            return {"success": False, "error": "modelImageLogId_and_productId_required"}
        partner = self._current_partner()
        partner_id = partner.id if partner and partner.exists() else False
        log = self.env["pili.smart.fit.log"].sudo().search(
            [("id", "=", int(modelImageLogId)), ("partner_id", "=", partner_id)], limit=1,
        )
        if not log.exists() or not log.model_image_url:
            return {"success": False, "error": "model_image_not_found"}
        product = self.env["product.product"].sudo().browse(
            int(variantId) if variantId else int(productId),
        )
        if not product.exists():
            product = self.env["product.product"].sudo().search(
                [("product_tmpl_id", "=", int(productId))], limit=1,
            )
        if not product:
            return {"success": False, "error": "product_not_found"}
        garment_image = product.image_1920
        if not garment_image:
            return {"success": False, "error": "product_has_no_image"}
        garment_url = self._upload_to_cloudinary(garment_image, folder="smartfit/garments")
        if not garment_url:
            garment_url = f"data:image/jpeg;base64,{garment_image}"
        body = {
            "model_image": log.model_image_url,
            "garment_image": garment_url,
            "category": "auto",
            "mode": "quality",
        }
        result = self._fashn_request("POST", "/try-on", body=body)
        if not result.get("ok"):
            log.write({"status": "failed", "error_json": json.dumps(result.get("data", result))})
            return {"success": False, "error": result.get("error", "try_on_failed")}
        data = result.get("data", {})
        prediction_id = data.get("id", "")
        log.write(
            {
                "prediction_id": prediction_id,
                "status": "processing",
                "product_tmpl_id": product.product_tmpl_id.id,
                "product_variant_id": product.id,
                "result_output_json": json.dumps(data),
                "submitted_at": fields.Datetime.now(),
            },
        )
        return {
            "success": True,
            "data": {
                "log_id": log.id,
                "prediction_id": prediction_id,
                "status": "processing",
            },
        }

    @api.model
    def try_on_status(self, predictionId=None):
        if not predictionId:
            return {"success": False, "error": "predictionId_required"}
        log = self.env["pili.smart.fit.log"].sudo().search(
            [("prediction_id", "=", predictionId)], limit=1,
        )
        if not log:
            return {"success": False, "error": "not_found"}
        result = self._fashn_request("GET", f"/try-on/{predictionId}")
        if not result.get("ok"):
            return {"success": False, "error": result.get("error", "status_failed")}
        data = result.get("data", {})
        status = data.get("status", "unknown")
        output_images = data.get("output_images", [])
        result_url = output_images[0] if output_images else None
        update_vals = {"status": status, "result_output_json": json.dumps(data)}
        if result_url:
            update_vals["result_image_url"] = result_url
            update_vals["completed_at"] = fields.Datetime.now()
        log.write(update_vals)
        return {
            "success": True,
            "data": {
                "prediction_id": predictionId,
                "status": status,
                "result_image_url": result_url,
                "log_id": log.id,
            },
        }
