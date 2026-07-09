# -*- coding: utf-8 -*-
import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TikTokShopConfig(models.Model):
    _name = "tiktok.shop.config"
    _description = "TikTok Shop Configuration"
    _order = "name"

    def _default_api_base_url(self):
        return "https://open-api.tiktokglobalshop.com"

    name = fields.Char(required=True)
    client_mode = fields.Selection(
        selection=[("mock", "Mock"), ("real", "Real")],
        required=True,
        default="mock",
    )
    environment = fields.Selection(
        selection=[("sandbox", "Sandbox"), ("production", "Production")],
        required=True,
        default="sandbox",
    )
    app_key = fields.Char(string="App Key")
    app_secret = fields.Char(string="App Secret")
    callback_base_url = fields.Char(
        string="Callback Base URL",
        default=lambda self: self.env["ir.config_parameter"].sudo().get_param(
            "web.base.url",
            "",
        ),
        help="Public Odoo base URL used for TikTok authorization callback.",
    )
    callback_path = fields.Char(
        string="Callback Path",
        default="/tiktokshop/auth/callback",
        help="HTTP route path handled by this module.",
    )
    callback_api_key = fields.Char(
        string="Callback API Key",
        copy=False,
        help="Odoo user API key included in the TikTok OAuth state.",
    )
    callback_url = fields.Char(
        string="Callback URL",
        compute="_compute_callback_url",
        readonly=True,
    )
    authorize_url = fields.Char(
        string="Authorize URL",
        compute="_compute_authorize_url",
        readonly=True,
    )
    token_status = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("authorized", "Authorized"),
            ("expired", "Expired"),
            ("error", "Error"),
        ],
        compute="_compute_token_status",
        store=True,
    )
    auth_message = fields.Char()
    api_base_url = fields.Char(
        string="API Base URL",
        default=lambda self: self._default_api_base_url(),
    )
    request_timeout = fields.Integer(default=15)
    retry_count = fields.Integer(default=2)
    enable_product_status_sync = fields.Boolean(
        default=False,
        help="Enable scheduled TikTok product status synchronization.",
    )
    product_status_sync_batch_size = fields.Integer(
        default=50,
        help="Maximum number of product bindings to sync per cron run.",
    )
    active = fields.Boolean(default=True)
    shop_ids = fields.One2many("tiktok.shop", "config_id", string="Shops")
    api_log_ids = fields.One2many("tiktok.api.log", "config_id", string="API Logs")

    @api.depends("app_key", "callback_url", "client_mode", "callback_api_key")
    def _compute_authorize_url(self):
        for config in self:
            if not config.app_key or not config.callback_url or not config.callback_api_key:
                config.authorize_url = False
                continue
            config.authorize_url = TikTokService(
                self.env,
                config,
            ).generate_authorization_url()

    @api.depends("callback_base_url", "callback_path")
    @api.depends_context("base_url")
    def _compute_callback_url(self):
        for config in self:
            base_url = config.callback_base_url or self.env["ir.config_parameter"].sudo().get_param(
                "web.base.url",
                "",
            )
            path = config.callback_path or "/tiktokshop/auth/callback"
            config.callback_url = "%s/%s" % (
                base_url.rstrip("/"),
                path.lstrip("/"),
            ) if base_url else False

    @api.constrains("callback_api_key")
    def _check_callback_api_key(self):
        for config in self:
            if config.callback_api_key and not config._verify_callback_api_key():
                raise ValidationError(
                    _(
                        "Callback API Key is invalid, expired, or does not belong to a TikTok Shop Manager user."
                    )
                )
            config._check_callback_api_key_unique()

    def _check_callback_api_key_unique(self):
        self.ensure_one()
        key = (self.callback_api_key or "").strip()
        if not key:
            return
        duplicate = self.sudo().search(
            [
                ("id", "!=", self.id),
                ("callback_api_key", "!=", False),
            ]
        ).filtered(lambda config: (config.callback_api_key or "").strip() == key)[:1]
        if duplicate:
            raise ValidationError(
                _(
                    "Callback API Key is already used by TikTok configuration '%s'. "
                    "Please use a different API key."
                )
                % duplicate.display_name
            )

    def _verify_callback_api_key(self, api_key=None):
        self.ensure_one()
        key = (api_key if api_key is not None else self.callback_api_key) or ""
        return self._verify_callback_api_key_value(key)

    @api.model
    def _verify_callback_api_key_value(self, api_key):
        key = (api_key or "").strip()
        if not key:
            return False
        uid = self.env["res.users.apikeys"].sudo()._check_credentials(
            scope="rpc",
            key=key,
        )
        if not uid:
            return False
        user = self.env["res.users"].sudo().browse(uid)
        return bool(user.exists() and user.has_group("fsd_tiktokshop_connector.tiktok_group_manager"))

    @api.depends("shop_ids.state")
    def _compute_token_status(self):
        for config in self:
            states = config.shop_ids.mapped("state")
            if "error" in states:
                config.token_status = "error"
            elif "expired" in states:
                config.token_status = "expired"
            elif "authorized" in states:
                config.token_status = "authorized"
            else:
                config.token_status = "draft"

    def action_authorize(self):
        self.ensure_one()
        if not self.app_key or not self.callback_url:
            raise UserError(_("App Key and Callback URL are required."))
        if self.client_mode == "real" and not self.callback_api_key:
            raise UserError(_("Callback API Key is required."))
        if self.client_mode == "mock":
            shop = TikTokService(self.env, self).authorize_mock()
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("TikTok"),
                    "message": _("Mock token generated successfully for %s.") % shop.name,
                    "type": "success",
                    "sticky": False,
                },
            }
        authorize_url = TikTokService(self.env, self).generate_authorization_url()
        if not authorize_url:
            raise UserError(_("Unable to build the TikTok authorization URL."))
        return {
            "type": "ir.actions.act_url",
            "url": authorize_url,
            "target": "self",
        }

    def action_generate_callback_api_key(self):
        self.ensure_one()
        if not self.env.user.has_group("fsd_tiktokshop_connector.tiktok_group_manager"):
            raise UserError(_("Only TikTok Shop Manager users can generate callback API keys."))
        api_key = self.env["res.users.apikeys"].with_user(self.env.user)._generate(
            "rpc",
            "TikTok callback - %s" % self.display_name,
            self._get_callback_api_key_expiration_date(),
        )
        self.callback_api_key = api_key
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _("Callback API Key generated successfully."),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    def _get_callback_api_key_expiration_date(self):
        if self.env.is_system():
            return False
        max_duration = max(self.env.user.all_group_ids.mapped("api_key_duration")) or 1.0
        return datetime.datetime.now() + datetime.timedelta(days=max_duration)

    def _build_oauth_state_value(self):
        self.ensure_one()
        if not self.callback_api_key:
            return False
        return self.callback_api_key.strip()

    @api.model
    def _find_by_oauth_state(self, state):
        api_key = (state or "").strip()
        if not api_key or not self._verify_callback_api_key_value(api_key):
            return self.browse()
        return self.sudo().search([("callback_api_key", "=", api_key)], limit=1)

    def action_refresh_tokens(self):
        self.ensure_one()
        refreshed = 0
        for shop in self.shop_ids:
            if shop.refresh_token:
                TikTokService(self.env, self, shop=shop).refresh_token()
                refreshed += 1
        if not refreshed:
            raise UserError(_("No shop refresh token is available."))
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Tokens Refreshed"),
                "message": _("Refreshed %s TikTok shop token(s).") % refreshed,
                "type": "success",
                "sticky": False,
            },
        }

    def action_sync_authorized_shops(self):
        self.ensure_one()
        result = TikTokService(self.env, self).sync_authorized_shops()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("TikTok"),
                "message": _(
                    "Authorized shops synced. Created: %(created)s, Updated: %(updated)s"
                )
                % result,
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                },
            },
        }

    @api.model
    def cron_refresh_tiktok_tokens(self):
        shops = self.env["tiktok.shop"].search(
            [
                ("refresh_token", "!=", False),
                ("state", "in", ("authorized", "expired")),
            ]
        )
        for shop in shops:
            shop._refresh_token_if_needed()

    def process_authorization_callback(self, callback_params):
        self.ensure_one()
        service = TikTokService(self.env, self)
        return service.process_callback(callback_params)
