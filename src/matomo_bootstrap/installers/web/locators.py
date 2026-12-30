from __future__ import annotations

import time
from itertools import chain

from . import selectors

BUTTON_TIMEOUT_S = 2.0
PROBE_TIMEOUT_S = 0.2
RETRY_INTERVAL_S = 0.1

TRANSIENT_NAVIGATION_ERRORS = (
    "Execution context was destroyed",
    "most likely because of a navigation",
    "Cannot find context with specified id",
    "Frame was detached",
)


def _is_transient_navigation_error(exc: Exception) -> bool:
    message = str(exc)
    return any(snippet in message for snippet in TRANSIENT_NAVIGATION_ERRORS)


def count_locator(locator, *, timeout_s: float, retry_interval_s: float) -> int:
    deadline = time.time() + timeout_s
    while True:
        try:
            return locator.count()
        except Exception as exc:
            if _is_transient_navigation_error(exc) and time.time() < deadline:
                time.sleep(retry_interval_s)
                continue
            raise


def _is_present(locator, timeout_s: float) -> bool:
    try:
        found = count_locator(
            locator, timeout_s=timeout_s, retry_interval_s=RETRY_INTERVAL_S
        )
    except Exception:
        return False
    return found > 0


def _is_shown(locator, timeout_s: float) -> bool:
    if not _is_present(locator, timeout_s):
        return False
    try:
        return locator.first.is_visible()
    except Exception:
        return False


def _by_css(page, css):
    for selector in css:
        yield page.locator(selector), f"css:{selector}"


def _by_role(page, buttons):
    for role, name in buttons:
        yield page.get_by_role(role, name=name), f"{role}:{name}"


def _by_text(page, text: str):
    yield page.get_by_text(text, exact=False), f"text:{text}*"


def _first(candidates, matches, timeout_s: float):
    for locator, label in candidates:
        if matches(locator, timeout_s):
            return locator.first, label
    return None, ""


def first_next(page):
    candidates = chain(_by_role(page, selectors.NEXT_BUTTONS), _by_text(page, "Next"))
    return _first(candidates, _is_shown, BUTTON_TIMEOUT_S)


def first_continue_to_matomo(page):
    candidates = chain(
        _by_role(page, selectors.CONTINUE_TO_MATOMO_BUTTONS),
        _by_text(page, "Continue to Matomo"),
    )
    return _first(candidates, _is_shown, PROBE_TIMEOUT_S)


def first_erase_tables(page):
    candidates = chain(
        _by_css(page, (selectors.ERASE_TABLES_CSS,)),
        _by_role(page, selectors.ERASE_TABLES_BUTTONS),
        _by_text(page, "Delete the detected tables"),
    )
    return _first(candidates, _is_present, BUTTON_TIMEOUT_S)


def first_present(page, css, *, timeout_s: float):
    return _first(_by_css(page, css), _is_present, timeout_s)


def _has(page, css) -> bool:
    locator, _ = first_present(page, css, timeout_s=PROBE_TIMEOUT_S)
    return locator is not None


def has_superuser_login(page) -> bool:
    return _has(page, selectors.SUPERUSER_LOGIN)


def has_superuser_form(page) -> bool:
    return _has(page, selectors.SUPERUSER_FORM)


def superuser_form_ready(page) -> bool:
    return has_superuser_login(page) or has_superuser_form(page)


def has_website_name(page) -> bool:
    return _has(page, selectors.WEBSITE_NAME)


def has_continue_to_matomo(page) -> bool:
    locator, _ = first_continue_to_matomo(page)
    return locator is not None


def installer_interactive(page) -> bool:
    return (
        superuser_form_ready(page)
        or has_website_name(page)
        or has_continue_to_matomo(page)
        or first_next(page)[0] is not None
    )
