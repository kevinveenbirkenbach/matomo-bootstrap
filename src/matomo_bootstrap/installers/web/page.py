from __future__ import annotations

import math
import sys
import time
import urllib.parse
from typing import NamedTuple

from . import settings


def log(message: str) -> None:
    print(message, file=sys.stderr)


def failure_of(action, *args, **kwargs) -> str:
    """Returns: the name of the error the action raised, empty when it worked."""
    try:
        action(*args, **kwargs)
    except Exception as exc:
        return type(exc).__name__
    return ""


def step_hint(url: str) -> str:
    try:
        parsed = urllib.parse.urlparse(url)
        query = dict(reversed(urllib.parse.parse_qsl(parsed.query)))
    except Exception:
        return url
    module = query.get("module", "")
    action = query.get("action", "")
    if module or action:
        return f"{module}:{action}"
    return parsed.path or url


class Position(NamedTuple):
    url: str
    step: str


def position(page) -> Position:
    url = page.url
    return Position(url, step_hint(url))


def place(page) -> str:
    now_at = position(page)
    return f"url={now_at.url}, step={now_at.step}"


def address_and_title(page) -> tuple[str, str]:
    """Returns: address and title, a placeholder for what the page does not tell."""
    try:
        url = page.url
    except Exception:
        url = "<unknown-url>"
    try:
        title = page.title()
    except Exception:
        title = "<unknown-title>"
    return url, title


def wait_dom_settled(page, *, timeout_s: float | None = None) -> bool:
    deadline = math.inf if timeout_s is None else time.time() + timeout_s

    def _within(limit_ms: int) -> int:
        return max(1, int(min(limit_ms, (deadline - time.time()) * 1000)))

    unloaded = failure_of(
        page.wait_for_load_state,
        "domcontentloaded",
        timeout=_within(settings.PLAYWRIGHT_NAV_TIMEOUT_MS),
    )
    failure_of(page.wait_for_load_state, "networkidle", timeout=_within(2_000))
    page.wait_for_timeout(250)
    return not unloaded


def wait_until_gone(page, shown, *, timeout_s: float) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        wait_dom_settled(page)
        if not shown(page):
            break
        page.wait_for_timeout(300)
    return not shown(page)
