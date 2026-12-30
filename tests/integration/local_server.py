import socketserver
import threading
import unittest


def serve(test: unittest.TestCase, server: socketserver.BaseServer) -> None:
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    test.addCleanup(thread.join)
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
