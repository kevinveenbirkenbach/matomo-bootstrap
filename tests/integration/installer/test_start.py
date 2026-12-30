import contextlib
import io
import sys
import tempfile
import types
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from _local_server import serve

from matomo_bootstrap.config import Config
from matomo_bootstrap.errors import MatomoNotReadyError
from matomo_bootstrap.installers.web import detection, settings
from matomo_bootstrap.installers.web.flow import WebInstaller

LOGIN_PAGE = b'<a href="index.php?module=Login">Matomo</a>'
UNTRUSTED_HOST_PAGE = b"""<title>Sign in - Matomo</title>
<strong>Warning:</strong> You are now accessing Matomo from
<strong>http://other.example/</strong>, but Matomo has been configured to run at
<pre>[General]
trusted_hosts[] = "other.example"</pre>"""
PROXY_PAGE = b"<html><h1>Bad Gateway</h1></html>"
INSTALLER_PAGE = (
    "<title>Matomo 5.3.2 &rsaquo; Instalação</title>"
    '<body ng-app="app" id="installation">'
).encode()
OTHER_PAGE = b"<title>Matomo</title><h1>Maintenance</h1>"


class _Answers(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.server.requests += 1
        answers = self.server.answers
        status, page = answers.pop(0) if len(answers) > 1 else answers[0]
        self.send_response(status)
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *_args: object) -> None:
        return


class _StuckLocator:
    def __init__(self, page: "_StuckPage", present: bool) -> None:
        self._page = page
        self._present = present

    @property
    def first(self) -> "_StuckLocator":
        return self

    def count(self) -> int:
        return int(self._present)

    def is_visible(self) -> bool:
        return self._present

    def click(self, **_kwargs: object) -> None:
        return


class _StuckPage:
    url = "http://matomo/index.php?action=systemCheck"

    def get_by_role(self, role: str, name: str) -> _StuckLocator:
        return _StuckLocator(self, (role, name) == ("link", "Next »"))

    def get_by_text(self, *_args: object, **_kwargs: object) -> _StuckLocator:
        return _StuckLocator(self, False)

    def locator(self, *_args: object) -> _StuckLocator:
        return _StuckLocator(self, False)

    def title(self) -> str:
        return "Installation"

    def wait_for_load_state(self, *_args: object, **_kwargs: object) -> None:
        return

    def wait_for_timeout(self, *_args: object) -> None:
        return

    def goto(self, *_args: object, **_kwargs: object) -> None:
        return

    def set_default_navigation_timeout(self, *_args: object) -> None:
        return

    def set_default_timeout(self, *_args: object) -> None:
        return

    def screenshot(self, **_kwargs: object) -> None:
        return

    def content(self) -> str:
        return ""


class InstallerStartTest(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Answers)
        self.server.requests = 0
        serve(self, self.server)

        self.playwright = unittest.mock.MagicMock(
            side_effect=AssertionError("the web installer started")
        )
        api = types.ModuleType("playwright.sync_api")
        api.sync_playwright = self.playwright
        debug_dir = tempfile.TemporaryDirectory()
        self.addCleanup(debug_dir.cleanup)
        for patch in (
            unittest.mock.patch.dict(
                sys.modules,
                {
                    "playwright": types.ModuleType("playwright"),
                    "playwright.sync_api": api,
                },
            ),
            unittest.mock.patch.object(detection, "INSTALLED_CHECK_PAUSE_S", 0),
            unittest.mock.patch.object(settings, "INSTALLER_DEBUG_DIR", debug_dir.name),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def _ensure_installed(self, *answers: tuple[int, bytes]) -> None:
        self.server.answers = list(answers)
        WebInstaller().ensure_installed(
            Config(
                base_url=f"http://127.0.0.1:{self.server.server_port}",
                admin_user="administrator",
                admin_password="password",
                admin_email="administrator@example.org",
            )
        )

    def test_an_untrusted_host_is_named_and_starts_no_installer(self) -> None:
        with self.assertRaisesRegex(MatomoNotReadyError, "trusted_hosts"):
            self._ensure_installed((200, UNTRUSTED_HOST_PAGE))
        self.playwright.assert_not_called()

    def test_a_proxy_error_is_named_and_starts_no_installer(self) -> None:
        for status in (502, 503, 504):
            with self.subTest(status=status):
                self.server.requests = 0
                with self.assertRaisesRegex(MatomoNotReadyError, f"HTTP {status}"):
                    self._ensure_installed((status, PROXY_PAGE))
                asked = 1 + detection.INSTALLED_CHECK_ATTEMPTS
                self.assertEqual(self.server.requests, asked)
        self.playwright.assert_not_called()

    def test_an_unknown_page_starts_no_installer(self) -> None:
        for status in (200, 500):
            with self.subTest(status=status):
                with self.assertRaises(MatomoNotReadyError):
                    self._ensure_installed((status, OTHER_PAGE))
        self.playwright.assert_not_called()

    def test_a_proxy_error_is_asked_again(self) -> None:
        self._ensure_installed((200, LOGIN_PAGE), (502, PROXY_PAGE), (200, LOGIN_PAGE))
        self.assertEqual(self.server.requests, 3)
        self.playwright.assert_not_called()

    def test_clicks_that_move_nothing_are_named_at_the_step_deadline(self) -> None:
        self.playwright.side_effect = None
        started = self.playwright.return_value.__enter__.return_value
        context = started.chromium.launch.return_value.new_context.return_value
        context.new_page.return_value = _StuckPage()
        expected = (
            r"did not reach superuser form .*last click: link:Next » "
            r"at step :systemCheck did not move the page"
        )
        with unittest.mock.patch.object(settings, "INSTALLER_STEP_DEADLINE_S", 0.2):
            with self.assertRaisesRegex(RuntimeError, expected):
                self._ensure_installed((200, INSTALLER_PAGE))


if __name__ == "__main__":
    unittest.main()
