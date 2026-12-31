"""本地 HTTP 测试服务器的响应和资源释放。"""

from __future__ import annotations

import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler

from tests.http_support import fetch, start_server, stop_server


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


class HttpSupportTest(unittest.TestCase):
    def test_http_error_returns_body_and_releases_server(self):
        server, thread = start_server(Handler)
        try:
            status, headers, body = fetch(urllib.request.Request(f"http://127.0.0.1:{server.server_port}/"))
            self.assertEqual(status, 501)
            self.assertEqual(int(headers["Content-Length"]), len(body))
        finally:
            stop_server(server, thread)
        self.assertEqual(server.fileno(), -1)

    def test_stop_server_waits_for_serve_forever_thread(self) -> None:
        server, thread = start_server(Handler)
        stop_server(server, thread)
        self.assertFalse(thread.is_alive())
