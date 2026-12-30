from __future__ import annotations

import http.client
import re
import time
import urllib.error
import urllib.parse

from ...deadline import urlopen
from ...errors import MatomoNotReadyError
from .page import log

PROXY_ERROR_STATUSES = (502, 503, 504)
INSTALLED_CHECK_ATTEMPTS = 3
INSTALLED_CHECK_PAUSE_S = 5
INSTALLER_BODY = re.compile(r'<body\b[^>]*\sid="installation"')
LOGIN_PAGE_MARKS = ("module=login", "matomo › login", "matomo/login")


def _shown(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def wait_http(url: str, *, timeout: int, request_timeout: float) -> None:
    log(f"[install] Waiting for Matomo HTTP at {_shown(url)} ...")
    last_err: Exception | None = None

    started = time.monotonic()
    last_log_at = started - 5
    while (remaining := started + timeout - time.monotonic()) > 0:
        try:
            with urlopen(url, timeout=min(request_timeout, remaining)) as resp:
                resp.read(128)
            log("[install] Matomo HTTP reachable (2xx/3xx).")
            return
        except urllib.error.HTTPError as exc:
            log(f"[install] Matomo HTTP reachable (HTTP {exc.code}).")
            return
        except Exception as exc:
            last_err = exc
            now = time.monotonic()
            if now - last_log_at >= 5:
                last_log_at = now
                log(
                    f"[install] still waiting ({now - started:.0f}/{timeout}s) … "
                    f"({type(exc).__name__})"
                )
            time.sleep(1)

    raise RuntimeError(
        f"Matomo did not become reachable after {timeout}s: {_shown(url)} "
        f"({type(last_err).__name__})"
    )


def _read_page(url: str, *, request_timeout: float) -> str:
    try:
        with urlopen(url, timeout=request_timeout) as resp:
            return resp.read().decode(errors="ignore")
    except urllib.error.HTTPError as exc:
        if exc.code in PROXY_ERROR_STATUSES:
            raise
        return exc.read().decode(errors="ignore")


def _shows_login(url: str, html: str) -> bool:
    if "trusted_hosts" in html:
        raise MatomoNotReadyError(
            f"Matomo does not trust the host of {_shown(url)}; add it to trusted_hosts "
            "in config/config.ini.php of Matomo"
        )
    if any(mark in html for mark in LOGIN_PAGE_MARKS):
        return True
    if INSTALLER_BODY.search(html):
        return False
    raise MatomoNotReadyError(
        f"{_shown(url)} answered with neither the login page nor the installer "
        "of Matomo, so no installer is started"
    )


def is_installed(url: str, *, request_timeout: float) -> bool:
    """Returns: True for the login page of Matomo, False for its web installer."""
    for attempt in range(1, INSTALLED_CHECK_ATTEMPTS + 1):
        if attempt > 1:
            time.sleep(INSTALLED_CHECK_PAUSE_S)
        try:
            html = _read_page(url, request_timeout=request_timeout).lower()
        except (OSError, http.client.HTTPException) as exc:
            kind = type(exc).__name__
            if isinstance(exc, urllib.error.HTTPError):
                kind = f"HTTP {exc.code}"
            log(
                f"[install] no answer to the installed check "
                f"({attempt}/{INSTALLED_CHECK_ATTEMPTS}, {kind})"
            )
            continue
        return _shows_login(url, html)

    raise MatomoNotReadyError(
        f"Matomo gave no answer to {INSTALLED_CHECK_ATTEMPTS} requests, so it is "
        f"unknown whether it is installed: {_shown(url)} ({kind})"
    )
