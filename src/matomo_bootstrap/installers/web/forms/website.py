from __future__ import annotations

from .. import selectors, settings
from ..clicks import click_next_with_wait
from ..locators import (
    BUTTON_TIMEOUT_S,
    RETRY_INTERVAL_S,
    count_locator,
    has_website_name,
)
from ..messages import page_warnings
from ..page import log, place, wait_dom_settled, wait_until_gone
from .fill import fill_optional, submitted_in_the_page

TIMEZONE_BOX = 0
ECOMMERCE_BOX = 2


def _choose(page, box: int, text: str, *, name: str) -> None:
    try:
        boxes = page.get_by_role("combobox")
        found = count_locator(
            boxes, timeout_s=BUTTON_TIMEOUT_S, retry_interval_s=RETRY_INTERVAL_S
        )
        if found > box:
            boxes.nth(box).click(timeout=2_000)
            page.get_by_role("listbox").get_by_text(text).click(timeout=2_000)
    except Exception:
        log(f"{name} selection skipped (not found / changed UI).")


def _fill_and_click(page) -> None:
    fill_optional(page, selectors.WEBSITE_NAME, settings.SITE_NAME)
    fill_optional(page, selectors.WEBSITE_URL, settings.SITE_URL)
    page_warnings(page)
    _choose(page, TIMEZONE_BOX, settings.SITE_TIMEZONE, name="Timezone")
    _choose(page, ECOMMERCE_BOX, settings.SITE_ECOMMERCE, name="Ecommerce")
    page_warnings(page)
    click_next_with_wait(page, timeout_s=settings.INSTALLER_STEP_TIMEOUT_S)


def create_first_website(page) -> None:
    site = [
        settings.SITE_NAME,
        settings.SITE_URL,
        settings.SITE_TIMEZONE,
        settings.SITE_ECOMMERCE,
    ]
    if submitted_in_the_page(page, "website.js", site):
        wait_dom_settled(page)
        log("[install] Submitted first website form via form.requestSubmit().")
    else:
        _fill_and_click(page)

    timeout_s = settings.INSTALLER_STEP_TIMEOUT_S
    if not wait_until_gone(page, has_website_name, timeout_s=timeout_s):
        page_warnings(page)
        raise RuntimeError(
            "First website form submit did not progress to tracking code "
            f"within {timeout_s}s ({place(page)})."
        )
    page_warnings(page)
