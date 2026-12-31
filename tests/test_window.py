import pytest
from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPalette

from oliver import token_store
from oliver.connection_test import FAILED, PASSED, WAITING, MainWindow, TokenDialog
from oliver.discord_link import Incoming, Kind, ReplyResult, Servers

TOKEN = ".".join(("x" * 24, "y" * 6, "z" * 38))
ALEX = 1234567890123456789  # As large as a real Discord ID.


class FakeLink(QObject):
    state_changed = Signal(str, str)
    servers_changed = Signal(object)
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
            raise token_store.StoreError
        self.token = token

    def forget(self):
        self.token = None


@pytest.fixture
def link(app):
    return FakeLink()


def test_first_run_asks_for_the_token(link):
    window = MainWindow(link, FakeStore())
    assert window.main_button.text() == "Add bot token…"
    assert not window.forget_button.isEnabled()


def test_saved_token_connects_with_one_click(link):
    window = MainWindow(link, FakeStore(TOKEN))
    assert window.main_button.text() == "Connect"
    window.main_button.click()
    assert link.started == [TOKEN]
    link.state_changed.emit("online", "")
    assert window.main_button.text() == "Stop"
    window.main_button.click()
    assert window.main_button.text() == "Connect"


def test_new_token_is_saved_and_connects(link):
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


def test_rejected_token_is_forgotten_and_not_retried(link):
    store = FakeStore(TOKEN)
    window = MainWindow(link, store)
    window.main_button.click()
    link.running = False
    link.state_changed.emit("rejected", "")
    assert store.token is None
    assert link.started == [TOKEN]
    assert window.main_button.text() == "Add bot token…"
    assert "Add a new one" in window.status.text()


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
    link.incoming.emit(Incoming(Kind.DM, ALEX, "Alex", "#secret-room", 5))
    link.reply_finished.emit(ReplyResult(Kind.DM, ALEX, False, "Discord refused."))
    report = window.report()
    assert "Direct message received: Passed" in report
    assert "Replied to a direct message: Failed" in report
    assert f"Mention received: {WAITING}" in report
    for private in ("Alex", str(ALEX), "secret-room", TOKEN):
        assert private not in report


def test_token_dialog_only_accepts_a_token(app):
    dialog = TokenDialog()
    dialog.field.setText("not a token")
    dialog._check()
    assert dialog.token is None and "not a bot token" in dialog.problem.text()
    dialog.field.setText(f" {TOKEN} ")
    dialog._check()
    assert dialog.token == TOKEN
    assert dialog.result() == TokenDialog.DialogCode.Accepted.value


def test_invite_is_available_once_connected(link):
    window = MainWindow(link, FakeStore(TOKEN))
    assert not window.invite_button.isEnabled()
    link.servers_changed.emit(Servers(0, "https://discord.com/oauth2/authorize?client_id=1"))
    assert window.invite_button.isEnabled()
    assert window._results["server"] == WAITING
    link.servers_changed.emit(Servers(1, "https://discord.com/oauth2/authorize?client_id=1"))
    assert window._results["server"] == PASSED


def test_role_mention_explains_the_mistake(link):
    window = MainWindow(link, FakeStore(TOKEN))
    link.incoming.emit(Incoming(Kind.ROLE_MENTION, ALEX, "Alex", "#general", 0))
    assert window._results["mention"] == WAITING
    assert window.people.count() == 0
    assert "role" in window.events.item(0, 1).text()


def test_colours_follow_the_system_theme(app, link):
    window = MainWindow(link, FakeStore(TOKEN))
    original = app.palette()
    try:
        app.setPalette(QPalette(QColor("#f0f0f0")))
        app.processEvents()
        assert "#276749" in window._check_labels["saved"].styleSheet()
        app.setPalette(QPalette(QColor("#202020")))
        app.processEvents()
        assert "#68d391" in window._check_labels["saved"].styleSheet()
    finally:
        app.setPalette(original)

