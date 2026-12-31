"""Keeps the bot token in the system keyring, and nowhere else."""

from __future__ import annotations

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

SERVICE = "oliver"
ENTRY = "discord-bot-token"
OLD_ENTRY = "discord-session"  # A personal account login saved by version 0.1.0.


class StoreError(Exception):
    """The system keyring could not be used."""


def load() -> str | None:
    try:
        if keyring.get_password(SERVICE, OLD_ENTRY):
            keyring.delete_password(SERVICE, OLD_ENTRY)
        return keyring.get_password(SERVICE, ENTRY)
    except KeyringError as error:
        raise StoreError from error


def save(token: str) -> None:
    try:
        keyring.set_password(SERVICE, ENTRY, token)
    except KeyringError as error:
        raise StoreError from error


def forget() -> None:
    try:
        keyring.delete_password(SERVICE, ENTRY)
    except PasswordDeleteError:
        pass  # Nothing was saved.
    except KeyringError as error:
        raise StoreError from error
