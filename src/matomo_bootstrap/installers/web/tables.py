from __future__ import annotations

import contextlib
import time
import urllib.parse

from . import selectors, settings
from .locators import first_erase_tables
from .page import Position, failure_of, log, place, position, wait_dom_settled


@contextlib.contextmanager
def _accepted_dialogs(page):
    """Yields: a list with one entry per dialog of the page that was accepted."""
    accepted: list[bool] = []

    def _accept(dialog) -> None:
        accepted.append(True)
        try:
            log(f"[install] Accepting installer dialog: {dialog.message}")
        except Exception:
            log("[install] Accepting installer dialog.")
        failure_of(dialog.accept)

    page.on("dialog", _accept)
    try:
        yield accepted
    finally:
        page.remove_listener("dialog", _accept)


def _linked_cleanup_url(page) -> str:
    try:
        link = page.locator(selectors.ERASE_TABLES_CSS).first
        href = link.get_attribute("href")
        return urllib.parse.urljoin(page.url, href) if href else ""
    except Exception:
        return ""


def _built_cleanup_url(page) -> str:
    try:
        parsed = urllib.parse.urlparse(page.url)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    except Exception:
        return ""
    if query.get("action", [])[:1] != ["tablesCreation"]:
        return ""
    query["deleteTables"] = ["1"]
    return parsed._replace(query=urllib.parse.urlencode(query, doseq=True)).geturl()


def _open_cleanup_url(page) -> None:
    cleanup_url = _linked_cleanup_url(page) or _built_cleanup_url(page)
    if not cleanup_url:
        return
    try:
        page.goto(cleanup_url, wait_until="domcontentloaded")
        wait_dom_settled(page)
    except Exception as exc:
        log(f"[install] Cleanup URL fallback failed: {cleanup_url} ({exc})")
        return
    log(f"[install] Triggered existing-table cleanup via URL fallback: {cleanup_url}")


def _erase(page, locator, label: str) -> None:
    with _accepted_dialogs(page) as accepted:
        try:
            locator.click(timeout=settings.PLAYWRIGHT_NAV_TIMEOUT_MS, force=True)
            wait_dom_settled(page)
        except Exception as exc:
            log(f"[install] Cleanup click via {label} failed: {exc}")
            _open_cleanup_url(page)
    if accepted:
        log("[install] Existing-table cleanup dialog accepted.")


def _moved_on(page, before: Position) -> bool:
    now_at = position(page)
    if now_at == before:
        return False
    log(
        "[install] Existing-table cleanup progressed installer; "
        f"step {before.step} -> {now_at.step} (url {before.url} -> {now_at.url})"
    )
    return True


def resolve_tables_creation_conflict(page, *, timeout_s: int) -> bool:
    before = position(page)
    if "tablesCreation" not in before.step:
        return False

    locator, label = first_erase_tables(page)
    if locator is None:
        return False

    log(
        "[install] Detected existing tables during tablesCreation. "
        f"Trying cleanup via {label}."
    )
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        _erase(page, locator, label)
        wait_dom_settled(page)
        if _moved_on(page, before):
            return True

        locator, _ = first_erase_tables(page)
        if locator is None:
            log("[install] Existing-table cleanup control is gone.")
            return True
        page.wait_for_timeout(500)

    raise RuntimeError(
        "Detected existing Matomo tables but cleanup did not complete "
        f"within {timeout_s}s ({place(page)})."
    )
