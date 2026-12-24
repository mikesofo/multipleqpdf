"""Tests for GeminiClient using a mocked google-genai SDK client."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from conftest import make_sample_pdf
from pdf2anki.gemini_client import GeminiClient, GeminiError
from pdf2anki.schemas import (
    MCQ,
    CoveragePlan,
    FigureBundle,
    FigureRerankResult,
    MCQBatch,
)


def _sample_mcq_batch() -> MCQBatch:
    return MCQBatch(
        questions=[
            MCQ(
                id="t0-1",
                learning_objective="Identify feature",
                topic="Pathology",
                stem="Which feature is characteristic?",
                options=["A", "B", "C", "D"],
                correct_index=0,
                explanation="Because A.",
                source_pages=[1],
            )
        ]
    )


def test_rejects_non_gemini_model() -> None:
    with pytest.raises(GeminiError):
        GeminiClient(MagicMock(), "claude-sonnet-5-5")
    with pytest.raises(GeminiError):
        GeminiClient(MagicMock(), "")


def test_upload_waits_from_processing_to_active_and_maps_uri(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr("pdf2anki.gemini_client.time.sleep", sleeps.append)

    sdk = MagicMock()
    sdk.files.upload.return_value = SimpleNamespace(
        name="files/abc123",
        uri="https://generativelanguage.googleapis.com/v1beta/files/abc123",
        state="PROCESSING",
    )
    sdk.files.get.side_effect = [
        SimpleNamespace(
            name="files/abc123",
            uri="https://generativelanguage.googleapis.com/v1beta/files/abc123",
            state="PROCESSING",
        ),
        SimpleNamespace(
            name="files/abc123",
            uri="https://generativelanguage.googleapis.com/v1beta/files/abc123",
            state="ACTIVE",
        ),
    ]

    client = GeminiClient(sdk, "gemini-4-neon")
    file_id = client.upload_pdf(make_sample_pdf(pages=1), "sample.pdf")

    assert file_id == "files/abc123"
    assert sleeps == [2.0, 2.0]
    sdk.files.get.assert_called_with(name="files/abc123")
    upload_kw = sdk.files.upload.call_args.kwargs
    assert upload_kw["config"] == {
        "mime_type": "application/pdf",
        "display_name": "sample.pdf",
    }
    assert client._file_uris["files/abc123"].endswith("/files/abc123")


def test_upload_raises_on_failed_or_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pdf2anki.gemini_client.time.sleep", lambda _s: None)

    sdk = MagicMock()
    sdk.files.upload.return_value = SimpleNamespace(
        name="files/bad",
        uri="https://example.test/files/bad",
        state="FAILED",
    )
    client = GeminiClient(sdk, "gemini-4-neon")
    with pytest.raises(GeminiError, match="failed"):
        client.upload_pdf(make_sample_pdf(pages=1), "bad.pdf")

    sdk2 = MagicMock()
    sdk2.files.upload.return_value = SimpleNamespace(
        name="files/slow",
        uri="https://example.test/files/slow",
        state="PROCESSING",
    )
    sdk2.files.get.return_value = SimpleNamespace(
        name="files/slow",
        uri="https://example.test/files/slow",
        state="PROCESSING",
    )
    clock = {"t": 0.0}

    def _fake_sleep(dt: float) -> None:
        clock["t"] += dt

    monkeypatch.setattr("pdf2anki.gemini_client.time.sleep", _fake_sleep)
    monkeypatch.setattr("pdf2anki.gemini_client.time.monotonic", lambda: clock["t"])
    client2 = GeminiClient(sdk2, "gemini-4-neon")
    with pytest.raises(GeminiError, match="PROCESSING"):
        client2.upload_pdf(make_sample_pdf(pages=1), "slow.pdf")


def test_delete_file_returns_true_and_false_without_raising() -> None:
    sdk = MagicMock()
    client = GeminiClient(sdk, "gemini-4-neon")
    assert client.delete_file("files/abc") is True
    sdk.files.delete.assert_called_once_with(name="files/abc")

    sdk.files.delete.side_effect = RuntimeError("network error")
    assert client.delete_file("files/abc") is False


def test_request_shape_and_mcq_batch_parsing(caplog: Any) -> None:
    sdk = MagicMock()
    sdk.files.upload.return_value = SimpleNamespace(
        name="files/doc1",
        uri="https://generativelanguage.googleapis.com/v1beta/files/doc1",
        state="ACTIVE",
    )
    batch = _sample_mcq_batch()
    captured: dict[str, Any] = {}

    def _create(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return SimpleNamespace(
            status="completed",
            output_text=batch.model_dump_json(),
            usage=SimpleNamespace(
                total_input_tokens=1500,
                total_cached_tokens=1200,
            ),
        )

    sdk.interactions.create.side_effect = _create

    client = GeminiClient(sdk, "gemini-4-neon")
    file_id = client.upload_pdf(make_sample_pdf(pages=1), "doc.pdf")
    with caplog.at_level(logging.INFO, logger="pdf2anki.gemini"):
        parsed = client.generate_mcqs(
            file_id=file_id,
            topic="Pathology",
            count=1,
            learner_level="resident",
            id_prefix="t0-",
        )

    assert len(parsed.questions) == 1
    assert parsed.questions[0].id == "t0-1"
    assert captured["model"] == "gemini-4-neon"
    assert captured["store"] is False
    assert "max_output_tokens" not in captured
    assert isinstance(captured["input"], list)
    assert captured["input"][0] == {
        "type": "document",
        "uri": "https://generativelanguage.googleapis.com/v1beta/files/doc1",
        "mime_type": "application/pdf",
    }
    assert captured["input"][1]["type"] == "text"
    assert captured["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": MCQBatch.model_json_schema(),
    }
    assert any(
        "total_input_tokens=1500" in rec.message
        and "total_cached_tokens=1200" in rec.message
        for rec in caplog.records
    )


def test_plan_figure_and_rerank_shapes() -> None:
    sdk = MagicMock()
    client = GeminiClient(sdk, "gemini-4-hydrogen")
    client._file_uris["files/doc1"] = "https://example.test/files/doc1"

    plan = CoveragePlan(
        title="T",
        subject="S",
        learner_level="student",
        question_count=1,
    )
    sdk.interactions.create.return_value = SimpleNamespace(
        status="completed",
        output_text=plan.model_dump_json(),
        usage=None,
    )
    out_plan = client.plan_coverage("files/doc1", 1)
    assert out_plan.title == "T"
    assert sdk.interactions.create.call_args.kwargs["store"] is False

    bundle = FigureBundle(
        figure_id="fig_p1_1",
        figure_label="figure 1",
        caption_text="Figure 1. Glomerulus.",
        page_number=1,
    )
    sdk.interactions.create.return_value = SimpleNamespace(
        status="completed",
        output_text=_sample_mcq_batch().model_dump_json(),
        usage=None,
    )
    out_fig = client.generate_figure_mcqs("files/doc1", bundle, count=1)
    assert len(out_fig.questions) == 1
    assert sdk.interactions.create.call_args.kwargs["input"][0]["type"] == "document"

    rerank = FigureRerankResult(items=[], final_selected_candidate_id=None)
    sdk.interactions.create.return_value = SimpleNamespace(
        status="completed",
        output_text=rerank.model_dump_json(),
        usage=None,
    )
    out_rerank = client.rerank_figures("Q?", "Support", [{"candidate_id": "c1"}])
    assert out_rerank.final_selected_candidate_id is None
    rerank_kw = sdk.interactions.create.call_args.kwargs
    assert isinstance(rerank_kw["input"], str)
    assert rerank_kw["store"] is False


def test_retries_on_429_and_does_not_retry_validation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("time.sleep", lambda _s: None)

    class _RateLimitError(Exception):
        status_code = 429

    calls = {"n": 0}
    sdk = MagicMock()

    def _create_retry(**_kwargs: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise _RateLimitError("rate limited")
        return SimpleNamespace(
            status="completed",
            output_text=_sample_mcq_batch().model_dump_json(),
            usage=None,
        )

    sdk.interactions.create.side_effect = _create_retry
    client = GeminiClient(sdk, "gemini-4-neon")
    result = client.generate_mcqs("files/x", "Topic", 1, "student", "p-")
    assert calls["n"] == 2
    assert len(result.questions) == 1

    # Invalid JSON / schema mismatch must raise GeminiError immediately without retry.
    sdk2 = MagicMock()
    sdk2.interactions.create.return_value = SimpleNamespace(
        status="completed",
        output_text='{"questions": [{"id": "incomplete-mcq"}]}',
        usage=None,
    )
    client2 = GeminiClient(sdk2, "gemini-4-neon")
    with pytest.raises(GeminiError, match="validation"):
        client2.generate_mcqs("files/x", "Topic", 1, "student", "p-")
    assert sdk2.interactions.create.call_count == 1


def test_non_completed_status_raises_gemini_error() -> None:
    sdk = MagicMock()
    sdk.interactions.create.return_value = SimpleNamespace(
        status="failed",
        output_text=None,
        usage=None,
    )
    client = GeminiClient(sdk, "gemini-4-neon")
    with pytest.raises(GeminiError, match="failed"):
        client.plan_coverage("files/x", 2)
    assert sdk.interactions.create.call_count == 1
