"""Discord's own login page in a window.

The owner types the password into Discord's page. Oliver does not read it. Once
logged in, the page identifies itself to Discord with a session token, and that
token is what Oliver keeps. The browser profile is private: it leaves no cookies
or history on disk.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QDialog, QVBoxLayout, QWidget
from shiboken6 import delete, isValid

from .discord_link import clean_token

DISCORD_ORIGIN = "https://discord.com"


class SessionInterceptor(QWebEngineUrlRequestInterceptor):
    """Notices the session token on the page's own requests to Discord."""

    found = Signal(str)

    def __init__(self, origin: str = DISCORD_ORIGIN, parent=None) -> None:
        super().__init__(parent)
        self._origin = QUrl(origin)

    def _is_api_request(self, url: QUrl) -> bool:
        return (
            url.scheme() == self._origin.scheme()
            and url.host() == self._origin.host()
            and url.port() == self._origin.port()
            and url.path().startswith("/api/")
        )

    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:
        if not self._is_api_request(info.requestUrl()):
            return
        for name, values in info.httpHeaders().items():
            if bytes(name).lower() != b"authorization":
                continue
            value = values[0] if isinstance(values, (list, tuple)) else values
            token = clean_token(bytes(value).decode("ascii", "ignore"))
            if token:
                self.found.emit(token)


class _LoginPage(QWebEnginePage):
    """Keeps the window on Discord, so it cannot be used as a general browser."""

    def __init__(self, origin: str, profile: QWebEngineProfile, parent=None) -> None:
        super().__init__(profile, parent)
        self._origin = QUrl(origin)

    def acceptNavigationRequest(self, url: QUrl, _type, is_main_frame: bool) -> bool:
        if not is_main_frame:
            return True  # Embedded frames, such as Discord's CAPTCHA.
        return url.scheme() == self._origin.scheme() and url.host() == self._origin.host()

    def javaScriptConsoleMessage(self, *_args) -> None:
        pass  # Page messages could hold private details, so they are dropped.


class LoginWindow(QDialog):
    logged_in = Signal(str)

    def __init__(self, parent: QWidget | None = None, origin: str = DISCORD_ORIGIN) -> None:
        super().__init__(parent)
        self.setWindowTitle("Log in to Oliver's Discord account")
        self.resize(QSize(980, 720))
        self._done = False

        self._profile = QWebEngineProfile(self)  # Unnamed, so nothing is saved.
        self._interceptor = SessionInterceptor(origin, self)
        # Queued, because closing the window inside the engine's callback is unsafe.
        self._interceptor.found.connect(self._on_found, Qt.ConnectionType.QueuedConnection)
        self._profile.setUrlRequestInterceptor(self._interceptor)

        self._view = QWebEngineView(self)
        self._page = _LoginPage(origin, self._profile, self._view)
        self._view.setPage(self._page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._view)
        self._page.load(QUrl(f"{origin}/login"))

    def _on_found(self, token: str) -> None:
        if self._done:
            return
        self._done = True
        self.logged_in.emit(token)
        self.accept()

    def done(self, result: int) -> None:
        # The page must be gone before its profile, or the app crashes on exit.
        # Deleting it later is not enough, because the app may quit before then.
        if isValid(self._page):
            self._view.setPage(None)
            delete(self._page)
        super().done(result)
        self.deleteLater()
