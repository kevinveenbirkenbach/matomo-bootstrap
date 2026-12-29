import contextlib
import io
import os
import shutil
import socketserver
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
import unittest.mock

from local_server import serve

from matomo_bootstrap.deadline import urlopen
from matomo_bootstrap.errors import MatomoNotReadyError
from matomo_bootstrap.installers import web

HEAD = b"HTTP/1.1 200 OK\r\nContent-Length: 200\r\nConnection: close\r\n\r\n"
BODY = b"module=login".ljust(200)


class _Pieces(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        with contextlib.suppress(OSError):
            connection = self.request
            if self.server.tls:
                connection = self.server.tls.wrap_socket(connection, server_side=True)
            connection.recv(65536)
            connection.sendall(self.server.at_once)
            for byte in self.server.in_pieces:
                if self.server.stopped.wait(0.1):
                    return
                connection.sendall(bytes([byte]))


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def handle_error(self, *_args: object) -> None:
        return


class AnswerInPiecesTest(unittest.TestCase):
    def setUp(self) -> None:
        log = contextlib.redirect_stderr(io.StringIO())
        log.__enter__()
        self.addCleanup(log.__exit__, None, None, None)

    def _serve(self, at_once: bytes, in_pieces: bytes, tls=None) -> str:
        server = _Server(("127.0.0.1", 0), _Pieces)
        server.tls = tls
        server.at_once = at_once
        server.in_pieces = in_pieces
        server.stopped = threading.Event()
        serve(self, server)
        self.addCleanup(server.stopped.set)
        scheme = "https" if tls else "http"
        return f"{scheme}://127.0.0.1:{server.server_address[1]}"

    def _assert_quick(self, started: float) -> None:
        self.assertLess(time.monotonic() - started, 5)

    def test_waiting_ends_although_the_body_keeps_coming(self) -> None:
        url = self._serve(HEAD, BODY)
        started = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, "did not become reachable"):
            web.wait_http(url, timeout=2, request_timeout=30)
        self._assert_quick(started)

    def test_waiting_ends_although_the_headers_keep_coming(self) -> None:
        url = self._serve(b"", HEAD + BODY)
        started = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, "did not become reachable"):
            web.wait_http(url, timeout=2, request_timeout=30)
        self._assert_quick(started)

    def test_the_installed_check_bounds_the_whole_answer(self) -> None:
        for status in (b"200 OK", b"500 Error"):
            with self.subTest(status=status):
                url = self._serve(HEAD.replace(b"200 OK", status), BODY)
                started = time.monotonic()
                with unittest.mock.patch.object(web, "INSTALLED_CHECK_PAUSE_S", 0):
                    with self.assertRaises(MatomoNotReadyError):
                        web.is_installed(url, request_timeout=1)
                self._assert_quick(started)

    def test_an_answer_in_pieces_within_the_time_is_read_whole(self) -> None:
        url = self._serve(HEAD + BODY[:-5], BODY[-5:])
        with urlopen(url, timeout=5) as answer:
            self.assertEqual(answer.read(), BODY)

    @unittest.skipUnless(shutil.which("openssl"), "openssl makes the certificate")
    def test_the_time_limit_holds_over_https(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        key = os.path.join(folder.name, "key.pem")
        certificate = os.path.join(folder.name, "certificate.pem")
        subprocess.run(
            [
                *("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes"),
                *("-days", "1", "-subj", "/CN=127.0.0.1"),
                *("-addext", "subjectAltName=IP:127.0.0.1"),
                *("-keyout", key, "-out", certificate),
            ],
            check=True,
            capture_output=True,
        )
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(certificate, key)
        environment = unittest.mock.patch.dict(
            os.environ, {"SSL_CERT_FILE": certificate, "no_proxy": "127.0.0.1"}
        )
        with environment:
            with urlopen(self._serve(HEAD + BODY, b"", tls), timeout=5) as answer:
                self.assertEqual(answer.read(), BODY)
            url = self._serve(HEAD, BODY, tls)
            started = time.monotonic()
            with self.assertRaises(TimeoutError):
                with urlopen(url, timeout=1) as answer:
                    answer.read()
            self._assert_quick(started)


if __name__ == "__main__":
    unittest.main()
