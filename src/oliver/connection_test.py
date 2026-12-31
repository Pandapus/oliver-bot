"""The connection test: does Oliver's bot connect, receive and reply?"""

from __future__ import annotations

import argparse
import sys
from importlib.metadata import version

from PySide6.QtCore import QEvent, Qt, QTime, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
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

from . import system_info, token_store
from .discord_link import (
    DiscordLink,
    Incoming,
    Kind,
    ReplyResult,
    Servers,
    State,
    clean_token,
)

STATE_TEXT = {
    State.STOPPED: "Not connected",
    State.CONNECTING: "Connecting to Discord…",
    State.ONLINE: "Connected to Discord",
    State.RECONNECTING: "Connection lost. Reconnecting…",
    State.REJECTED: "Discord did not accept the bot token. Add a new one to continue",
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
    Kind.MENTION: "Mention",
}
CHECKS = {
    "saved": "Bot token saved in the keyring",
    "online": "Connected to Discord",
    "server": "Added to a server",
    "dm": "Direct message received",
    "mention": "Mention received",
    "dm_reply": "Replied to a direct message",
    "mention_reply": "Replied to a mention",
}
CHECK_ROWS = 4
PORTAL_URL = "https://discord.com/developers/applications"
WAITING, PASSED, FAILED = "Waiting", "Passed", "Failed"


class TokenDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add the bot token")
        self.token: str | None = None
        steps = QLabel(
            f'<ol style="margin-left: -20px"><li>Open the <a href="{PORTAL_URL}">Discord Developer Portal</a> '
            "and choose <b>New Application</b>.</li>"
            "<li>Under <b>Bot</b>, choose <b>Reset Token</b> and copy the token.</li>"
            "<li>Paste it below.</li></ol>"
        )
        steps.setOpenExternalLinks(True)
        steps.setWordWrap(True)
        self.field = QLineEdit()
        self.field.setAccessibleName("Bot token")
        self.field.setPlaceholderText("Bot token")
        self.field.setEchoMode(QLineEdit.EchoMode.Password)
        self.problem = QLabel("Anyone with this token controls the bot, so never share it.")
        self.problem.setWordWrap(True)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save
        )
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        for widget in (steps, self.field, self.problem, buttons):
            layout.addWidget(widget)
        self.setMinimumWidth(460)
        self.field.setFocus()

    def _check(self) -> None:
        self.token = clean_token(self.field.text())
        if self.token:
            self.accept()
        else:
            self.problem.setText(
                "That is not a bot token. It has three parts separated by dots, and comes "
                "from the Bot page, not the General Information page."
            )


class MainWindow(QWidget):
    def __init__(self, link: DiscordLink, store=token_store) -> None:
        self._ready = False
        super().__init__()
        self._link = link
        self._store = store
        self._token: str | None = None
        self._invite_url: str | None = None
        self._state = State.STOPPED
        self._detail = ""
        self._results = dict.fromkeys(CHECKS, WAITING)
        self._notes: list[str] = []
        self._build()
        link.state_changed.connect(self._on_state)
        link.servers_changed.connect(self._on_servers)
        link.incoming.connect(self._on_incoming)
        link.reply_finished.connect(self._on_reply)
        if store:
            self._load_saved_token()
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
            row, column = index % CHECK_ROWS, index // CHECK_ROWS * 2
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

        self.invite_button = QPushButton("Add to a server…")
        self.invite_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(self._invite_url))
        )
        self.forget_button = QPushButton("Forget token")
        self.forget_button.clicked.connect(self._forget_token)
        report_button = QPushButton("Show report")
        report_button.clicked.connect(self._show_report)
        footer = QHBoxLayout()
        footer.addWidget(self.invite_button)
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
            text = "Add the bot token to begin"
        self.status.setText(f"{text}. {detail}" if detail else text)
        colour = STATE_COLOUR.get(self._state)
        self.status.setStyleSheet(f"color: {COLOURS[colour][dark]}" if colour else "")
        busy = self._state in (State.CONNECTING, State.ONLINE, State.RECONNECTING)
        self.main_button.setText("Stop" if busy else "Connect" if self._token else "Add bot token…")
        self.main_button.setEnabled(True)
        self.invite_button.setEnabled(bool(self._invite_url))
        self.forget_button.setEnabled(bool(self._token) and not busy)
        for key, label in self._check_labels.items():
            result = self._results[key]
            label.setText(result)
            colour = {PASSED: "green", FAILED: "red"}.get(result)
            style = f"color: {COLOURS[colour][dark]}; font-weight: 600" if colour else ""
            label.setStyleSheet(style)

    # Token

    def _load_saved_token(self) -> None:
        try:
            self._token = self._store.load()
        except token_store.StoreError:
            self._note("The system keyring could not be opened")
        if self._token:
            self._results["saved"] = PASSED

    def _use_token(self, token: str) -> None:
        self._token = token
        try:
            self._store.save(token)
            self._results["saved"] = PASSED
        except token_store.StoreError:
            self._results["saved"] = FAILED
            self._note("The keyring refused to save the token. It is kept until you close the app")
        self._link.start(token)

    def _on_main_button(self) -> None:
        if self._link.running:
            self.main_button.setEnabled(False)
            self._link.stop()
        elif self._token:
            self._link.start(self._token)
        else:
            dialog = TokenDialog(self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._use_token(dialog.token)
            dialog.deleteLater()

    def _forget_token(self) -> None:
        self._token = None
        self._invite_url = None
        self._results["saved"] = WAITING
        try:
            self._store.forget()
        except token_store.StoreError:
            self._note("The keyring refused to remove the token")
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
            self._forget_token()
        self._refresh()

    def _on_servers(self, servers: Servers) -> None:
        self._invite_url = servers.invite_url
        self._results["server"] = PASSED if servers.count else WAITING
        self._note(f"In {servers.count} server{'' if servers.count == 1 else 's'}")
        self._refresh()

    def _on_incoming(self, event: Incoming) -> None:
        if event.kind is Kind.ROLE_MENTION:
            text = "Mentioned the bot's role. Pick the bot itself from the list instead"
            self._add_event(text, event.person_name, event.place)
            self._note(text)
            return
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
        """Everything needed to judge the test, without names, messages or the token."""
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
        layout.addWidget(QLabel("Contains no names, messages or token."))
        layout.addWidget(text)
        layout.addWidget(buttons)
        dialog.exec()
        dialog.deleteLater()

    def closeEvent(self, event) -> None:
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
        window = MainWindow(DiscordLink(), store=None)
        window.show()
        app.processEvents()
        print("Window:", "ok" if window.isVisible() else "FAILED")
        return 0 if window.isVisible() else 1
    if sys.platform != "linux":
        # Oliver only ever runs on the Ubuntu PC, never on the development PC.
        QMessageBox.information(None, "Oliver", "The connection test only runs on the Ubuntu PC.")
        return 1
    window = MainWindow(DiscordLink())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
