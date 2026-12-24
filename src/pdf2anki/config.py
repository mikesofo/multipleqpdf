"""Application configuration and runtime limits."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Literal

try:
    from dotenv import load_dotenv

    load_dotenv()
except ModuleNotFoundError:  # pragma: no cover - dotenv optional at runtime
    pass

# Anthropic PDF limits (see spec.md).
MAX_PDF_BYTES: int = 32 * 1024 * 1024  # 32 MB per request
MAX_PDF_PAGES: int = 600

# Absolute hard ceiling on generated questions to avoid runaway cost/output.
# The effective per-upload cap is computed dynamically from selected pages.
MAX_QUESTIONS: int = 300

# (max_selected_pages_inclusive, default_questions, max_questions) tiers.
_TIER_TABLE: tuple[tuple[int, int, int], ...] = (
    (25, 10, 20),
    (50, 15, 30),
    (100, 20, 40),
)
# Tier applied when selected_pages exceeds the largest threshold above.
_TIER_ABOVE: tuple[int, int] = (25, 50)


def tier_for_pages(selected_pages: int) -> tuple[int, int]:
    """Return (default_questions, max_questions) for a selected page count."""
    pages = max(0, selected_pages)
    for threshold, default_q, max_q in _TIER_TABLE:
        if pages <= threshold:
            return (default_q, max_q)
    return _TIER_ABOVE


def max_questions_for_pages(selected_pages: int) -> int:
    """Return the dynamic maximum question count for a selected page count."""
    return tier_for_pages(selected_pages)[1]


def recommended_range_for_pages(selected_pages: int) -> tuple[int, int]:
    """Return a (low, high) recommended question range for a page count.

    ``high`` is the tier default; ``low`` is ``ceil(default / 2)``.
    """
    pages = max(0, selected_pages)
    if pages == 0:
        return (0, 0)
    default_q, _ = tier_for_pages(pages)
    low = math.ceil(default_q / 2)
    return (low, default_q)


# Questions generated per MCQ batch when the plan requires many questions.
QUESTIONS_PER_BATCH: int = 10

ACCEPTED_MIME_TYPE: str = "application/pdf"

# Friendly model-family names mapped to (API model id, short description).
MODEL_CHOICES: dict[str, tuple[str, str]] = {
    "Haiku": ("claude-haiku-5-5", "fastest / cheapest"),
    "Sonnet": ("claude-sonnet-5-5", "balanced default"),
    "Opus": ("claude-opus-5-5", "stronger reasoning"),
    "Fable": ("claude-fable-5-1", "premium top tier"),
}

DEFAULT_MODEL_CHOICE: str = "Sonnet"


def model_id_for_choice(choice: str) -> str:
    """Map a friendly model-family name to its Claude API model id.

    Falls back to the default (Sonnet) choice for unknown names.
    """
    entry = MODEL_CHOICES.get(choice) or MODEL_CHOICES[DEFAULT_MODEL_CHOICE]
    return entry[0]


GEMINI_MODEL_CHOICES: dict[str, tuple[str, str]] = {
    "Carbon": ("gemini-4-carbon", "strongest reasoning"),
    "Neon": ("gemini-4-neon", "balanced default"),
    "Hydrogen": ("gemini-4-hydrogen", "fast and efficient"),
    "Helium": ("gemini-helium", "fast, high volume"),
    "Flash-Lite": ("gemini-3.5-flash-lite", "cheapest"),
}

DEFAULT_GEMINI_MODEL_CHOICE: str = "Neon"


def gemini_model_id_for_choice(choice: str) -> str:
    """Map a friendly model-family name to its Gemini API model id.

    Falls back to the default (Neon) choice for unknown names.
    """
    entry = (
        GEMINI_MODEL_CHOICES.get(choice)
        or GEMINI_MODEL_CHOICES[DEFAULT_GEMINI_MODEL_CHOICE]
    )
    return entry[0]


SUPPORTED_MODELS: tuple[str, ...] = (
    "claude-haiku-5-5",
    "claude-sonnet-5-5",
    "claude-opus-5-5",
    "claude-fable-5-1",
    "claude-opus-4-8",
    "claude-sonnet-4-20250514",
    "claude-3-7-sonnet-20250219",
    "claude-3-5-sonnet-20241022",
    "claude-3-5-haiku-20241022",
)


@dataclass(frozen=True)
class Settings:
    """Runtime settings resolved from the environment."""

    anthropic_api_key: str | None = None
    model: str = "claude-sonnet-5-5"
    max_pdf_bytes: int = MAX_PDF_BYTES
    max_pdf_pages: int = MAX_PDF_PAGES
    max_questions: int = MAX_QUESTIONS
    provider: Literal["claude", "gemini"] = "claude"
    gemini_api_key: str | None = None


_ENV_KEY_NAMES: dict[str, tuple[str, ...]] = {
    "claude": ("ANTHROPIC_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
}


def resolve_key(
    provider: str,
    typed: str | None,
    saved: str | None,
) -> tuple[str | None, str]:
    """Resolve a key from the first of: typed field, environment, saved key.

    Returns the key and its source: "typed", "env:<NAME>", "saved" or "none".
    """
    try:
        env_names = _ENV_KEY_NAMES[provider]
    except KeyError:
        raise ValueError(f"Unknown provider: {provider!r}") from None
    if typed and typed.strip():
        return typed, "typed"
    for name in env_names:
        value = os.environ.get(name)
        if value and value.strip():
            return value, f"env:{name}"
    if saved and saved.strip():
        return saved, "saved"
    return None, "none"


def get_api_key(
    override: str | None = None, saved: str | None = None
) -> str | None:
    """Return the Anthropic API key from an override, environment or saved key."""
    return resolve_key("claude", override, saved)[0]


def get_gemini_api_key(
    override: str | None = None, saved: str | None = None
) -> str | None:
    """Return the Gemini API key from an override, environment or saved key."""
    return resolve_key("gemini", override, saved)[0]


def load_settings(
    api_key_override: str | None = None,
    *,
    provider: Literal["claude", "gemini"] = "claude",
    gemini_api_key_override: str | None = None,
    anthropic_saved_key: str | None = None,
    gemini_saved_key: str | None = None,
) -> Settings:
    """Build a Settings object, preferring explicit overrides for the keys."""
    default_model = (
        GEMINI_MODEL_CHOICES[DEFAULT_GEMINI_MODEL_CHOICE][0]
        if provider == "gemini"
        else MODEL_CHOICES[DEFAULT_MODEL_CHOICE][0]
    )
    return Settings(
        anthropic_api_key=get_api_key(api_key_override, anthropic_saved_key),
        model=default_model,
        provider=provider,
        gemini_api_key=get_gemini_api_key(gemini_api_key_override, gemini_saved_key),
    )
