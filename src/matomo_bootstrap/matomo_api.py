from __future__ import annotations

import json
import os
import sys

from .errors import MatomoNotReadyError, TokenCreationError
from .http import HttpClient


def _try_json(body: str) -> object:
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise TokenCreationError(
            f"Matomo answered the token call with {len(body)} characters that are not JSON;"
            " look for a PHP error in the log of Matomo"
        ) from None


def _dbg(msg: str, enabled: bool) -> None:
    if enabled:
        # Keep stdout clean (tests expect only token on stdout).
        print(msg, file=sys.stderr)


class MatomoApi:
    def __init__(self, *, client: HttpClient, debug: bool = False):
        self.client = client
        self.debug = debug

    def assert_ready(self, timeout: int = 10) -> None:
        """
        Minimal readiness check: Matomo UI should be reachable and look like Matomo.
        """
        try:
            status, body = self.client.get("/", {})
        except Exception as exc:  # pragma: no cover
            raise MatomoNotReadyError(
                f"Matomo not reachable ({type(exc).__name__})"
            ) from None

        _dbg(f"[ready] GET / -> HTTP {status}", self.debug)

        html = (body or "").lower()
        if "matomo" not in html and "piwik" not in html:
            raise MatomoNotReadyError("Matomo UI not detected at base URL")

    def create_app_specific_token(
        self,
        *,
        admin_user: str,
        admin_password: str,
        description: str,
    ) -> str:
        env_token = os.environ.get("MATOMO_BOOTSTRAP_TOKEN_AUTH")
        if env_token:
            _dbg(
                "[auth] Using MATOMO_BOOTSTRAP_TOKEN_AUTH from environment.", self.debug
            )
            return env_token

        status, body = self.client.post(
            "/index.php",
            {
                "module": "API",
                "method": "UsersManager.createAppSpecificTokenAuth",
                "userLogin": admin_user,
                "passwordConfirmation": admin_password,
                "description": description,
                "format": "json",
            },
        )

        _dbg(f"[auth] createAppSpecificTokenAuth HTTP {status}", self.debug)

        if status != 200:
            raise TokenCreationError(
                f"HTTP {status} during token creation ({len(body)} characters)"
            )

        data = _try_json(body)
        token = data.get("value") if isinstance(data, dict) else None
        if not token:
            raise TokenCreationError(
                "Matomo answered the token call without a token;"
                " check the login and the password of the administrator"
            )

        return str(token)
