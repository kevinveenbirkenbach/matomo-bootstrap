import contextlib
import hashlib
import io
import json
import os
import threading
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl

from matomo_bootstrap.errors import TokenCreationError
from matomo_bootstrap.http import HttpClient
from matomo_bootstrap.matomo_api import MatomoApi

PASSWORD = "correct horse battery"
TOKEN = "a" * 32
TOKEN_CALL = {
    "module": "API",
    "method": "UsersManager.createAppSpecificTokenAuth",
    "userLogin": "administrator",
    "passwordConfirmation": PASSWORD,
    "description": "test",
    "format": "json",
}


class _Matomo(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self._answer({"result": "error"}, 500)

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        form = parse_qsl(body, keep_blank_values=True)
        if self.server.echo_status:
            self._answer({"request": form}, self.server.echo_status)
        elif sorted(form) == sorted(TOKEN_CALL.items()):
            self._answer({"value": TOKEN}, 200, self.server.notice)
        else:
            self._answer({"result": "error"}, 200)

    def _answer(self, data: dict, status: int, notice: str = "") -> None:
        self.server.addresses.append(self.path)
        payload = (notice + json.dumps(data)).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return


class TestTokenCreation(unittest.TestCase):
    def setUp(self) -> None:
        environment = unittest.mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("MATOMO_BOOTSTRAP_TOKEN_AUTH", None)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Matomo)
        self.server.addresses = []
        self.server.notice = ""
        self.server.echo_status = 0
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.api = MatomoApi(
            client=HttpClient(
                f"http://127.0.0.1:{self.server.server_port}", timeout=20, debug=True
            ),
            debug=True,
        )

    def _create(self, password: str) -> str:
        return self.api.create_app_specific_token(
            admin_user="administrator", admin_password=password, description="test"
        )

    def test_the_password_never_stands_in_an_address(self) -> None:
        self.assertEqual(self._create(PASSWORD), TOKEN)
        digest = hashlib.md5(PASSWORD.encode()).hexdigest()
        for address in self.server.addresses:
            self.assertNotIn("password", address)
            self.assertNotIn(digest, address)

    def test_debug_output_holds_neither_password_nor_token(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as output:
            self._create(PASSWORD)
        self.assertIn("createAppSpecificTokenAuth", output.getvalue())
        self.assertNotIn(TOKEN, output.getvalue())
        self.assertNotIn(PASSWORD, output.getvalue())

    def test_an_answer_behind_a_php_notice_does_not_show_its_token(self) -> None:
        self.server.notice = "Deprecated: strftime() "
        with self.assertRaises(TokenCreationError) as caught:
            self._create(PASSWORD)
        self.assertNotIn(TOKEN, str(caught.exception))

    def test_a_failed_request_does_not_repeat_what_the_server_echoes(self) -> None:
        for status in (200, 500):
            with self.subTest(status=status):
                self.server.echo_status = status
                with self.assertRaises(TokenCreationError) as caught:
                    self._create(PASSWORD)
                self.assertNotIn(PASSWORD, str(caught.exception))

    def test_a_wrong_password_yields_no_token(self) -> None:
        with self.assertRaises(TokenCreationError):
            self._create("wrong")


if __name__ == "__main__":
    unittest.main()
