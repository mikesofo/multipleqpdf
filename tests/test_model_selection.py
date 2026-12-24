"""Tests for Claude model-family selection and propagation."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from pdf2anki.anthropic_client import AnthropicClient, AnthropicError
from pdf2anki.config import (
    DEFAULT_GEMINI_MODEL_CHOICE,
    DEFAULT_MODEL_CHOICE,
    GEMINI_MODEL_CHOICES,
    MODEL_CHOICES,
    SUPPORTED_MODELS,
    Settings,
    gemini_model_id_for_choice,
    model_id_for_choice,
)
from pdf2anki.gemini_client import GeminiClient
from pdf2anki.schemas import CoveragePlan, MCQBatch


def test_default_choice_is_sonnet() -> None:
    assert DEFAULT_MODEL_CHOICE == "Sonnet"
    assert model_id_for_choice("Sonnet") == "claude-sonnet-5-5"


@pytest.mark.parametrize(
    "choice,model_id",
    [
        ("Haiku", "claude-haiku-5-5"),
        ("Sonnet", "claude-sonnet-5-5"),
        ("Opus", "claude-opus-5-5"),
        ("Fable", "claude-fable-5-1"),
    ],
)
def test_model_choice_mapping(choice: str, model_id: str) -> None:
    assert model_id_for_choice(choice) == model_id
    assert model_id in SUPPORTED_MODELS


def test_unknown_choice_falls_back_to_default() -> None:
    assert model_id_for_choice("Nonexistent") == "claude-sonnet-5-5"


def test_all_choices_have_descriptions() -> None:
    for _name, (model_id, desc) in MODEL_CHOICES.items():
        assert model_id.startswith("claude-")
        assert desc  # non-empty friendly description


def test_client_rejects_unsupported_model() -> None:
    with pytest.raises(AnthropicError):
        AnthropicClient(MagicMock(), "gpt-4o")


def test_selected_model_reaches_generate_call() -> None:
    captured: dict[str, Any] = {}
    sdk = MagicMock()

    class _Usage:
        cache_creation_input_tokens = 0
        cache_read_input_tokens = 0
        input_tokens = 10

    class _Msg:
        parsed_output = MCQBatch(questions=[])
        usage = _Usage()

    def _parse(**kwargs: Any) -> _Msg:
        captured.update(kwargs)
        return _Msg()

    sdk.beta.messages.parse.side_effect = _parse

    model_id = model_id_for_choice("Opus")
    client = AnthropicClient(sdk, model_id)
    client.generate_mcqs(
        file_id="f",
        topic="Alpha",
        count=1,
        learner_level="student",
        id_prefix="t0-",
    )
    assert captured["model"] == "claude-opus-5-5"


def test_selected_model_reaches_plan_call() -> None:
    captured: dict[str, Any] = {}
    sdk = MagicMock()

    class _Msg:
        parsed_output = CoveragePlan(
            title="T",
            subject="S",
            learner_level="student",
            question_count=1,
        )
        usage = None

    def _parse(**kwargs: Any) -> _Msg:
        captured.update(kwargs)
        return _Msg()

    sdk.beta.messages.parse.side_effect = _parse

    client = AnthropicClient(sdk, model_id_for_choice("Haiku"))
    client.plan_coverage("f", 1)
    assert captured["model"] == "claude-haiku-5-5"


def test_default_gemini_choice_is_neon() -> None:
    assert DEFAULT_GEMINI_MODEL_CHOICE == "Neon"
    assert gemini_model_id_for_choice("Neon") == "gemini-4-neon"


@pytest.mark.parametrize(
    "choice,model_id",
    [
        ("Carbon", "gemini-4-carbon"),
        ("Neon", "gemini-4-neon"),
        ("Hydrogen", "gemini-4-hydrogen"),
        ("Helium", "gemini-helium"),
        ("Flash-Lite", "gemini-3.5-flash-lite"),
    ],
)
def test_gemini_model_choice_mapping(choice: str, model_id: str) -> None:
    assert gemini_model_id_for_choice(choice) == model_id


def test_gemini_unknown_choice_falls_back_to_default_and_excludes_argon() -> None:
    assert gemini_model_id_for_choice("Nonexistent") == "gemini-4-neon"
    ids = [model_id for model_id, _ in GEMINI_MODEL_CHOICES.values()]
    assert "gemini-4-argon" not in ids
    for _name, (model_id, desc) in GEMINI_MODEL_CHOICES.items():
        assert model_id.startswith("gemini-")
        assert desc


def test_build_client_selects_provider_and_requires_chosen_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app as app_module

    fake_anthropic = MagicMock(spec=AnthropicClient)
    fake_gemini = MagicMock(spec=GeminiClient)

    anth_from_key = MagicMock(return_value=fake_anthropic)
    gem_from_key = MagicMock(return_value=fake_gemini)
    monkeypatch.setattr(AnthropicClient, "from_api_key", anth_from_key)
    monkeypatch.setattr(GeminiClient, "from_api_key", gem_from_key)

    # Claude selected with key -> AnthropicClient
    s_claude = Settings(
        provider="claude",
        anthropic_api_key="anth-key",
        gemini_api_key="gem-key",
        model="claude-sonnet-5-5",
    )
    assert app_module.build_client(s_claude) is fake_anthropic
    anth_from_key.assert_called_once_with("anth-key", "claude-sonnet-5-5")

    # Claude selected without Anthropic key (even with Gemini key) -> None
    s_claude_no_key = Settings(
        provider="claude",
        anthropic_api_key=None,
        gemini_api_key="gem-key",
        model="claude-sonnet-5-5",
    )
    assert app_module.build_client(s_claude_no_key) is None

    # Gemini selected with key -> GeminiClient
    s_gemini = Settings(
        provider="gemini",
        anthropic_api_key="anth-key",
        gemini_api_key="gem-key",
        model="gemini-4-neon",
    )
    assert app_module.build_client(s_gemini) is fake_gemini
    gem_from_key.assert_called_once_with("gem-key", "gemini-4-neon")

    # Gemini selected without Gemini key (even with Anthropic key) -> None
    s_gemini_no_key = Settings(
        provider="gemini",
        anthropic_api_key="anth-key",
        gemini_api_key=None,
        model="gemini-4-neon",
    )
    assert app_module.build_client(s_gemini_no_key) is None
