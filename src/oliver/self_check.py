"""Checks an installation without contacting Discord. Used by the GitHub build."""

from __future__ import annotations

import http.server
import threading

import keyring
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from .login_window import SessionInterceptor

FAKE_TOKEN = "self-check." + "x" * 50
PAGE = (
    "<script>const r = new XMLHttpRequest(); r.open('GET', '/api/v9/test');"
    f"r.setRequestHeader('Authorization', '{FAKE_TOKEN}'); r.send();</script>"
)


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE.encode() if self.path in ("/", "/login") else b"ok")

    def log_message(self, *_args) -> None:
        pass


def login_page_works(app: QApplication, timeout_ms: int = 30_000) -> bool:
    """Load a local page in the web engine and pick up its session token."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    found: list[str] = []
    interceptor = SessionInterceptor(origin)
    interceptor.found.connect(lambda token: (found.append(token), app.quit()))
    profile = QWebEngineProfile()
    profile.setUrlRequestInterceptor(interceptor)
    page = QWebEnginePage(profile)
    page.load(QUrl(origin + "/"))
    timer = QTimer(singleShot=True)
    timer.timeout.connect(app.quit)
    timer.start(timeout_ms)
    app.exec()
    timer.stop()
    server.shutdown()
    delete(page)  # Before its profile, or the web engine crashes on exit.
    delete(profile)
    return found[:1] == [FAKE_TOKEN]


def run(app: QApplication) -> int:
    works = login_page_works(app)
    print("Login page:", "ok" if works else "FAILED")
    print("Keyring:", type(keyring.get_keyring()).__module__)
    return 0 if works else 1
