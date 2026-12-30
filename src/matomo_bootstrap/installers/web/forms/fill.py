from __future__ import annotations

from importlib.resources import files

from ..locators import first_present
from ..page import failure_of, place


def submitted_in_the_page(page, script: str, values: list[str]) -> bool:
    """Returns: True when the script of this package filled and sent the form."""
    source = files(__package__).joinpath(script).read_text(encoding="utf-8")
    try:
        return bool(page.evaluate(source, values))
    except Exception:
        return False


def _fill(locator, value: str, field: str) -> None:
    """
    Args:
        value: what is typed in, never part of an error text.
    """
    failure_of(locator.click, timeout=2_000)
    failure = failure_of(locator.fill, value)
    if failure:
        raise RuntimeError(f"Could not fill installer field '{field}' ({failure}).")


def fill_required(page, css, value: str, *, label: str) -> None:
    locator, _ = first_present(page, css, timeout_s=1.0)
    if locator is None:
        raise RuntimeError(
            f"Could not locate required installer field '{label}' ({place(page)})."
        )
    _fill(locator, value, label)


def fill_optional(page, css, value: str) -> bool:
    locator, label = first_present(page, css, timeout_s=0.5)
    if locator is None:
        return False
    _fill(locator, value, label)
    return True
