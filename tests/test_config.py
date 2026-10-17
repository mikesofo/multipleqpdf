"""Tests for dynamic question-cap and recommended-range helpers."""

from __future__ import annotations

import pytest

from pdf2anki.config import (
    max_questions_for_pages,
    recommended_range_for_pages,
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
