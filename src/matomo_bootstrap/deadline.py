from __future__ import annotations

import http.client
import io
import socket
import time
import urllib.request


class _DeadlineReader(io.RawIOBase):
    def __init__(self, sock: socket.socket, deadline: float) -> None:
        self._sock = sock
        self._raw = sock.makefile("rb", buffering=0)
        self._deadline = deadline

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int | None:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("the answer took longer than the time given")
        self._sock.settimeout(remaining)
        return self._raw.readinto(buffer)

    def close(self) -> None:
        self._raw.close()
        super().close()


class _DeadlineSocket:
    def __init__(self, sock: socket.socket, deadline: float) -> None:
        self._sock = sock
        self._deadline = deadline

    def makefile(self, *_args: object, **_kwargs: object) -> io.BufferedReader:
        return io.BufferedReader(_DeadlineReader(self._sock, self._deadline))


def urlopen(
    url: str | urllib.request.Request,
    *,
    timeout: float,
    handlers: tuple[urllib.request.BaseHandler, ...] = (),
):
    deadline = time.monotonic() + timeout

    class Response(http.client.HTTPResponse):
        def __init__(self, sock, *args, **kwargs) -> None:
            super().__init__(_DeadlineSocket(sock, deadline), *args, **kwargs)

    def _left() -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("the answer took longer than the time given")
        return remaining

    def _dial(address, _timeout, source_address) -> socket.socket:
        sock = socket.create_connection(address, _left(), source_address)
        try:
            sock.settimeout(_left())
        except TimeoutError:
            sock.close()
            raise
        return sock

    class Bounded:
        def connect(self) -> None:
            self._create_connection = _dial
            super().connect()

    class Connection(Bounded, http.client.HTTPConnection):
        response_class = Response

    class TlsConnection(Bounded, http.client.HTTPSConnection):
        response_class = Response

    class Handler(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(Connection, req)

    class TlsHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(TlsConnection, req)

    opener = urllib.request.build_opener(Handler, TlsHandler, *handlers)
    return opener.open(url, timeout=timeout)
