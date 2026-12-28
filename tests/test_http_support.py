"""共享 HTTP 测试服务器必须按正确顺序完整退出。"""

from __future__ import annotations

import unittest
from http.server import BaseHTTPRequestHandler
from unittest import mock

from tests.http_support import start_server, stop_server


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


class HttpSupportTest(unittest.TestCase):
    def test_stop_server_closes_after_shutdown(self) -> None:
        calls: list[str] = []
        server = mock.Mock()
        server.shutdown.side_effect = lambda: calls.append("shutdown")
        server.server_close.side_effect = lambda: calls.append("server_close")

        stop_server(server, mock.Mock())

        self.assertEqual(calls, ["shutdown", "server_close"])

    def test_stop_server_waits_for_serve_forever_thread(self) -> None:
        server, thread = start_server(Handler)
        stop_server(server, thread)
        self.assertFalse(thread.is_alive())
