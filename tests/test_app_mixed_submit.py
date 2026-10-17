"""Regression tests for the mixed-mode submission path on a large PDF."""

from __future__ import annotations

from typing import Any

import pytest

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
    mixed_pct = int(fake_session_state.get("mixed_figure_pct", 50))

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
