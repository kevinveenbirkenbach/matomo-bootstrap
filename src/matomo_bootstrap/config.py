from __future__ import annotations

import json
import os
import re
from collections import ChainMap
from dataclasses import dataclass
from importlib.resources import files

DEFAULTS: dict[str, str] = json.loads(
    files(__package__).joinpath("defaults.json").read_text(encoding="utf-8")
)
HTTP_TIMEOUT_S = 30

REQUIRED = {
    "base_url": ("--base-url", "MATOMO_URL"),
    "admin_user": ("--admin-user", "MATOMO_ADMIN_USER"),
    "admin_password": ("--admin-password", "MATOMO_ADMIN_PASSWORD"),
    "admin_email": ("--admin-email", "MATOMO_ADMIN_EMAIL"),
}


@dataclass(frozen=True)
class Config:
    base_url: str
    admin_user: str
    admin_password: str
    admin_email: str
    token_description: str = DEFAULTS["MATOMO_TOKEN_DESCRIPTION"]
    timeout: int = int(DEFAULTS["MATOMO_TIMEOUT"])
    debug: bool = False
    matomo_container_name: str | None = None

    @property
    def request_timeout(self) -> int:
        return max(HTTP_TIMEOUT_S, self.timeout)


def value(name: str) -> str:
    """Returns: the variable of the environment, else its entry in defaults.json."""
    return ChainMap(os.environ, DEFAULTS)[name]


def _may_hold_credentials(url: str) -> bool:
    scheme, separator, rest = url.partition("://")
    if not separator or not re.fullmatch(r"[a-z][a-z0-9+.-]*", scheme, re.IGNORECASE):
        return "@" in url
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    if "@" in authority:
        return True
    host_and_port = re.fullmatch(r"(\[[^\]]*\]|[^:\[\]]*)(:\d+)?", authority)
    return not host_and_port


def _given(args, name: str, variable: str):
    return getattr(args, name, None) or os.environ.get(variable) or None


def _seconds(text) -> int:
    try:
        return int(text)
    except ValueError:
        raise ValueError(
            f"--timeout (or MATOMO_TIMEOUT) must be a whole number, not {text!r}"
        ) from None


def config_from_env_and_args(args) -> Config:
    """
    Args:
        args: options of the command line; one that is not given or empty comes
            from the environment, then from defaults.json.
    """
    values = {
        name: _given(args, name, variable) for name, (_, variable) in REQUIRED.items()
    }
    missing = [
        f"{option} (or {variable})"
        for name, (option, variable) in REQUIRED.items()
        if values[name] is None
    ]
    if missing:
        raise ValueError("missing required values: " + ", ".join(missing))

    if _may_hold_credentials(str(values["base_url"])):
        raise ValueError(
            "--base-url (or MATOMO_URL) must not hold a user name or password"
        )

    description = _given(args, "token_description", "MATOMO_TOKEN_DESCRIPTION")
    timeout = _given(args, "timeout", "MATOMO_TIMEOUT")
    return Config(
        **{name: str(given) for name, given in values.items()},
        token_description=str(description or DEFAULTS["MATOMO_TOKEN_DESCRIPTION"]),
        timeout=_seconds(timeout or DEFAULTS["MATOMO_TIMEOUT"]),
        debug=bool(getattr(args, "debug", False)),
        matomo_container_name=_given(
            args, "matomo_container_name", "MATOMO_CONTAINER_NAME"
        ),
    )
