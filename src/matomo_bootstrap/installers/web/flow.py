from __future__ import annotations

import time

from ...config import Config
from ..base import Installer
from . import settings
from .clicks import click_next_with_wait, wait_for_installer_interactive
from .detection import is_installed, wait_http
from .failure import dump_failure_artifacts
from .forms.superuser import create_superuser, wait_for_superuser_login_field
from .forms.website import create_first_website
from .locators import (
    BUTTON_TIMEOUT_S,
    RETRY_INTERVAL_S,
    count_locator,
    first_continue_to_matomo,
    superuser_form_ready,
)
from .messages import page_warnings
from .page import log, place, position, wait_dom_settled
from .tables import resolve_tables_creation_conflict

SUPERUSER_POLL_INTERVAL_MS = 300


def _step_timeout_s(page) -> int:
    if "tablesCreation" not in position(page).step:
        return settings.INSTALLER_STEP_TIMEOUT_S
    return max(
        settings.INSTALLER_STEP_TIMEOUT_S, settings.INSTALLER_TABLES_CREATION_TIMEOUT_S
    )


def _go_to_the_superuser_form(page) -> None:
    deadline = time.time() + settings.INSTALLER_STEP_DEADLINE_S
    last_click = "none"

    while not superuser_form_ready(page):
        now = time.time()
        if now >= deadline:
            raise RuntimeError(
                "Installer did not reach superuser form "
                f"within {settings.INSTALLER_STEP_DEADLINE_S}s "
                f"({place(page)}, last click: {last_click})."
            )

        if "setupSuperUser" in position(page).step:
            if wait_for_superuser_login_field(
                page,
                timeout_s=deadline - now,
                poll_interval_ms=SUPERUSER_POLL_INTERVAL_MS,
            ):
                break
            continue

        if not resolve_tables_creation_conflict(
            page, timeout_s=settings.INSTALLER_TABLES_ERASE_TIMEOUT_S
        ):
            progress = click_next_with_wait(page, timeout_s=_step_timeout_s(page))
            last_click = progress.outcome
        page_warnings(page)


def _leave_the_installer(page) -> None:
    tracking_code_next = page.get_by_role("link", name="Next »")
    found = count_locator(
        tracking_code_next,
        timeout_s=BUTTON_TIMEOUT_S,
        retry_interval_s=RETRY_INTERVAL_S,
    )
    if found > 0:
        tracking_code_next.click()
        wait_dom_settled(page)
        page_warnings(page)

    to_matomo, _ = first_continue_to_matomo(page)
    if to_matomo is not None:
        to_matomo.click()
        wait_dom_settled(page)
        page_warnings(page)
    page.wait_for_timeout(1_000)


def _install(page, config: Config) -> None:
    page.goto(config.base_url, wait_until="domcontentloaded")
    wait_for_installer_interactive(page, timeout_s=settings.INSTALLER_READY_TIMEOUT_S)
    page_warnings(page)
    _go_to_the_superuser_form(page)
    create_superuser(page, config)
    create_first_website(page)
    _leave_the_installer(page)
    if not is_installed(config.base_url, request_timeout=config.request_timeout):
        page_warnings(page)
        raise RuntimeError("[install] Installer did not reach installed state.")


class WebInstaller(Installer):
    def ensure_installed(self, config: Config) -> None:
        wait_http(
            config.base_url,
            timeout=settings.INSTALLER_READY_TIMEOUT_S,
            request_timeout=config.request_timeout,
        )
        if is_installed(config.base_url, request_timeout=config.request_timeout):
            log("[install] Matomo already looks installed. Skipping installer.")
            return

        from playwright.sync_api import sync_playwright

        log("[install] Running Matomo web installer via Playwright (recorded flow)...")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=settings.PLAYWRIGHT_HEADLESS,
                slow_mo=settings.PLAYWRIGHT_SLOWMO_MS
                if settings.PLAYWRIGHT_SLOWMO_MS > 0
                else None,
            )
            context = browser.new_context()
            page = context.new_page()
            page.set_default_navigation_timeout(settings.PLAYWRIGHT_NAV_TIMEOUT_MS)
            page.set_default_timeout(settings.PLAYWRIGHT_NAV_TIMEOUT_MS)
            try:
                _install(page, config)
            except Exception as exc:
                dump_failure_artifacts(page, reason=str(exc))
                raise
            finally:
                context.close()
                browser.close()

        log("[install] Installation finished.")
