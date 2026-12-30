from __future__ import annotations

import os
import time

from . import settings
from .page import address_and_title, log, step_hint

OWNER_ONLY_FOLDER = 0o700
OWNER_ONLY_FILE = 0o600


def _write(path: str, content: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, OWNER_ONLY_FILE)
    with open(descriptor, "wb") as file:
        file.write(content)


def _saved(path: str, produce, *, name: str) -> str:
    try:
        _write(path, produce())
    except Exception as exc:
        log(f"[install] Could not write {name}: {exc}")
        return "<unavailable>"
    return path


def _description(page, reason: str) -> bytes:
    url, title = address_and_title(page)
    lines = (
        f"reason: {reason}",
        f"url: {url}",
        f"title: {title}",
        f"step_hint: {step_hint(url)}",
    )
    return "".join(f"{line}\n" for line in lines).encode()


def dump_failure_artifacts(page, reason: str) -> None:
    folder = settings.INSTALLER_DEBUG_DIR
    os.makedirs(folder, mode=OWNER_ONLY_FOLDER, exist_ok=True)
    base = f"{folder}/installer-failure-{time.strftime('%Y%m%d-%H%M%S')}"

    screenshot = _saved(
        f"{base}.png", lambda: page.screenshot(full_page=True), name="screenshot"
    )
    html = _saved(f"{base}.html", lambda: page.content().encode(), name="HTML snapshot")
    meta = _saved(
        f"{base}.txt", lambda: _description(page, reason), name="metadata snapshot"
    )

    log("[install] Debug artifacts written:")
    log(f"[install]   screenshot: {screenshot}")
    log(f"[install]   html: {html}")
    log(f"[install]   meta: {meta}")
