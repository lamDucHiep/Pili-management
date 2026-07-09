# -*- coding: utf-8 -*-
from .shopee_mock_client import ShopeeMockClient
from .shopee_real_client import ShopeeRealClient


class ShopeeClientFactory:
    @classmethod
    def get_client(cls, account):
        if account.environment == 'mock':
            return ShopeeMockClient(account)
        return ShopeeRealClient(account)
