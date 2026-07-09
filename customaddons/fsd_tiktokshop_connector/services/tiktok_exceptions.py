# -*- coding: utf-8 -*-
from odoo.exceptions import UserError


class TikTokAPIError(UserError):
    def __init__(self, message, code=None, category="api_error"):
        super().__init__(message)
        self.error_code = code
        self.error_category = category
