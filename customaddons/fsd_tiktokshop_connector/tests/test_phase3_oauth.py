# -*- coding: utf-8 -*-
from urllib.parse import parse_qs, urlparse

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase

from odoo.addons.fsd_tiktokshop_connector.services.tiktok_service import TikTokService


class TestTikTokConnectorPhase3OAuth(TransactionCase):
    def setUp(self):
        super().setUp()
        self.callback_api_user = self.env.ref("base.user_admin")
        self.callback_api_key = self.env["res.users.apikeys"].with_user(self.callback_api_user)._generate(
            "rpc",
            "TikTok callback test",
            False,
        )
        self.config = self.env["tiktok.shop.config"].create(
            {
                "name": "TikTok OAuth Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "oauth-key",
                "app_secret": "oauth-secret",
                "callback_api_key": self.callback_api_key,
                "callback_base_url": "http://localhost:9069",
            }
        )

    def test_mock_callback_saves_token_successfully(self):
        shop = self.config.process_authorization_callback(
            {
                "state": "config-%s" % self.config.id,
                "code": "mock-auth-code",
            }
        )

        self.assertTrue(shop.access_token)
        self.assertTrue(shop.refresh_token)
        self.assertEqual(shop.state, "authorized")
        self.assertEqual(self.config.token_status, "authorized")

    def test_action_authorize_in_mock_mode_generates_mock_token(self):
        action = self.config.action_authorize()
        shop = self.config.shop_ids[:1]

        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(shop.state, "authorized")
        self.assertEqual(shop.access_token, "mock-access-token")

    def test_real_authorize_uses_callback_api_key_as_oauth_state(self):
        self.config.client_mode = "real"

        action = self.config.action_authorize()
        query = parse_qs(urlparse(action["url"]).query)

        self.assertEqual(query["state"][0], self.callback_api_key)
        self.assertEqual(query["redirect_uri"][0], self.config.callback_url)
        self.assertFalse(query["redirect_uri"][0].endswith(self.callback_api_key))
        self.assertNotEqual(query["state"][0], "config-%s" % self.config.id)

    def test_generate_callback_api_key_creates_valid_oauth_state(self):
        config = self.env["tiktok.shop.config"].create(
            {
                "name": "Generated Callback Key Config",
                "client_mode": "mock",
                "environment": "sandbox",
                "app_key": "generated-oauth-key",
                "app_secret": "generated-oauth-secret",
                "callback_base_url": "http://localhost:9069",
            }
        )

        action = config.with_user(self.callback_api_user).action_generate_callback_api_key()

        self.assertEqual(action["tag"], "display_notification")
        self.assertTrue(config.callback_api_key)
        self.assertTrue(config._verify_callback_api_key())
        self.assertEqual(
            self.env["tiktok.shop.config"]._find_by_oauth_state(config.callback_api_key),
            config,
        )

    def test_invalid_callback_api_key_is_rejected_on_save(self):
        with self.assertRaisesRegex(ValidationError, "Callback API Key"):
            self.config.callback_api_key = "invalid-callback-api-key"

    def test_duplicate_callback_api_key_is_rejected_on_save(self):
        with self.assertRaisesRegex(ValidationError, "already used"):
            self.env["tiktok.shop.config"].create(
                {
                    "name": "Duplicate Callback Key Config",
                    "client_mode": "mock",
                    "environment": "sandbox",
                    "app_key": "duplicate-oauth-key",
                    "app_secret": "duplicate-oauth-secret",
                    "callback_api_key": " %s " % self.callback_api_key,
                    "callback_base_url": "http://localhost:9069",
                }
            )

    def test_real_authorize_requires_callback_api_key(self):
        self.config.write(
            {
                "client_mode": "real",
                "callback_api_key": False,
            }
        )

        with self.assertRaisesRegex(UserError, "Callback API Key"):
            self.config.action_authorize()

    def test_oauth_state_with_invalid_api_key_is_rejected(self):
        config = self.env["tiktok.shop.config"]._find_by_oauth_state("invalid-api-key")

        self.assertFalse(config)

    def test_oauth_state_with_valid_api_key_finds_config(self):
        config = self.env["tiktok.shop.config"]._find_by_oauth_state(self.callback_api_key)

        self.assertEqual(config, self.config)

    def test_expired_token_updates_shop_state(self):
        shop = self.env["tiktok.shop"].create(
            {
                "name": "Expired Shop",
                "config_id": self.config.id,
                "access_token": "expired-token",
                "refresh_token": "refresh-token",
                "shop_cipher": "expired-cipher",
                "access_token_expire_at": "2020-01-01 00:00:00",
                "state": "authorized",
            }
        )

        shop._update_token_state()

        self.assertEqual(shop.state, "expired")

    def test_refresh_token_mock_successfully_updates_tokens(self):
        shop = self.env["tiktok.shop"].with_context(allow_tiktok_shop_sync=True).create(
            {
                "name": "Refresh Shop",
                "config_id": self.config.id,
                "shop_id": "refresh-shop",
                "shop_cipher": "refresh-cipher",
                "access_token": "old-access-token",
                "refresh_token": "old-refresh-token",
                "state": "authorized",
            }
        )

        refreshed_shop = TikTokService(self.env, self.config, shop=shop).refresh_token()

        self.assertEqual(refreshed_shop.access_token, "mock-access-token-refreshed")
        self.assertEqual(refreshed_shop.refresh_token, "mock-refresh-token-refreshed")
        self.assertEqual(refreshed_shop.state, "authorized")

    def test_callback_without_code_sets_message(self):
        with self.assertRaisesRegex(Exception, "authorization code"):
            self.config.process_authorization_callback(
                {
                    "state": "config-%s" % self.config.id,
                }
            )

        self.assertEqual(
            self.config.auth_message,
            "Missing authorization code in callback.",
        )
