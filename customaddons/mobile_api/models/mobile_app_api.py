
from odoo import api, models
from odoo.http import request


class MobileAppAPI(models.AbstractModel):
    _name = "mobile.app.api"
    _description = "Mobile App API"

    @api.model
    def check_version(self, platform=None, current_version=None):
        headers = request.httprequest.headers if request else {}
        platform = platform or headers.get("X-Pili-Platform")
        current_version = current_version or headers.get("X-Pili-Current-Version")
        return self.env["pili.app.version"].check_version(
            platform or "", current_version or "",
        )

