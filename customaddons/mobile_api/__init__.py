
import logging

from . import models

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    env["mobile.address.api"]._load_dvhcvn_data()
