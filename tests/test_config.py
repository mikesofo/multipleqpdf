"""Tests for dynamic question-cap and recommended-range helpers."""

from __future__ import annotations

import pytest

from pdf2anki.config import (
    Settings,
    get_api_key,
    get_gemini_api_key,
    load_settings,
    max_questions_for_pages,
    recommended_range_for_pages,
    resolve_key,
    tier_for_pages,
)


@pytest.mark.parametrize(
    "pages,expected",
    [
        (1, 20),
        (25, 20),
        (26, 30),
        (50, 30),
        (51, 40),
        (100, 40),
        (101, 50),
        (600, 50),
        (2000, 50),
    ],
)
def test_max_questions_for_pages(pages: int, expected: int) -> None:
    assert max_questions_for_pages(pages) == expected


@pytest.mark.parametrize(
    "pages,default,maximum",
    [
        (1, 10, 20),
        (25, 10, 20),
        (26, 15, 30),
        (50, 15, 30),
        (51, 20, 40),
        (100, 20, 40),
        (101, 25, 50),
        (600, 25, 50),
    ],
)
def test_tier_for_pages(pages: int, default: int, maximum: int) -> None:
    assert tier_for_pages(pages) == (default, maximum)


@pytest.mark.parametrize(
    "pages,low,high",
    [
        (25, 5, 10),
        (50, 8, 15),
        (100, 10, 20),
        (200, 13, 25),
        (600, 13, 25),
    ],
)
def test_recommended_range_matches_tiers(
    pages: int, low: int, high: int
) -> None:
    assert recommended_range_for_pages(pages) == (low, high)


def test_recommended_range_zero_pages() -> None:
    assert recommended_range_for_pages(0) == (0, 0)


def test_settings_default_provider_is_claude() -> None:
    assert Settings().provider == "claude"
    assert load_settings().provider == "claude"


def test_get_gemini_api_key_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "from-gemini-env")
    monkeypatch.setenv("GOOGLE_API_KEY", "from-google-env")
    assert get_gemini_api_key("from-override") == "from-override"
    assert get_gemini_api_key(None) == "from-gemini-env"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert get_gemini_api_key(None) == "from-google-env"
    monkeypatch.delenv("GOOGLE_API_KEY")
    assert get_gemini_api_key(None) is None


def test_resolve_key_claude_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert resolve_key("claude", "typed-key", "saved-key") == ("typed-key", "typed")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
    assert resolve_key("claude", "typed-key", "saved-key") == ("typed-key", "typed")
    assert resolve_key("claude", None, "saved-key") == (
        "env-key",
        "env:ANTHROPIC_API_KEY",
    )
    assert resolve_key("claude", "  \t ", "saved-key") == (
        "env-key",
        "env:ANTHROPIC_API_KEY",
    )
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert resolve_key("claude", "", "saved-key") == ("saved-key", "saved")
    assert resolve_key("claude", "   ", "saved-key") == ("saved-key", "saved")
    assert resolve_key("claude", None, None) == (None, "none")
    assert get_api_key(None, "saved-key") == "saved-key"


def test_resolve_key_gemini_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert resolve_key("gemini", "typed-key", "saved-key") == ("typed-key", "typed")
    monkeypatch.setenv("GOOGLE_API_KEY", "google-env")
    assert resolve_key("gemini", "   ", "saved-key") == (
        "google-env",
        "env:GOOGLE_API_KEY",
    )
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-env")
    assert resolve_key("gemini", None, "saved-key") == (
        "gemini-env",
        "env:GEMINI_API_KEY",
    )
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.delenv("GOOGLE_API_KEY")
    assert resolve_key("gemini", "", "saved-key") == ("saved-key", "saved")
    assert resolve_key("gemini", " \n ", "saved-key") == ("saved-key", "saved")
    assert resolve_key("gemini", None, None) == (None, "none")
    assert get_gemini_api_key(None, "saved-key") == "saved-key"


def test_resolve_key_unknown_provider() -> None:
    with pytest.raises(ValueError):
        resolve_key("openai", None, None)
