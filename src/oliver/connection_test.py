"""The connection test: does Oliver's account log in, receive and reply?"""

from __future__ import annotations

import argparse
import sys
from importlib.metadata import version

# Qt's web engine has to be imported before the application object is created.
from .login_window import LoginWindow

from PySide6.QtCore import QEvent, Qt, QTime
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import session_store, system_info
from .discord_link import DiscordLink, Incoming, Kind, ReplyResult, State, clean_token

STATE_TEXT = {
    State.STOPPED: "Not connected",
    State.CONNECTING: "Connecting to Discord…",
    State.ONLINE: "Connected to Discord",
    State.RECONNECTING: "Connection lost. Reconnecting…",
    State.REJECTED: "Discord ended this login. Log in again to continue.",
    State.ERROR: "Stopped because of a problem",
}
STATE_COLOUR = {
    State.CONNECTING: "amber",
    State.ONLINE: "green",
    State.RECONNECTING: "amber",
    State.REJECTED: "red",
    State.ERROR: "red",
}
# Readable on a light window, then on a dark one.
COLOURS = {
    "green": ("#276749", "#68d391"),
    "amber": ("#975a16", "#f6ad55"),
    "red": ("#c53030", "#fc8181"),
}
KIND_TEXT = {
    Kind.DM: "Direct message",
    Kind.MESSAGE_REQUEST: "Message request",
    Kind.MENTION: "Mention",
}
CHECKS = {
    "login": "Log in to Discord",
    "saved": "Login saved in the keyring",
    "online": "Connected",
    "dm": "Direct message received",
    "mention": "Mention received",
    "message_request": "Message request received",
    "dm_reply": "Replied to a direct message",
    "mention_reply": "Replied to a mention",
    "message_request_reply": "Replied to a message request",
}
WAITING, PASSED, FAILED = "Waiting", "Passed", "Failed"


class MainWindow(QWidget):
    def __init__(self, link: DiscordLink, store=session_store) -> None:
        self._ready = False
        super().__init__()
        self._link = link
        self._store = store
        self._token: str | None = None
        self._state = State.STOPPED
        self._detail = ""
        self._results = dict.fromkeys(CHECKS, WAITING)
        self._notes: list[str] = []
        self._build()
        link.state_changed.connect(self._on_state)
        link.incoming.connect(self._on_incoming)
        link.reply_finished.connect(self._on_reply)
        self._load_saved_login()
        self._refresh()
        self._ready = True

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.PaletteChange and self._ready:
            self._refresh()  # The system switched between light and dark.
        super().changeEvent(event)

    # Layout

    def _build(self) -> None:
        self.setWindowTitle("Oliver connection test")
        self.resize(860, 680)

        title = QLabel("Oliver connection test")
        font = QFont(title.font())
        font.setPointSizeF(font.pointSizeF() * 1.5)
        font.setWeight(QFont.Weight.DemiBold)
        title.setFont(font)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.main_button = QPushButton()
        self.main_button.setDefault(True)
        self.main_button.setMinimumSize(150, 36)
        self.main_button.clicked.connect(self._on_main_button)

        heading = QVBoxLayout()
        heading.addWidget(title)
        heading.addWidget(self.status)
        header = QHBoxLayout()
        header.addLayout(heading, 1)
        header.addWidget(self.main_button, 0, Qt.AlignmentFlag.AlignTop)

        checks = QGridLayout()
        checks.setHorizontalSpacing(24)
        checks.setVerticalSpacing(8)
        self._check_labels: dict[str, QLabel] = {}
        for index, (key, text) in enumerate(CHECKS.items()):
            row, column = index % 3, index // 3 * 2
            result = QLabel()
            self._check_labels[key] = result
            checks.addWidget(QLabel(text), row, column)
            checks.addWidget(result, row, column + 1)
            checks.setColumnStretch(column, 1)

        self.people = QListWidget()
        self.people.setAccessibleName("People who have written")
        self.people.itemChanged.connect(self._on_people_changed)
        hint = QLabel(
            "Tick a person to send them a fixed reply the next time they write. "
            "Nobody gets a reply otherwise."
        )
        hint.setWordWrap(True)

        self.events = QTableWidget(0, 4)
        self.events.setAccessibleName("Events")
        self.events.setHorizontalHeaderLabels(["Time", "What happened", "Person", "Where"])
        self.events.verticalHeader().hide()
        self.events.setShowGrid(False)
        self.events.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.events.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        columns = self.events.horizontalHeader()
        columns.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        columns.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        columns.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

        self.paste_button = QPushButton("Paste a session token…")
        self.paste_button.clicked.connect(self._paste_token)
        self.forget_button = QPushButton("Forget login")
        self.forget_button.clicked.connect(self._forget_login)
        report_button = QPushButton("Show report")
        report_button.clicked.connect(self._show_report)
        footer = QHBoxLayout()
        footer.addWidget(self.paste_button)
        footer.addWidget(self.forget_button)
        footer.addStretch(1)
        footer.addWidget(report_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addSpacing(8)
        layout.addWidget(self._section("Checks"))
        layout.addLayout(checks)
        layout.addSpacing(8)
        layout.addWidget(self._section("People who have written"))
        layout.addWidget(hint)
        layout.addWidget(self.people, 1)
        layout.addSpacing(8)
        layout.addWidget(self._section("Events"))
        layout.addWidget(self.events, 2)
        layout.addLayout(footer)

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text)
        font = QFont(label.font())
        font.setWeight(QFont.Weight.DemiBold)
        label.setFont(font)
        return label

    def _refresh(self) -> None:
        dark = QApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128
        # Qt draws checkbox outlines from the window colour, which vanishes when dark.
        palette = QPalette(QApplication.palette())
        if dark:
            palette.setColor(QPalette.ColorRole.Window, QColor("#b0b0b0"))
        self.people.setPalette(palette)

        detail = self._detail
        text = STATE_TEXT[self._state]
        if self._state is State.STOPPED and not self._token:
            text = "Log in to Oliver's Discord account to begin"
        self.status.setText(f"{text}. {detail}" if detail else text)
        colour = STATE_COLOUR.get(self._state)
        self.status.setStyleSheet(f"color: {COLOURS[colour][dark]}" if colour else "")
        busy = self._state in (State.CONNECTING, State.ONLINE, State.RECONNECTING)
        self.main_button.setText("Stop" if busy else "Connect" if self._token else "Log in to Discord")
        self.main_button.setEnabled(True)
        self.paste_button.setEnabled(not busy)
        self.forget_button.setEnabled(bool(self._token) and not busy)
        for key, label in self._check_labels.items():
            result = self._results[key]
            label.setText(result)
            colour = {PASSED: "green", FAILED: "red"}.get(result)
            style = f"color: {COLOURS[colour][dark]}; font-weight: 600" if colour else ""
            label.setStyleSheet(style)

    # Login

    def _load_saved_login(self) -> None:
        try:
            self._token = self._store.load()
        except session_store.StoreError:
            self._note("The system keyring could not be opened")
        if self._token:
            self._results["login"] = self._results["saved"] = PASSED

    def _use_token(self, token: str) -> None:
        self._token = token
        self._results["login"] = PASSED
        try:
            self._store.save(token)
            self._results["saved"] = PASSED
        except session_store.StoreError:
            self._results["saved"] = FAILED
            self._note("The keyring refused to save the login. It is kept until you close the app")
        self._link.start(token)

    def _on_main_button(self) -> None:
        if self._link.running:
            self.main_button.setEnabled(False)
            self._link.stop()
        elif self._token:
            self._link.start(self._token)
        else:
            window = LoginWindow(self)
            window.logged_in.connect(self._use_token)
            window.open()

    def _paste_token(self) -> None:
        text, accepted = QInputDialog.getText(
            self,
            "Paste a session token",
            "Only needed if the login window does not work.\n"
            "The token gives full access to the account, so never share it.",
            QLineEdit.EchoMode.Password,
        )
        if not accepted:
            return
        token = clean_token(text)
        if token:
            self._use_token(token)
        else:
            QMessageBox.warning(self, "Not a session token", "That does not look like a session token.")

    def _forget_login(self) -> None:
        self._token = None
        self._results["login"] = self._results["saved"] = WAITING
        try:
            self._store.forget()
        except session_store.StoreError:
            self._note("The keyring refused to remove the login")
        self._refresh()

    # Events from Discord

    def _on_state(self, state: str, detail: str) -> None:
        self._state = State(state)
        self._detail = detail
        if self._state is State.ONLINE:
            self._results["online"] = PASSED
        elif self._state in (State.REJECTED, State.ERROR):
            self._note(STATE_TEXT[self._state] + (f": {detail}" if detail else ""))
            if self._results["online"] == WAITING:
                self._results["online"] = FAILED
        if self._state is State.REJECTED:
            self._forget_login()
        self._refresh()

    def _on_incoming(self, event: Incoming) -> None:
        self._results[event.kind.value] = PASSED
        text = f"{KIND_TEXT[event.kind]} received"
        if event.text_length == 0:
            text += " (no text)"
        self._add_event(text, event.person_name, event.place)
        self._note(text)
        self._add_person(event)
        self._refresh()

    def _on_reply(self, reply: ReplyResult) -> None:
        self._results[f"{reply.kind.value}_reply"] = PASSED if reply.sent else FAILED
        text = "Reply sent" if reply.sent else f"Reply failed. {reply.detail}"
        self._add_event(text, self._person_name(reply.person_id), "")
        self._note(f"{KIND_TEXT[reply.kind]}: {text}")
        self._refresh()

    def _find_person(self, person_id: int) -> QListWidgetItem | None:
        for row in range(self.people.count()):
            if self.people.item(row).data(Qt.ItemDataRole.UserRole) == str(person_id):
                return self.people.item(row)
        return None

    def _person_name(self, person_id: int) -> str:
        item = self._find_person(person_id)
        return item.text() if item else ""

    def _add_person(self, event: Incoming) -> None:
        if self._find_person(event.person_id):
            return
        item = QListWidgetItem(event.person_name)
        # Discord IDs are too large for Qt's integers, so they are kept as text.
        item.setData(Qt.ItemDataRole.UserRole, str(event.person_id))
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Unchecked)
        self.people.addItem(item)

    def _on_people_changed(self) -> None:
        items = (self.people.item(row) for row in range(self.people.count()))
        self._link.set_reply_to(
            {
                int(item.data(Qt.ItemDataRole.UserRole))
                for item in items
                if item.checkState() is Qt.CheckState.Checked
            }
        )

    def _add_event(self, *cells: str) -> None:
        self.events.insertRow(0)
        for column, text in enumerate((QTime.currentTime().toString("HH:mm:ss"), *cells)):
            self.events.setItem(0, column, QTableWidgetItem(text))

    # Report

    def _note(self, text: str) -> None:
        self._notes.append(f"{QTime.currentTime().toString('HH:mm:ss')}  {text}")

    def report(self) -> str:
        """Everything needed to judge the test, without names, messages or the login."""
        lines = [f"Oliver connection test {version('oliver')}", ""]
        lines += [f"{name}: {value}" for name, value in system_info.collect().items()]
        lines += ["", *(f"{text}: {self._results[key]}" for key, text in CHECKS.items())]
        lines += ["", *(self._notes[-40:] or ["No events yet"])]
        return "\n".join(lines)

    def _show_report(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Report")
        dialog.resize(620, 520)
        text = QPlainTextEdit(self.report())
        text.setReadOnly(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        copy = buttons.addButton("Copy", QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(lambda: QApplication.clipboard().setText(text.toPlainText()))
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Contains no names, messages or login details."))
        layout.addWidget(text)
        layout.addWidget(buttons)
        dialog.exec()
        dialog.deleteLater()

    def closeEvent(self, event) -> None:
        for window in self.findChildren(LoginWindow):
            window.reject()
        self._link.stop(wait_seconds=6)
        super().closeEvent(event)


def main() -> int:
    parser = argparse.ArgumentParser(prog="oliver-connection-test")
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="check that the installation is complete, without contacting Discord",
    )
    options = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("oliver-connection-test")
    app.setApplicationDisplayName("Oliver connection test")
    app.setDesktopFileName("oliver-connection-test")
    app.setStyle("Fusion")
    if options.self_check:
        from .self_check import run

        return run(app)
    if sys.platform != "linux":
        # Oliver's account must never be used on the development PC.
        QMessageBox.information(None, "Oliver", "The connection test only runs on the Ubuntu PC.")
        return 1
    window = MainWindow(DiscordLink())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
