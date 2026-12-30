from __future__ import annotations

from . import selectors
from .page import address_and_title, log

MOST_TEXTS_PER_SELECTOR = 50


def _count(page, selector: str) -> int:
    try:
        return page.locator(selector).count()
    except Exception:
        return 0


def _text(page, selector: str, index: int) -> str:
    try:
        return (page.locator(selector).nth(index).inner_text() or "").strip()
    except Exception:
        return ""


def _texts(page, selector: str) -> list[str]:
    shown = min(_count(page, selector), MOST_TEXTS_PER_SELECTOR)
    texts = [_text(page, selector, index) for index in range(shown)]
    return [text for text in texts if text]


def page_warnings(page) -> list[str]:
    """Returns: the warnings and errors the page shows, each text once."""
    url, title = address_and_title(page)
    texts = [text for selector in selectors.WARNINGS for text in _texts(page, selector)]
    invalid = _count(page, selectors.INVALID_FIELDS)
    if invalid > 0:
        texts.append(f"{invalid} field(s) marked aria-invalid=true.")

    unique = list(dict.fromkeys(texts))
    if unique:
        log(f"[install] page warnings/errors detected @ {url} ({title}):")
    for number, text in enumerate(unique, 1):
        log(f"[install]  {number}) {text}")
    return unique
