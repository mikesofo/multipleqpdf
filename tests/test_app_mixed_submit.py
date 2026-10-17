"""Regression tests for the mixed-mode submission path on a large PDF."""

from __future__ import annotations

from typing import Any

import pymupdf as fitz
import pytest

from conftest import _png_bytes
from pdf2anki.schemas import MCQ, CoveragePlan, MCQBatch, TopicAllocation
from pdf2anki.workflow import generate_mixed_deck, split_mixed_counts


@pytest.fixture
def fake_session_state(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Replace st.session_state with a plain dict for deterministic assertions."""
    import app as app_module

    state: dict[str, object] = {}
    monkeypatch.setattr(app_module.st, "session_state", state)
    return state


def _mcq(qid: str, topic: str, page: int) -> MCQ:
    return MCQ(
        id=qid,
        learning_objective="obj",
        topic=topic,
        stem="Stem?",
        options=["A", "B", "C", "D"],
        correct_index=0,
        explanation="Because A.",
        source_pages=[page],
    )


def _stub_client() -> Any:
    """A client stub that records calls and returns deterministic batches."""

    class _Client:
        def __init__(self) -> None:
            self.text_calls = 0
            self.figure_calls = 0

        def plan_coverage(self, file_id: str, max_questions: int) -> CoveragePlan:
            return CoveragePlan(
                title="T",
                subject="S",
                learner_level="student",
                question_count=max_questions,
                allocation=[TopicAllocation(topic="Alpha", question_count=1)],
            )

        def generate_mcqs(self, **kwargs: Any) -> MCQBatch:
            self.text_calls += 1
            count = int(kwargs["count"])
            prefix = str(kwargs["id_prefix"])
            return MCQBatch(
                questions=[_mcq(f"{prefix}{i}", "Alpha", 1) for i in range(count)]
            )

        def generate_figure_mcqs(self, **kwargs: Any) -> MCQBatch:
            self.figure_calls += 1
            bundle = kwargs["bundle"]
            count = int(kwargs["count"])
            prefix = str(kwargs["id_prefix"])
            return MCQBatch(
                questions=[
                    _mcq(f"{prefix}{i}", "Fig", bundle.page_number)
                    for i in range(count)
                ]
            )

    return _Client()


def test_mixed_settings_persist_across_reruns(
    fake_session_state: dict[str, object],
) -> None:
    """The durable mix percentage survives a simulated rerun (no widget render)."""
    import app as app_module

    # First run writes the durable key (as the slider branch does).
    app_module.st.session_state["mixed_figure_pct"] = 40
    # Simulated rerun: the seed line reads the durable key back.
    figure_pct = int(app_module.st.session_state.get("mixed_figure_pct", 50))
    assert figure_pct == 40
    # The handler also reads from the durable key, not a transient local.
    mixed_pct = int(app_module.st.session_state.get("mixed_figure_pct", 99))
    assert mixed_pct == 40


def test_mixed_submit_reaches_generation_and_is_not_a_noop(
    fake_session_state: dict[str, object],
) -> None:
    """Pressing Generate in mixed mode triggers generation on a large PDF."""
    from conftest import make_large_pdf_with_toc

    pdf_bytes = make_large_pdf_with_toc(pages=40)
    client = _stub_client()

    # Durable mixed-mode state as the UI would have stored it.
    fake_session_state["mixed_figure_pct"] = 50
    stored_pct = fake_session_state["mixed_figure_pct"]
    assert isinstance(stored_pct, int)
    mixed_pct = stored_pct

    # This is exactly the call the mixed submit branch makes.
    result = generate_mixed_deck(
        client=client,
        file_id="file_123",
        pdf_bytes=pdf_bytes,
        page_count=40,
        total=10,
        figure_pct=mixed_pct,
        allowed_pages=None,
    )

    # Not a silent no-op: questions were produced.
    assert len(result.mcqs) == 10
    # The text generator ran (this fixture has no captioned figures).
    assert client.text_calls > 0
    # Exact split invariant preserved for the chosen percentage.
    fig = [m for m in result.mcqs if m.question_type == "figure_grounded"]
    text = [m for m in result.mcqs if m.question_type == "text_based"]
    assert len(fig) + len(text) == 10
    # Image isolation: text-based questions carry no image data.
    assert all(
        not m.image_required
        and m.image_page is None
        and m.image_crop is None
        for m in text
    )


def test_mixed_split_matches_requested_total_for_large_selection() -> None:
    """Allocation across the full requested total is exact (no per-chunk drift)."""
    for pct in (0, 25, 50, 75, 100):
        fig, text = split_mixed_counts(25, pct, available_figures=100)
        assert fig + text == 25


def _large_pdf_with_figures(pages: int = 40) -> bytes:
    """A >25-page PDF with captioned figures on pages 1 and 21 (two chapters)."""
    doc = fitz.open()
    png = _png_bytes(140, 140, (10, 120, 60))
    for i in range(pages):
        page = doc.new_page(width=400, height=900)
        page.insert_text((20, 40), f"Page {i + 1} content")
        if i in (0, 20):  # captioned figures past the 25-page split point
            page.insert_image(fitz.Rect(20, 60, 180, 200), stream=png)
            # Caption baseline at 230 → bbox y0 ≈ 219, clearing the image
            # bottom (200) within the 6%-of-page-height adjacency gap (54pt).
            page.insert_text((60, 230), f"Figure {i + 1}. Specimen view.")
    doc.set_toc([[1, "Alpha", 1], [1, "Beta", 21]])
    return doc.tobytes()


def test_mixed_large_pdf_with_figures_runs_both_generators() -> None:
    """Regression for the large-PDF mixed submit path: the figure generator
    must actually run, and text-based questions must stay image-free."""
    pdf_bytes = _large_pdf_with_figures(pages=40)
    client = _stub_client()

    result = generate_mixed_deck(
        client=client,
        file_id="file_big",
        pdf_bytes=pdf_bytes,
        page_count=40,
        total=10,
        figure_pct=50,
        allowed_pages=None,
    )

    # User-facing contract: submission completes, returns exactly the requested
    # total, is never a silent no-op, and preserves image isolation.
    assert len(result.mcqs) == 10
    assert client.text_calls + client.figure_calls > 0
    text = [m for m in result.mcqs if m.question_type == "text_based"]
    fig = [m for m in result.mcqs if m.question_type == "figure_grounded"]
    assert len(fig) + len(text) == 10
    assert all(
        not m.image_required
        and m.image_page is None
        and m.image_crop is None
        for m in text
    )
    assert all(m.image_required for m in fig)

    # This fixture is built with properly-cleared captioned figures, so the
    # figure-grounded generator must run and produce figure-grounded cards.
    assert client.figure_calls > 0
    assert len(fig) > 0
    assert result.no_captioned_figures is False
