from __future__ import annotations

import time
from typing import NamedTuple

from . import settings
from .locators import (
    first_next,
    has_continue_to_matomo,
    has_superuser_form,
    has_superuser_login,
    has_website_name,
    installer_interactive,
)
from .messages import page_warnings
from .page import Position, failure_of, log, place, position, wait_dom_settled

FORMS_WITHOUT_A_CLICK = (
    (has_superuser_login, "Superuser form became available"),
    (has_superuser_form, "Superuser form container became available"),
    (has_website_name, "First website form became available"),
    (has_continue_to_matomo, "Continue-to-Matomo action is available"),
)


class Progress(NamedTuple):
    step: str
    outcome: str


def click(locator, *, timeout_s: float) -> None:
    deadline = time.time() + timeout_s

    def _within(limit_ms: int) -> int:
        return max(1, min(limit_ms, int((deadline - time.time()) * 1000)))

    locator.click(timeout=_within(2_000), trial=True)
    locator.click(timeout=_within(settings.PLAYWRIGHT_NAV_TIMEOUT_MS))


def _click_failure(page, locator, *, timeout_s: float) -> str:
    before_url = page.url
    failure = failure_of(click, locator, timeout_s=timeout_s)
    return failure if page.url == before_url else ""


def _after_click(label: str, before: Position, after: Position) -> Progress:
    log(
        f"[install] Clicked {label}; step {before.step} -> {after.step} "
        f"(url {before.url} -> {after.url})"
    )
    effect = f"led to step {after.step}" if after != before else "did not move the page"
    return Progress(after.step, f"{label} at step {before.step} {effect}")


def _progress_without_a_click(page, before: Position) -> Progress | None:
    now_at = position(page)
    if now_at != before:
        log(
            "[install] Installer progressed without explicit click; "
            f"step {before.step} -> {now_at.step} (url {before.url} -> {now_at.url})"
        )
        return Progress(now_at.step, "page moved on without a click")

    for is_there, event in FORMS_WITHOUT_A_CLICK:
        if is_there(page):
            log(
                f"[install] {event} without explicit click; "
                f"staying on step {now_at.step} (url {now_at.url})"
            )
            return Progress(now_at.step, "form appeared without a click")
    return None


def click_next_with_wait(page, *, timeout_s: float) -> Progress:
    before = position(page)
    last_warning_log_at = 0.0
    problem = "Could not find a Next/Continue control in the installer UI"
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        locator, label = first_next(page)
        if locator is not None:
            failure = _click_failure(page, locator, timeout_s=deadline - time.time())
            if failure:
                problem = f"No next page after {label} ({failure})"
                page.wait_for_timeout(250)
                continue
            if not wait_dom_settled(page, timeout_s=deadline - time.time()):
                problem = f"The page after {label} did not load"
                break
            return _after_click(label, before, position(page))

        wait_dom_settled(page)
        progress = _progress_without_a_click(page, before)
        if progress is not None:
            return progress

        now = time.time()
        if now - last_warning_log_at >= 5:
            page_warnings(page)
            last_warning_log_at = now
        page.wait_for_timeout(300)

    raise RuntimeError(f"{problem} within {timeout_s}s ({place(page)}).")


def wait_for_installer_interactive(page, *, timeout_s: int) -> None:
    log(f"[install] Waiting for interactive installer UI (timeout={timeout_s}s)...")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        wait_dom_settled(page)
        if installer_interactive(page):
            log("[install] Installer UI looks interactive.")
            return
        page.wait_for_timeout(300)

    raise RuntimeError(
        f"Installer UI did not become interactive within {timeout_s}s ({place(page)})."
    )
