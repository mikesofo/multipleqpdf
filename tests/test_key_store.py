"""Tests for remembering API keys in the system keyring (in memory only)."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.backends import fail
from keyring.errors import PasswordDeleteError, PasswordSetError

from pdf2anki import key_store


class MemoryKeyring(KeyringBackend):
    """In-memory keyring so tests never touch the real system keyring."""

    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.store[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self.store:
            raise PasswordDeleteError("not found")
        del self.store[(service, username)]


class RefusingKeyring(MemoryKeyring):
    def set_password(self, service: str, username: str, password: str) -> None:
        raise PasswordSetError("locked")


@pytest.fixture
def memory() -> Iterator[MemoryKeyring]:
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    try:
        yield backend
    finally:
        keyring.set_keyring(previous)


@pytest.fixture
def no_keyring() -> Iterator[None]:
    previous = keyring.get_keyring()
    keyring.set_keyring(fail.Keyring())
    try:
        yield
    finally:
        keyring.set_keyring(previous)


def test_round_trip(memory: MemoryKeyring) -> None:
    assert key_store.keyring_status().available
    assert key_store.load_key("claude") is None
    key_store.save_key("claude", "  sk-ant-test-1234567890abcd  ")
    assert memory.store[("pdf2anki", "anthropic_api_key")] == "sk-ant-test-1234567890abcd"
    assert key_store.load_key("claude") == "sk-ant-test-1234567890abcd"
    assert key_store.load_all() == {"claude": "sk-ant-test-1234567890abcd", "gemini": None}
    assert key_store.forget_key("claude") is True
    assert key_store.load_key("claude") is None
    assert key_store.forget_key("claude") is False


def test_providers_are_separate(memory: MemoryKeyring) -> None:
    key_store.save_key("gemini", "AIza-test-gemini-key-000000")
    assert key_store.load_key("gemini") == "AIza-test-gemini-key-000000"
    assert key_store.load_key("claude") is None


def test_empty_key_is_refused(memory: MemoryKeyring) -> None:
    with pytest.raises(key_store.KeyStoreError):
        key_store.save_key("claude", "   ")
    assert memory.store == {}


def test_unknown_provider() -> None:
    with pytest.raises(ValueError):
        key_store.load_key("openai")


def test_no_keyring(no_keyring: None) -> None:
    status = key_store.keyring_status()
    assert not status.available
    assert status.backend == "keyring.backends.fail.Keyring"
    assert key_store.load_key("claude") is None
    assert key_store.forget_key("claude") is False
    with pytest.raises(key_store.KeyStoreError, match="No system keyring"):
        key_store.save_key("claude", "sk-ant-test-1234567890abcd")


def test_refused_save_raises_without_the_key(caplog: pytest.LogCaptureFixture) -> None:
    previous = keyring.get_keyring()
    keyring.set_keyring(RefusingKeyring())
    try:
        with caplog.at_level(logging.DEBUG), pytest.raises(key_store.KeyStoreError) as err:
            key_store.save_key("gemini", "AIza-secret-value-123456789")
    finally:
        keyring.set_keyring(previous)
    assert "AIza-secret-value-123456789" not in str(err.value)
    assert "AIza-secret-value-123456789" not in caplog.text


def test_file_backends_count_as_unavailable() -> None:
    class FileKeyring(MemoryKeyring):
        pass

    FileKeyring.__module__ = "keyrings.alt.file"
    previous = keyring.get_keyring()
    keyring.set_keyring(FileKeyring())
    try:
        assert not key_store.keyring_status().available
    finally:
        keyring.set_keyring(previous)


def test_mask() -> None:
    assert key_store.mask("sk-ant-test-1234567890abcd") == "…abcd"
    assert key_store.mask("short") == "…"
    assert key_store.mask(None) == ""
