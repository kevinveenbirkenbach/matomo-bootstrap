import contextlib
import io
import unittest

from matomo_bootstrap.installers.web.tables import resolve_tables_creation_conflict

INSTALLER = "http://matomo/index.php?module=Installation&action="


class _Dialog:
    message = "Delete all tables?"

    def __init__(self) -> None:
        self.accepted = False

    def accept(self) -> None:
        self.accepted = True


class _EraseLink:
    def __init__(self, page: "_TablesPage", present: bool) -> None:
        self._page = page
        self._present = present

    @property
    def first(self) -> "_EraseLink":
        return self

    def count(self) -> int:
        return int(self._present)

    def get_attribute(self, _name: str) -> str | None:
        return self._page.link

    def click(self, **_kwargs: object) -> None:
        self._page.erase()


class _TablesPage:
    def __init__(self, *, action: str, link: str | None, clickable: bool) -> None:
        self.url = INSTALLER + action
        self.link = link
        self.dialog = _Dialog()
        self.opened: list[str] = []
        self._clickable = clickable
        self._listeners: list = []

    def locator(self, selector: str) -> _EraseLink:
        return _EraseLink(self, selector == "#eraseAllTables")

    def on(self, _event: str, listener) -> None:
        self._listeners.append(listener)

    def remove_listener(self, _event: str, listener) -> None:
        self._listeners.remove(listener)

    def erase(self) -> None:
        if not self._clickable:
            raise TimeoutError("another element covers the link")
        for listener in self._listeners:
            listener(self.dialog)
        self.url = INSTALLER + "tablesCreation&tablesCreated=1"

    def goto(self, url: str, **_kwargs: object) -> None:
        self.opened.append(url)
        self.url = url

    def wait_for_load_state(self, *_args: object, **_kwargs: object) -> None:
        return

    def wait_for_timeout(self, *_args: object) -> None:
        return


class ExistingTablesTest(unittest.TestCase):
    def _resolve(self, page: _TablesPage) -> bool:
        with contextlib.redirect_stderr(io.StringIO()):
            return resolve_tables_creation_conflict(page, timeout_s=1)

    def test_another_step_erases_nothing(self) -> None:
        page = _TablesPage(action="systemCheck", link=None, clickable=True)
        self.assertFalse(self._resolve(page))
        self.assertFalse(page.dialog.accepted)

    def test_the_click_accepts_the_question_of_the_page(self) -> None:
        page = _TablesPage(action="tablesCreation", link=None, clickable=True)
        self.assertTrue(self._resolve(page))
        self.assertTrue(page.dialog.accepted)
        self.assertEqual(page.opened, [])

    def test_a_failed_click_opens_the_address_of_the_link(self) -> None:
        page = _TablesPage(action="tablesCreation", link="?erase=now", clickable=False)
        self.assertTrue(self._resolve(page))
        self.assertEqual(page.opened, ["http://matomo/index.php?erase=now"])

    def test_a_failed_click_without_an_address_builds_it(self) -> None:
        page = _TablesPage(action="tablesCreation", link=None, clickable=False)
        self.assertTrue(self._resolve(page))
        self.assertEqual(page.opened, [INSTALLER + "tablesCreation&deleteTables=1"])


if __name__ == "__main__":
    unittest.main()
