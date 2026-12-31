"""共享的本地 HTTP 测试服务器生命周期。"""

from __future__ import annotations

import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def start_server(
    handler_or_server: type[BaseHTTPRequestHandler] | ThreadingHTTPServer,
) -> tuple[ThreadingHTTPServer, threading.Thread]:
    server = (
        handler_or_server
        if isinstance(handler_or_server, ThreadingHTTPServer)
        else ThreadingHTTPServer(("127.0.0.1", 0), handler_or_server)
    )
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    return server, thread


def stop_server(server: ThreadingHTTPServer, thread: threading.Thread) -> None:
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def fetch(request: urllib.request.Request, timeout: int = 30) -> tuple[int, dict, bytes]:
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, dict(response.headers), response.read()
