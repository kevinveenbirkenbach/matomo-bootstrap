from __future__ import annotations

import time

from ....config import Config
from .. import selectors, settings
from ..clicks import click, click_next_with_wait
from ..locators import first_present, superuser_form_ready
from ..messages import page_warnings
from ..page import log, place, wait_dom_settled, wait_until_gone
from .fill import fill_optional, fill_required, submitted_in_the_page


def _reload(page) -> None:
    try:
        page.reload(wait_until="domcontentloaded")
        wait_dom_settled(page)
    except Exception as exc:
        log(f"[install] setupSuperUser reload attempt failed: {exc}")
        return
    log("[install] Reloaded setupSuperUser page while waiting for superuser form.")


def _reload_is_due(waited_s: float) -> bool:
    interval_s = settings.INSTALLER_SUPERUSER_RELOAD_INTERVAL_S
    return interval_s > 0 and waited_s >= interval_s


def wait_for_superuser_login_field(
    page, *, timeout_s: float, poll_interval_ms: int
) -> bool:
    deadline = time.time() + timeout_s
    last_wait_log_at = 0.0
    last_reload_at = time.time()

    while time.time() < deadline:
        wait_dom_settled(page)
        if superuser_form_ready(page):
            return True

        now = time.time()
        if _reload_is_due(now - last_reload_at):
            _reload(page)
            last_reload_at = now
            if superuser_form_ready(page):
                return True

        if now - last_wait_log_at >= 5:
            log(
                "[install] setupSuperUser reached but superuser form is not visible yet; "
                f"waiting ({place(page)})"
            )
            page_warnings(page)
            last_wait_log_at = now

        page.wait_for_timeout(poll_interval_ms)

    return superuser_form_ready(page)


def _fill_and_click(page, config: Config) -> None:
    fill_required(
        page, selectors.SUPERUSER_LOGIN, config.admin_user, label="superuser login"
    )
    fill_required(
        page,
        selectors.SUPERUSER_PASSWORD,
        config.admin_password,
        label="superuser password",
    )
    fill_optional(page, selectors.SUPERUSER_PASSWORD_REPEAT, config.admin_password)
    fill_required(
        page, selectors.SUPERUSER_EMAIL, config.admin_email, label="superuser email"
    )
    page_warnings(page)

    submit, label = first_present(page, selectors.SUPERUSER_SUBMIT, timeout_s=0.5)
    if submit is None:
        click_next_with_wait(page, timeout_s=settings.INSTALLER_STEP_TIMEOUT_S)
        return
    click(submit, timeout_s=settings.PLAYWRIGHT_NAV_TIMEOUT_MS / 1000)
    wait_dom_settled(page)
    log(f"[install] Submitted superuser form via {label} fallback.")


def create_superuser(page, config: Config) -> None:
    account = [config.admin_user, config.admin_password, config.admin_email]
    if submitted_in_the_page(page, "superuser.js", account):
        wait_dom_settled(page)
        log("[install] Submitted superuser form via form.requestSubmit().")
    else:
        _fill_and_click(page, config)

    timeout_s = settings.INSTALLER_STEP_TIMEOUT_S
    if not wait_until_gone(page, superuser_form_ready, timeout_s=timeout_s):
        page_warnings(page)
        raise RuntimeError(
            "Superuser form submit did not progress to first website setup "
            f"within {timeout_s}s ({place(page)})."
        )
    page_warnings(page)
