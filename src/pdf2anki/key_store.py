"""Optional storage of API keys in the operating system's keyring.

Keys are written only when the user clicks "Remember this key" and are read
back in later sessions. Nothing is ever written to a file by this module: a
keyring backend that stores secrets in plain files, or no keyring at all,
counts as unavailable. Key values are never logged.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

try:
    import keyring
    from keyring.errors import KeyringError, PasswordDeleteError
except ModuleNotFoundError:  # pragma: no cover - keyring is a core dependency
    keyring = None  # type: ignore[assignment]

    class KeyringError(Exception):  # type: ignore[no-redef]
        """Stand-in so the except clauses below still work."""

    class PasswordDeleteError(KeyringError):  # type: ignore[no-redef]
        """Stand-in so the except clauses below still work."""


logger = logging.getLogger("pdf2anki.key_store")

SERVICE = "pdf2anki"
ACCOUNTS: dict[str, str] = {
    "claude": "anthropic_api_key",
    "gemini": "gemini_api_key",
}
# Backends that mean "no usable keyring": the fail and null stubs, and the
# keyrings.alt file backends, which keep secrets in files.
_UNUSABLE_MODULE_PREFIXES: tuple[str, ...] = (
    "keyring.backends.fail",
    "keyring.backends.null",
    "keyrings.alt",
)


class KeyStoreError(RuntimeError):
    """Raised when a key cannot be saved; the message is safe to show."""


@dataclass(frozen=True)
class KeyringStatus:
    """Whether a usable system keyring exists, and its backend name."""

    available: bool
    backend: str


def _usable(backend: object) -> bool:
    """True unless the backend is a stub or a file-based backend."""
    module = type(backend).__module__
    if module.startswith(_UNUSABLE_MODULE_PREFIXES):
        return False
    if module.startswith("keyring.backends.chainer"):
        # A chain writes to its first backend, so that one must be usable.
        chained = list(getattr(backend, "backends", None) or [])
        return bool(chained) and _usable(chained[0])
    return True


def keyring_status() -> KeyringStatus:
    """Report whether keys can be remembered on this computer."""
    if keyring is None:
        return KeyringStatus(False, "keyring not installed")
    try:
        backend = keyring.get_keyring()
    except Exception as exc:  # backend discovery can fail on D-Bus errors
        logger.info("No usable keyring: %s", type(exc).__name__)
        return KeyringStatus(False, "unavailable")
    name = f"{type(backend).__module__}.{type(backend).__name__}"
    return KeyringStatus(_usable(backend), name)


def _account(provider: str) -> str:
    try:
        return ACCOUNTS[provider]
    except KeyError:
        raise ValueError(f"Unknown provider: {provider!r}") from None


def load_key(provider: str) -> str | None:
    """Return the saved key for ``provider``, or None if none is usable."""
    account = _account(provider)
    if not keyring_status().available:
        return None
    try:
        value = keyring.get_password(SERVICE, account)
    except Exception as exc:  # locked wallet, D-Bus error, user cancelled
        logger.info("Could not read the saved %s key: %s", provider, type(exc).__name__)
        return None
    return value.strip() if value and value.strip() else None


def load_all() -> dict[str, str | None]:
    """Return the saved key (or None) for every provider."""
    return {provider: load_key(provider) for provider in ACCOUNTS}


def save_key(provider: str, key: str) -> None:
    """Save ``key`` for ``provider``; raise KeyStoreError if that fails."""
    account = _account(provider)
    value = (key or "").strip()
    if not value:
        raise KeyStoreError("There is no key to remember.")
    status = keyring_status()
    if not status.available:
        raise KeyStoreError("No system keyring found, so the key can't be remembered.")
    try:
        keyring.set_password(SERVICE, account, value)
    except Exception as exc:
        logger.info("Could not save the %s key: %s", provider, type(exc).__name__)
        raise KeyStoreError(
            f"The system keyring refused the key ({type(exc).__name__})."
        ) from None


def forget_key(provider: str) -> bool:
    """Delete the saved key for ``provider``; return True if one was deleted."""
    account = _account(provider)
    if not keyring_status().available:
        return False
    try:
        keyring.delete_password(SERVICE, account)
    except PasswordDeleteError:
        return False
    except Exception as exc:
        logger.info("Could not delete the %s key: %s", provider, type(exc).__name__)
        return False
    return True


def mask(key: str | None) -> str:
    """Show only the last four characters of a key, for captions."""
    if not key:
        return ""
    return f"…{key[-4:]}" if len(key) > 8 else "…"
