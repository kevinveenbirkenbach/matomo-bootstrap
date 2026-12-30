import contextlib
import io
import json
import os
import threading
import time
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from matomo_bootstrap.config import HTTP_TIMEOUT_S, Config
from matomo_bootstrap.errors import MatomoNotReadyError
from matomo_bootstrap.installers.web import clicks, detection
from matomo_bootstrap.service import run

LOGIN_PAGE = b'<a href="index.php?module=Login">Matomo</a>'
INSTALLER_PAGE = b'<body id="installation">'


class _SlowMatomo(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.server.requests += 1
        time.sleep(self.server.delays.pop(0) if self.server.delays else 0)
        with contextlib.suppress(ConnectionError):
            self.send_response(self.server.status)
            self.send_header("Content-Length", str(len(self.server.page)))
            self.end_headers()
            self.wfile.write(self.server.page)

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.page = json.dumps({"value": "a" * 32}).encode()
        self.do_GET()

    def log_message(self, *_args: object) -> None:
        return


class _NoElement:
    def count(self) -> int:
        return 0


class _NextButton:
    def __init__(self, page: "_SlowInstallerPage") -> None:
        self._page = page

    @property
    def first(self) -> "_NextButton":
        return self

    def count(self) -> int:
        return 1

    def is_visible(self) -> bool:
        return True

    def click(self, *, timeout: float, trial: bool = False) -> None:
        if self._page.covered_checks > 0:
            self._page.covered_checks -= 1
            self._page.longest_covered_wait_ms = timeout
            raise TimeoutError("another element covers the button")
        if trial:
            return
        self._page.clicks += 1
        if self._page.moves_on_by_itself or timeout >= self._page.answer_after_ms:
            self._page.url = "http://matomo/index.php?action=databaseSetup"
        if timeout < self._page.answer_after_ms:
            raise TimeoutError("the next page has not answered yet")


class _SlowInstallerPage:
    def __init__(self, *, answer_after_ms: int) -> None:
        self.url = "http://matomo/index.php?action=systemCheck"
        self.answer_after_ms = answer_after_ms
        self.clicks = 0
        self.covered_checks = 0
        self.longest_covered_wait_ms = 0.0
        self.moves_on_by_itself = False

    def get_by_role(self, *_args: object, **_kwargs: object) -> _NextButton:
        return _NextButton(self)

    def locator(self, *_args: object) -> _NoElement:
        return _NoElement()

    def title(self) -> str:
        return "Installation"

    def wait_for_load_state(self, *_args: object, **_kwargs: object) -> None:
        return

    def wait_for_timeout(self, milliseconds: float) -> None:
        time.sleep(milliseconds / 1000)


class TestSlowAnswers(unittest.TestCase):
    def _start(self, address: tuple[str, int]) -> ThreadingHTTPServer:
        server = ThreadingHTTPServer(address, _SlowMatomo)
        server.page = LOGIN_PAGE
        server.status = 200
        server.delays = []
        server.requests = 0
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self) -> None:
        self.server = self._start(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        log = contextlib.redirect_stderr(io.StringIO())
        log.__enter__()
        self.addCleanup(log.__exit__, None, None, None)

    def _answer_after(self, *seconds: float) -> None:
        self.server.delays = list(seconds)

    def _installed(self, url: str | None = None) -> bool:
        return detection.is_installed(url or self.url, request_timeout=HTTP_TIMEOUT_S)

    def test_an_answer_after_three_seconds_counts_as_reachable(self) -> None:
        self._answer_after(3, 3, 3)
        detection.wait_http(self.url, timeout=8, request_timeout=HTTP_TIMEOUT_S)
        self.assertEqual(self.server.requests, 1)

    def test_a_login_page_after_six_seconds_counts_as_installed(self) -> None:
        self._answer_after(6)
        self.assertTrue(self._installed())

    def test_one_timeout_is_asked_again(self) -> None:
        self._answer_after(1)
        with unittest.mock.patch.object(detection, "INSTALLED_CHECK_PAUSE_S", 0):
            self.assertTrue(detection.is_installed(self.url, request_timeout=0.3))

    def test_a_server_that_never_answers_is_no_missing_installation(self) -> None:
        self._answer_after(1, 1, 1, 1, 1)
        with unittest.mock.patch.object(detection, "INSTALLED_CHECK_PAUSE_S", 0):
            with self.assertRaises(MatomoNotReadyError):
                detection.is_installed(self.url, request_timeout=0.2)

    def test_a_server_that_restarts_is_asked_again(self) -> None:
        with ThreadingHTTPServer(("127.0.0.1", 0), _SlowMatomo) as gone:
            address = gone.server_address
        restart = threading.Timer(1, self._start, kwargs={"address": address})
        restart.start()
        self.addCleanup(restart.join)
        self.assertTrue(self._installed(f"http://127.0.0.1:{address[1]}"))

    def test_the_installer_page_is_a_missing_installation(self) -> None:
        self.server.page = INSTALLER_PAGE
        self.assertFalse(self._installed())

    def test_a_login_page_behind_an_error_status_counts_as_installed(self) -> None:
        self.server.status = 500
        self.assertTrue(self._installed())

    def test_a_next_page_after_eight_seconds_needs_one_click(self) -> None:
        page = _SlowInstallerPage(answer_after_ms=8_000)
        step = clicks.click_next_with_wait(page, timeout_s=10).step
        self.assertEqual(step, ":databaseSetup")
        self.assertEqual(page.clicks, 1)

    def test_a_covered_button_is_tried_again_soon(self) -> None:
        page = _SlowInstallerPage(answer_after_ms=0)
        page.covered_checks = 1
        progress = clicks.click_next_with_wait(page, timeout_s=3)
        self.assertEqual(progress.step, ":databaseSetup")
        self.assertLessEqual(page.longest_covered_wait_ms, 2_000)

    def test_a_page_that_moved_on_is_not_clicked_again(self) -> None:
        page = _SlowInstallerPage(answer_after_ms=10**9)
        page.moves_on_by_itself = True
        progress = clicks.click_next_with_wait(page, timeout_s=3)
        self.assertEqual(progress.step, ":databaseSetup")
        self.assertEqual(page.clicks, 1)

    def test_a_click_without_a_next_page_is_named_in_the_error(self) -> None:
        page = _SlowInstallerPage(answer_after_ms=10**9)
        with self.assertRaisesRegex(RuntimeError, "No next page after link:Next"):
            clicks.click_next_with_wait(page, timeout_s=1)

    def test_a_slow_first_setup_still_gets_its_token(self) -> None:
        self._answer_after(*[1.5] * 4)
        config = Config(
            base_url=self.url,
            admin_user="administrator",
            admin_password="password",
            admin_email="administrator@example.org",
            timeout=1,
        )
        with unittest.mock.patch.dict(os.environ):
            os.environ.pop("MATOMO_BOOTSTRAP_TOKEN_AUTH", None)
            self.assertEqual(run(config), "a" * 32)

    def test_waiting_ends_at_the_time_limit(self) -> None:
        self._answer_after(*[5] * 20)
        started = time.monotonic()
        with self.assertRaises(RuntimeError):
            detection.wait_http(self.url, timeout=2, request_timeout=HTTP_TIMEOUT_S)
        self.assertLess(time.monotonic() - started, 4)


if __name__ == "__main__":
    unittest.main()
