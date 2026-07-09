from odoo import api, fields, models
from odoo.exceptions import AccessError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pili_goship_gateway_user_id = fields.Many2one(
        "res.users",
        string="Gateway Service User",
        config_parameter="pili_goship_connector.gateway_user_id",
        groups="base.group_system",
        help="Dedicated Odoo user used by api-gateway. Only this user and System "
             "Administrators can read the GoShip runtime configuration.",
    )
    pili_goship_enabled = fields.Boolean(
        string="Enable GoShip",
        config_parameter="pili_goship_connector.enabled",
        default=False,
        groups="base.group_system",
    )
    pili_goship_use_mock = fields.Boolean(
        string="Use Mock Rates",
        config_parameter="pili_goship_connector.use_mock",
        default=False,
        groups="base.group_system",
    )
    pili_goship_api_base_url = fields.Char(
        string="GoShip API Base URL",
        config_parameter="pili_goship_connector.api_base_url",
        default="https://sandbox.goship.io/api/v2",
        groups="base.group_system",
    )
    pili_goship_api_token = fields.Char(
        string="GoShip API Token",
        config_parameter="pili_goship_connector.api_token",
        groups="base.group_system",
        copy=False,
    )
    pili_goship_webhook_secret = fields.Char(
        string="GoShip Webhook Secret",
        config_parameter="pili_goship_connector.webhook_secret",
        groups="base.group_system",
        copy=False,
    )
    pili_goship_warehouse_name = fields.Char(
        string="Warehouse Name",
        config_parameter="pili_goship_connector.warehouse_name",
        default="PILI",
        groups="base.group_system",
    )
    pili_goship_warehouse_phone = fields.Char(
        string="Warehouse Phone",
        config_parameter="pili_goship_connector.warehouse_phone",
        groups="base.group_system",
    )
    pili_goship_warehouse_street = fields.Char(
        string="Warehouse Street",
        config_parameter="pili_goship_connector.warehouse_street",
        groups="base.group_system",
    )
    pili_goship_warehouse_city = fields.Char(
        string="Warehouse Province/City",
        config_parameter="pili_goship_connector.warehouse_city",
        groups="base.group_system",
    )
    pili_goship_warehouse_district = fields.Char(
        string="Warehouse District",
        config_parameter="pili_goship_connector.warehouse_district",
        groups="base.group_system",
    )
    pili_goship_warehouse_ward = fields.Char(
        string="Warehouse Ward",
        config_parameter="pili_goship_connector.warehouse_ward",
        groups="base.group_system",
    )
    pili_goship_default_weight = fields.Integer(
        string="Default Weight (grams)",
        config_parameter="pili_goship_connector.default_weight",
        default=500,
        groups="base.group_system",
    )
    pili_goship_default_width = fields.Integer(
        string="Default Width (cm)",
        config_parameter="pili_goship_connector.default_width",
        default=25,
        groups="base.group_system",
    )
    pili_goship_default_height = fields.Integer(
        string="Default Height (cm)",
        config_parameter="pili_goship_connector.default_height",
        default=5,
        groups="base.group_system",
    )
    pili_goship_default_length = fields.Integer(
        string="Default Length (cm)",
        config_parameter="pili_goship_connector.default_length",
        default=20,
        groups="base.group_system",
    )
    pili_goship_rate_cache_ttl = fields.Integer(
        string="Rate Cache Lifetime (seconds)",
        config_parameter="pili_goship_connector.rate_cache_ttl",
        default=900,
        groups="base.group_system",
    )
    pili_goship_fee_diff_abs_vnd = fields.Integer(
        string="Fee Re-quote Threshold (VND)",
        help="When the gateway has to re-quote a shipping rate because the "
             "in-memory cache expired, an absolute drift greater than this "
             "value moves the shipment to 'Needs Review' so the admin can "
             "decide whether to keep the order or pick a different service.",
        config_parameter="pili_goship_connector.fee_diff_abs_vnd",
        default=20000,
        groups="base.group_system",
    )
    pili_goship_fee_diff_percent = fields.Float(
        string="Fee Re-quote Threshold (%)",
        help="Same as the absolute VND threshold, but expressed as a "
             "percentage of the originally quoted fee. Whichever bound the "
             "shipment drifts past first wins.",
        config_parameter="pili_goship_connector.fee_diff_percent",
        default=20.0,
        groups="base.group_system",
    )

    pili_goship_gateway_base_url = fields.Char(
        string="Gateway Base URL",
        help="Base URL of the api-gateway that fronts GoShip (e.g. "
             "http://api-gateway:3002). API paths are appended automatically.",
        config_parameter="pili_goship_connector.gateway_base_url",
    )
    pili_goship_internal_token = fields.Char(
        string="Internal Token",
        help="Shared secret sent as ``x-pili-internal-token``. Must match the "
             "gateway's PILI_INTERNAL_API_SECRET.",
        config_parameter="pili_goship_connector.internal_token",
    )
    pili_goship_request_timeout = fields.Integer(
        string="Request Timeout (seconds)",
        help="How long the connector waits for the gateway before giving up.",
        config_parameter="pili_goship_connector.request_timeout",
        default=15,
    )
    pili_goship_auto_create_on_confirm = fields.Boolean(
        string="Auto-create shipment on order confirm",
        help="When on, confirming a sale order automatically creates the "
             "GoShip shipment (failures never block confirmation).",
        config_parameter="pili_goship_connector.auto_create_on_confirm",
        default=True,
    )

    @api.model
    def get_pili_goship_runtime_config(self):
        """Return secrets only to an administrator or the selected gateway user."""
        Param = self.env["ir.config_parameter"].sudo()
        gateway_user_id = int(
            Param.get_param("pili_goship_connector.gateway_user_id") or 0,
        )
        if (
            not self.env.user.has_group("base.group_system")
            and self.env.uid != gateway_user_id
        ):
            msg = "You are not allowed to read the GoShip configuration."
            raise AccessError(msg)

        def get(key, default=""):
            return Param.get_param("pili_goship_connector.%s" % key, default)

        def get_bool(key, default=False):
            return str(get(key, str(default))).lower() in ("1", "true", "yes", "on")

        def get_int(key, default):
            try:
                return int(get(key, default) or default)
            except (TypeError, ValueError):
                return default

        token = get("api_token")
        warehouse_phone = get("warehouse_phone")
        warehouse_street = get("warehouse_street")
        warehouse_city = get("warehouse_city")
        warehouse_district = get("warehouse_district")
        return {
            "configured": bool(
                token and warehouse_phone and warehouse_street
                and warehouse_city and warehouse_district,
            ),
            "enabled": get_bool("enabled"),
            "use_mock": get_bool("use_mock"),
            "base_url": get("api_base_url", "https://sandbox.goship.io/api/v2"),
            "token": token,
            "internal_token": get("internal_token"),
            "webhook_secret": get("webhook_secret"),
            "warehouse": {
                "name": get("warehouse_name", "PILI"),
                "phone": warehouse_phone,
                "street": warehouse_street,
                "city": warehouse_city,
                "district": warehouse_district,
                "ward": get("warehouse_ward"),
            },
            "defaults": {
                "weight": get_int("default_weight", 500),
                "width": get_int("default_width", 25),
                "height": get_int("default_height", 5),
                "length": get_int("default_length", 20),
            },
            "rate_cache_ttl_seconds": get_int("rate_cache_ttl", 900),
        }
