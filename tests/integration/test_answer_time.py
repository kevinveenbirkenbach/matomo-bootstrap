import contextlib
import io
import os
import shutil
import socket
import socketserver
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from _local_server import serve

from matomo_bootstrap.deadline import urlopen
from matomo_bootstrap.errors import MatomoNotReadyError
from matomo_bootstrap.http import HttpClient
from matomo_bootstrap.installers.web import detection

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


class _Redirect(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        time.sleep(0.6)
        self.send_response(302)
        self.send_header("Location", "/next")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_args: object) -> None:
        return


class _Cookies(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self._answer()

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers["Content-Length"]))
        self._answer()

    def _answer(self) -> None:
        body = self.headers.get("Cookie", "").encode()
        self.send_response(200)
        self.send_header("Set-Cookie", "session=kept")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:
        return


class ConnectionTimeTest(unittest.TestCase):
    def setUp(self) -> None:
        environment = unittest.mock.patch.dict(os.environ, {"no_proxy": "127.0.0.1"})
        environment.start()
        self.addCleanup(environment.stop)

    def _serve(self, handler) -> str:
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        serve(self, server)
        return f"http://127.0.0.1:{server.server_port}"

    def test_a_redirected_connection_gets_only_the_time_left(self) -> None:
        url = self._serve(_Redirect)
        connect = socket.create_connection
        connections = []

        def second_hangs(address, timeout, *args, **kwargs):
            connections.append(address)
            if len(connections) == 1:
                return connect(address, timeout, *args, **kwargs)
            time.sleep(timeout)
            raise TimeoutError("timed out")

        started = time.monotonic()
        with unittest.mock.patch.object(socket, "create_connection", second_hangs):
            with self.assertRaises(urllib.error.URLError):
                urlopen(url, timeout=1)
        self.assertEqual(len(connections), 2)
        self.assertLess(time.monotonic() - started, 1.4)

    def test_no_connection_is_opened_without_time_left(self) -> None:
        with unittest.mock.patch.object(socket, "create_connection") as connect:
            with self.assertRaises(urllib.error.URLError) as caught:
                urlopen("http://127.0.0.1:1", timeout=0)
        self.assertIsInstance(caught.exception.reason, TimeoutError)
        connect.assert_not_called()

    def test_the_tls_handshake_gets_only_the_time_left(self) -> None:
        silent = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(silent.close)
        connect = socket.create_connection

        def slow(*args, **kwargs):
            time.sleep(0.8)
            return connect(*args, **kwargs)

        started = time.monotonic()
        with unittest.mock.patch.object(socket, "create_connection", slow):
            with self.assertRaises((urllib.error.URLError, TimeoutError)):
                urlopen(f"https://127.0.0.1:{silent.getsockname()[1]}", timeout=1)
        self.assertLess(time.monotonic() - started, 1.5)

    def test_the_client_sends_its_cookie_back(self) -> None:
        client = HttpClient(self._serve(_Cookies), timeout=20)
        client.get("/", {})
        self.assertEqual(client.get("/", {}), (200, "session=kept"))
        self.assertEqual(client.post("/", {}), (200, "session=kept"))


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
            detection.wait_http(url, timeout=2, request_timeout=30)
        self._assert_quick(started)

    def test_waiting_ends_although_the_headers_keep_coming(self) -> None:
        url = self._serve(b"", HEAD + BODY)
        started = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, "did not become reachable"):
            detection.wait_http(url, timeout=2, request_timeout=30)
        self._assert_quick(started)

    def test_the_installed_check_bounds_the_whole_answer(self) -> None:
        for status in (b"200 OK", b"500 Error"):
            with self.subTest(status=status):
                url = self._serve(HEAD.replace(b"200 OK", status), BODY)
                started = time.monotonic()
                with unittest.mock.patch.object(
                    detection, "INSTALLED_CHECK_PAUSE_S", 0
                ):
                    with self.assertRaises(MatomoNotReadyError):
                        detection.is_installed(url, request_timeout=1)
                self._assert_quick(started)

    def test_the_client_bounds_the_whole_answer(self) -> None:
        for method in ("get", "post"):
            with self.subTest(method=method):
                client = HttpClient(self._serve(HEAD, BODY), timeout=1)
                started = time.monotonic()
                with self.assertRaises(TimeoutError):
                    getattr(client, method)("/", {})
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
