"""The only module that talks to Discord.

Discord runs on its own thread with its own asyncio loop, so the window stays
responsive. Everything is reported back through Qt signals. Message text and the
bot token are never logged or passed to the interface.
"""

from __future__ import annotations

import asyncio
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

import discord
from PySide6.QtCore import QObject, Signal

FIXED_REPLY = "Oliver connection test: I got your message. (Automatic reply)"
REPLY_COOLDOWN_SECONDS = 10
TOKEN_REJECTED_CODE = 4004

# What the bot asks for when added to a server. Nothing else is needed to chat.
PERMISSIONS = discord.Permissions(
    view_channel=True,
    send_messages=True,
    send_messages_in_threads=True,
    read_message_history=True,
)


class State(StrEnum):
    STOPPED = "stopped"
    CONNECTING = "connecting"
    ONLINE = "online"
    RECONNECTING = "reconnecting"
    REJECTED = "rejected"
    ERROR = "error"


class Kind(StrEnum):
    DM = "dm"
    MENTION = "mention"
    ROLE_MENTION = "role_mention"


@dataclass(frozen=True)
class Incoming:
    kind: Kind
    person_id: int
    person_name: str
    place: str
    text_length: int


@dataclass(frozen=True)
class Servers:
    count: int
    invite_url: str


@dataclass(frozen=True)
class ReplyResult:
    kind: Kind
    person_id: int
    sent: bool
    detail: str = ""


def clean_token(value: str) -> str | None:
    """Return a usable bot token, or None if the value cannot be one."""
    value = value.strip().strip("\"'")
    pattern = r"[A-Za-z0-9_\-]{18,}\.[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{25,}"
    return value if re.fullmatch(pattern, value) else None


def classify(message: discord.Message, own_id: int) -> Kind | None:
    """Decide whether a message is one Oliver should react to, and why."""
    if message.author.id == own_id or message.author.bot or message.webhook_id:
        return None
    if message.type not in (discord.MessageType.default, discord.MessageType.reply):
        return None
    channel = message.channel
    if channel.type is discord.ChannelType.private:
        return Kind.DM
    # `mentions` holds people only, so @everyone, @here and roles never match.
    if any(user.id == own_id for user in message.mentions):
        return Kind.MENTION
    # A bot often has a role with its own name, which is easy to pick by mistake.
    # Discord does not share the text of such a message, so it cannot be answered.
    if any(role.tags and role.tags.bot_id == own_id for role in message.role_mentions):
        return Kind.ROLE_MENTION
    return None


def describe_place(message: discord.Message) -> str:
    channel = message.channel
    if channel.type is discord.ChannelType.private:
        return "Direct message"
    return f"#{channel.name}"


def explain(error: BaseException) -> str:
    """Turn an error into a plain sentence that is safe to show and share."""
    if isinstance(error, discord.Forbidden):
        return f"Discord did not allow it. The bot may lack permission there (code {error.code})."
    if isinstance(error, discord.HTTPException):
        return f"Discord refused the request (HTTP {error.status}, code {error.code})."
    if isinstance(error, discord.ConnectionClosed):
        return f"Discord closed the connection (code {error.code})."
    if isinstance(error, (OSError, asyncio.TimeoutError)):
        return "Could not reach Discord. Check the internet connection."
    return f"Unexpected problem: {type(error).__name__}."


class _Client(discord.Client):
    def __init__(self, link: DiscordLink) -> None:
        # Only what is needed to see DMs and mentions. No special approval required.
        intents = discord.Intents(guilds=True, guild_messages=True, dm_messages=True)
        super().__init__(
            intents=intents,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, roles=False, users=False, replied_user=True
            ),
        )
        self._link = link

    def _report_servers(self) -> None:
        invite = discord.utils.oauth_url(
            self.application_id, permissions=PERMISSIONS, scopes=("bot",)
        )
        self._link.servers_changed.emit(Servers(len(self.guilds), invite))

    async def on_ready(self) -> None:
        self._link.report_state(State.ONLINE)
        self._report_servers()

    async def on_guild_join(self, _guild: discord.Guild) -> None:
        self._report_servers()

    async def on_guild_remove(self, _guild: discord.Guild) -> None:
        self._report_servers()

    async def on_resumed(self) -> None:
        self._link.report_state(State.ONLINE)

    async def on_disconnect(self) -> None:
        if not self.is_closed():
            self._link.report_state(State.RECONNECTING)

    async def on_message(self, message: discord.Message) -> None:
        if self.user is not None:
            await self._link.handle_message(message, self.user.id)


class DiscordLink(QObject):
    state_changed = Signal(str, str)
    servers_changed = Signal(object)
    incoming = Signal(object)
    reply_finished = Signal(object)

    def __init__(
        self,
        parent: QObject | None = None,
        client_factory: Callable[[DiscordLink], discord.Client] = _Client,
        typing_seconds: float = 1.0,
    ) -> None:
        super().__init__(parent)
        self._client_factory = client_factory
        self._typing_seconds = typing_seconds
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self._stopping = False
        self._active = False
        self._last_reply: dict[int, float] = {}
        # Replaced as a whole, never changed in place, so both threads can use it.
        self._reply_to: frozenset[int] = frozenset()

    @property
    def running(self) -> bool:
        return self._active

    def set_reply_to(self, person_ids: set[int]) -> None:
        self._reply_to = frozenset(person_ids)

    def start(self, token: str) -> None:
        if self.running:
            return
        self._stopping = False
        self._active = True
        self.report_state(State.CONNECTING)
        self._thread = threading.Thread(
            target=self._run_thread, args=(token,), name="discord", daemon=True
        )
        self._thread.start()

    def stop(self, wait_seconds: float = 0) -> None:
        self._stopping = True
        loop, task = self._loop, self._task
        if loop is not None and task is not None:
            try:
                loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass  # The loop finished on its own in the meantime.
        if wait_seconds and self._thread is not None:
            self._thread.join(wait_seconds)

    def report_state(self, state: State, detail: str = "") -> None:
        self.state_changed.emit(state.value, detail)

    def _run_thread(self, token: str) -> None:
        final, detail = asyncio.run(self._run(token))
        # Only report the end once everything is closed, so it can start again at once.
        self._active = False
        self.report_state(final, detail)

    async def _run(self, token: str) -> tuple[State, str]:
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.current_task()
        final, detail = State.STOPPED, ""
        client = None
        try:
            if not self._stopping:
                client = self._client_factory(self)
                await client.start(token)
        except asyncio.CancelledError:
            pass
        except discord.LoginFailure:
            final = State.REJECTED
        except discord.ConnectionClosed as error:
            rejected = error.code == TOKEN_REJECTED_CODE
            final = State.REJECTED if rejected else State.ERROR
            detail = "" if rejected else explain(error)
        except Exception as error:  # Shown to the owner instead of crashing.
            final, detail = State.ERROR, explain(error)
        finally:
            self._task = None
            if client is not None:
                try:
                    await asyncio.wait_for(client.close(), 5)
                except Exception:
                    pass  # Already disconnecting. Nothing useful to report.
            self._loop = None
        return final, detail

    async def handle_message(self, message: discord.Message, own_id: int) -> None:
        kind = classify(message, own_id)
        if kind is None:
            return
        person = message.author
        self.incoming.emit(
            Incoming(
                kind=kind,
                person_id=person.id,
                person_name=person.display_name,
                place=describe_place(message),
                text_length=len(message.content),
            )
        )
        if kind is Kind.ROLE_MENTION or person.id not in self._reply_to:
            return
        now = time.monotonic()
        if now - self._last_reply.get(person.id, float("-inf")) < REPLY_COOLDOWN_SECONDS:
            return
        self._last_reply[person.id] = now
        self.reply_finished.emit(await self._reply(message, kind))

    async def _reply(self, message: discord.Message, kind: Kind) -> ReplyResult:
        try:
            async with message.channel.typing():
                await asyncio.sleep(self._typing_seconds)
            if kind is Kind.MENTION:
                await message.reply(FIXED_REPLY)
            else:
                await message.channel.send(FIXED_REPLY)
        except Exception as error:
            return ReplyResult(kind, message.author.id, False, explain(error))
        return ReplyResult(kind, message.author.id, True)
