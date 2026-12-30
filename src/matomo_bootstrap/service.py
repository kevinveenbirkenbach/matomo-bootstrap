from __future__ import annotations

from .config import Config
from .http import HttpClient
from .installers.web.flow import WebInstaller
from .matomo_api import MatomoApi


def run(config: Config) -> str:
    """Returns: a token for the Matomo that is installed, now or before."""
    installer = WebInstaller()
    installer.ensure_installed(config)

    client = HttpClient(
        base_url=config.base_url,
        timeout=config.request_timeout,
        debug=config.debug,
    )
    api = MatomoApi(client=client, debug=config.debug)

    api.assert_ready()

    token = api.create_app_specific_token(
        admin_user=config.admin_user,
        admin_password=config.admin_password,
        description=config.token_description,
    )
    return token
