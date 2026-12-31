import http.server
import threading

import pytest
from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPalette

from oliver import session_store
from oliver.connection_test import FAILED, PASSED, WAITING, MainWindow
from oliver.discord_link import Incoming, Kind, ReplyResult
from oliver.login_window import LoginWindow
from oliver.self_check import FAKE_TOKEN, _Handler

TOKEN = "x" * 60
ALEX = 1234567890123456789  # As large as a real Discord ID.


class FakeLink(QObject):
    state_changed = Signal(str, str)
    incoming = Signal(object)
    reply_finished = Signal(object)

    def __init__(self):
        super().__init__()
        self.running = False
        self.started = []
        self.reply_to = set()

    def start(self, token):
        self.running = True
        self.started.append(token)
        self.state_changed.emit("connecting", "")

    def stop(self, wait_seconds=0):
        self.running = False
        self.state_changed.emit("stopped", "")

    def set_reply_to(self, person_ids):
        self.reply_to = person_ids


class FakeStore:
    def __init__(self, token=None, broken=False):
        self.token, self.broken = token, broken

    def load(self):
        return self.token

    def save(self, token):
        if self.broken:
            raise session_store.StoreError
        self.token = token

    def forget(self):
        self.token = None


@pytest.fixture
def link(app):
    return FakeLink()


def test_first_run_asks_for_login(link):
    window = MainWindow(link, FakeStore())
    assert window.main_button.text() == "Log in to Discord"
    assert not window.forget_button.isEnabled()


def test_saved_login_connects_with_one_click(link):
    window = MainWindow(link, FakeStore(TOKEN))
    assert window.main_button.text() == "Connect"
    window.main_button.click()
    assert link.started == [TOKEN]
    link.state_changed.emit("online", "")
    assert window.main_button.text() == "Stop"
    window.main_button.click()
    assert window.main_button.text() == "Connect"


def test_new_login_is_saved_and_connects(link):
    store = FakeStore()
    window = MainWindow(link, store)
    window._use_token(TOKEN)
    assert store.token == TOKEN and link.started == [TOKEN]
    assert window._results["saved"] == PASSED


def test_broken_keyring_does_not_block_the_test(link):
    window = MainWindow(link, FakeStore(broken=True))
    window._use_token(TOKEN)
    assert link.started == [TOKEN]
    assert window._results["saved"] == FAILED


def test_rejected_login_is_forgotten_and_not_retried(link):
    store = FakeStore(TOKEN)
    window = MainWindow(link, store)
    window.main_button.click()
    link.running = False
    link.state_changed.emit("rejected", "")
    assert store.token is None
    assert link.started == [TOKEN]
    assert window.main_button.text() == "Log in to Discord"
    assert "Log in again" in window.status.text()


def test_ticking_a_person_allows_replies(link):
    window = MainWindow(link, FakeStore(TOKEN))
    event = Incoming(Kind.DM, ALEX, "Alex", "Direct message", 5)
    link.incoming.emit(event)
    link.incoming.emit(event)
    assert window.people.count() == 1
    assert link.reply_to == set()
    window.people.item(0).setCheckState(Qt.CheckState.Checked)
    assert link.reply_to == {ALEX}
    window.people.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert link.reply_to == set()


def test_report_has_results_but_no_private_details(link):
    window = MainWindow(link, FakeStore(TOKEN))
    link.incoming.emit(Incoming(Kind.MESSAGE_REQUEST, ALEX, "Alex", "#secret-room", 5))
    link.reply_finished.emit(ReplyResult(Kind.MESSAGE_REQUEST, ALEX, False, "Discord refused."))
    report = window.report()
    assert "Message request received: Passed" in report
    assert "Replied to a message request: Failed" in report
    assert f"Mention received: {WAITING}" in report
    for private in ("Alex", str(ALEX), "secret-room", TOKEN):
        assert private not in report


@pytest.fixture
def login_site():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_login_window_picks_up_the_session_and_closes(app, wait_for, login_site):
    window = LoginWindow(origin=login_site)
    tokens, results = [], []
    window.logged_in.connect(tokens.append)
    window.finished.connect(results.append)
    window.open()
    wait_for(lambda: results, timeout_ms=30_000)
    assert tokens == [FAKE_TOKEN]
    app.processEvents()


def test_login_window_stays_on_its_site(app):
    window = LoginWindow(origin="http://127.0.0.1:9")
    tokens = []
    window.logged_in.connect(tokens.append)
    page = window._page
    assert not page.acceptNavigationRequest(QUrl("https://example.com/"), None, True)
    window.reject()
    assert tokens == []


def test_colours_follow_the_system_theme(app, link):
    window = MainWindow(link, FakeStore(TOKEN))
    original = app.palette()
    try:
        app.setPalette(QPalette(QColor("#f0f0f0")))
        app.processEvents()
        assert "#276749" in window._check_labels["login"].styleSheet()
        app.setPalette(QPalette(QColor("#202020")))
        app.processEvents()
        assert "#68d391" in window._check_labels["login"].styleSheet()
    finally:
        app.setPalette(original)


def test_closing_the_app_closes_an_open_login_window(app, link, login_site):
    window = MainWindow(link, FakeStore())
    window.show()
    login = LoginWindow(window, origin=login_site.replace("127.0.0.1", "localhost"))
    results = []
    login.finished.connect(results.append)
    login.open()
    window.close()
    assert results == [LoginWindow.DialogCode.Rejected.value]
