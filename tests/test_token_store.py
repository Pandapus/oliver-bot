import keyring
import pytest
from keyring.errors import KeyringError, PasswordDeleteError

from oliver import token_store


@pytest.fixture
def entries(monkeypatch):
    """A stand-in keyring, so tests never touch the real one."""
    saved = {}

    def delete(service, name):
        if (service, name) not in saved:
            raise PasswordDeleteError
        del saved[service, name]

    monkeypatch.setattr(keyring, "get_password", lambda service, name: saved.get((service, name)))
    monkeypatch.setattr(
        keyring, "set_password", lambda service, name, value: saved.update({(service, name): value})
    )
    monkeypatch.setattr(keyring, "delete_password", delete)
    return saved


def test_saves_loads_and_forgets(entries):
    assert token_store.load() is None
    token_store.save("token")
    assert token_store.load() == "token"
    token_store.forget()
    token_store.forget()
    assert token_store.load() is None


def test_removes_the_old_personal_login(entries):
    entries["oliver", "discord-session"] = "old"
    assert token_store.load() is None
    assert entries == {}


def test_locked_keyring(monkeypatch):
    def locked(*_args):
        raise KeyringError

    monkeypatch.setattr(keyring, "get_password", locked)
    with pytest.raises(token_store.StoreError):
        token_store.load()
