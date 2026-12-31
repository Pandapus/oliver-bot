import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import discord
import pytest

from oliver.discord_link import (
    FIXED_REPLY,
    PERMISSIONS,
    DiscordLink,
    Kind,
    State,
    _Client,
    classify,
    clean_token,
)

ME, ALEX, SAM = 1, 2, 3
TOKEN = ".".join(("x" * 24, "y" * 6, "z" * 38))


class FakeChannel:
    def __init__(self, type_, error=None):
        self.type = type_
        self.name = "general"
        self.sent = []
        self.error = error

    @asynccontextmanager
    async def typing(self):
        yield

    async def send(self, text):
        if self.error:
            raise self.error
        self.sent.append(text)


def make_message(author=ALEX, channel=None, mentions=(), role_of=None, bot=False, webhook=None, type_=None):
    channel = channel or FakeChannel(discord.ChannelType.private)
    message = SimpleNamespace(
        author=SimpleNamespace(id=author, bot=bot, display_name=f"person {author}"),
        channel=channel,
        content="a private sentence",
        mentions=[SimpleNamespace(id=person) for person in mentions],
        role_mentions=[
            SimpleNamespace(tags=None),
            SimpleNamespace(tags=SimpleNamespace(bot_id=role_of)),
        ],
        type=type_ or discord.MessageType.default,
        webhook_id=webhook,
        replies=[],
    )

    async def reply(text):
        message.replies.append(text)

    message.reply = reply
    return message


def http_error(cls, status):
    response = SimpleNamespace(status=status, reason="refused", status_code=status)
    return cls(response, {"code": 50007, "message": "secret detail"})


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (make_message(), Kind.DM),
        (make_message(channel=FakeChannel(discord.ChannelType.text), mentions=[ME]), Kind.MENTION),
        (make_message(channel=FakeChannel(discord.ChannelType.public_thread), mentions=[ME]), Kind.MENTION),
        (make_message(channel=FakeChannel(discord.ChannelType.text), role_of=ME), Kind.ROLE_MENTION),
        (make_message(channel=FakeChannel(discord.ChannelType.text), role_of=SAM), None),
        (make_message(channel=FakeChannel(discord.ChannelType.text)), None),
        (make_message(channel=FakeChannel(discord.ChannelType.text), mentions=[SAM]), None),
        (make_message(author=ME), None),
        (make_message(bot=True), None),
        (make_message(webhook=99), None),
        (make_message(type_=discord.MessageType.call), None),
    ],
)
def test_classify(message, expected):
    assert classify(message, ME) is expected


def test_clean_token():
    assert clean_token(f'  "{TOKEN}"\n') == TOKEN
    for bad in ("", "undefined", "Bot " + TOKEN, "x" * 70, TOKEN + "\nx"):
        assert clean_token(bad) is None


def handle(link, *messages):
    async def run():
        for message in messages:
            await link.handle_message(message, ME)

    asyncio.run(run())


def test_only_ticked_people_get_a_reply(app):
    link = DiscordLink(typing_seconds=0)
    seen, replies = [], []
    link.incoming.connect(seen.append)
    link.reply_finished.connect(replies.append)
    link.set_reply_to({ALEX})
    alex, sam = make_message(ALEX), make_message(SAM)
    handle(link, alex, sam)
    assert [event.person_id for event in seen] == [ALEX, SAM]
    assert alex.channel.sent == [FIXED_REPLY]
    assert sam.channel.sent == []
    assert [reply.sent for reply in replies] == [True]
    assert "a private sentence" not in repr(seen)


def test_mentions_are_answered_as_discord_replies(app):
    link = DiscordLink(typing_seconds=0)
    link.set_reply_to({ALEX})
    message = make_message(channel=FakeChannel(discord.ChannelType.text), mentions=[ME])
    handle(link, message)
    assert message.replies == [FIXED_REPLY]
    assert message.channel.sent == []


def test_role_mentions_are_reported_but_not_answered(app):
    link = DiscordLink(typing_seconds=0)
    seen = []
    link.incoming.connect(seen.append)
    link.set_reply_to({ALEX})
    message = make_message(channel=FakeChannel(discord.ChannelType.text), role_of=ME)
    handle(link, message)
    assert seen[0].kind is Kind.ROLE_MENTION
    assert message.replies == message.channel.sent == []


def test_quick_messages_get_one_reply(app):
    link = DiscordLink(typing_seconds=0)
    link.set_reply_to({ALEX})
    first, second = make_message(), make_message()
    handle(link, first, second)
    assert len(first.channel.sent) + len(second.channel.sent) == 1


def test_refused_reply_is_reported_without_discords_text(app):
    link = DiscordLink(typing_seconds=0)
    replies = []
    link.reply_finished.connect(replies.append)
    link.set_reply_to({ALEX})
    channel = FakeChannel(
        discord.ChannelType.private, error=http_error(discord.Forbidden, 403)
    )
    handle(link, make_message(channel=channel))
    assert not replies[0].sent
    assert replies[0].kind is Kind.DM
    assert "50007" in replies[0].detail and "secret" not in replies[0].detail


class FakeClient:
    def __init__(self, link, error=None):
        self.link, self.error, self.closed = link, error, False

    async def start(self, token):
        assert token == TOKEN
        if self.error:
            raise self.error
        self.link.report_state(State.ONLINE)
        await asyncio.Event().wait()

    async def close(self):
        self.closed = True


def test_connects_and_stops(app, wait_for):
    clients, states = [], []
    link = DiscordLink(client_factory=lambda l: clients.append(FakeClient(l)) or clients[0])
    link.state_changed.connect(lambda state, _detail: states.append(state))
    link.start(TOKEN)
    wait_for(lambda: "online" in states)
    link.stop(wait_seconds=5)
    wait_for(lambda: "stopped" in states)
    assert not link.running
    assert clients[0].closed
    assert states == ["connecting", "online", "stopped"]


def test_can_connect_again_the_moment_it_stops(app, wait_for):
    link = DiscordLink(client_factory=FakeClient)
    states = []

    def on_state(state, _detail):
        states.append(state)
        if state == "stopped" and states.count("stopped") == 1:
            assert not link.running
            link.start(TOKEN)
        elif state == "online":
            link.stop()

    link.state_changed.connect(on_state)
    link.start(TOKEN)
    wait_for(lambda: states.count("stopped") == 2)
    assert states == ["connecting", "online", "stopped"] * 2


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (discord.LoginFailure("Improper token"), "rejected"),
        (discord.ConnectionClosed(SimpleNamespace(), shard_id=None, code=4004), "rejected"),
        (discord.ConnectionClosed(SimpleNamespace(), shard_id=None, code=4013), "error"),
        (OSError("no network"), "error"),
        (RuntimeError(TOKEN), "error"),
    ],
)
def test_problems_stop_once_and_never_show_the_token(app, wait_for, error, expected):
    starts, states = [], []

    def factory(link):
        starts.append(1)
        return FakeClient(link, error)

    link = DiscordLink(client_factory=factory)
    link.state_changed.connect(lambda state, detail: states.append((state, detail)))
    link.start(TOKEN)
    wait_for(lambda: states and states[-1][0] == expected)
    assert len(starts) == 1
    assert TOKEN not in repr(states)


def test_real_client_is_safe_by_default(app):
    """Create the real client, without connecting, and check what it may see and ping."""

    async def run():
        client = _Client(DiscordLink())
        await client.close()
        return client.intents, client.allowed_mentions

    intents, allowed = asyncio.run(run())
    needed = {"guilds", "guild_messages", "dm_messages"}
    assert {name for name, on in intents if on} - {"messages"} == needed
    assert (allowed.everyone, allowed.roles, allowed.users) == (False, False, False)


def test_invite_asks_for_nothing_beyond_chatting():
    view, send, read_history, send_in_threads = 1 << 10, 1 << 11, 1 << 16, 1 << 38
    assert PERMISSIONS.value == view | send | read_history | send_in_threads
