"""Thin abstraction over the Google GenAI SDK (Files + Interactions APIs)."""

from __future__ import annotations

import io
import logging
import time
from typing import TYPE_CHECKING, Any, TypeVar

from pydantic import BaseModel, ValidationError

from .pdf_media import validate_pdf
from .prompts import (
    COVERAGE_SYSTEM_PROMPT,
    FIGURE_GROUNDED_SYSTEM_PROMPT,
    FIGURE_RERANK_SYSTEM_PROMPT,
    MCQ_SYSTEM_PROMPT,
    coverage_user_prompt,
    figure_grounded_user_prompt,
    figure_rerank_user_prompt,
    mcq_user_prompt,
)
from .schemas import CoveragePlan, FigureBundle, FigureRerankResult, MCQBatch

logger = logging.getLogger("pdf2anki.gemini")

_FILE_POLL_INTERVAL_S: float = 2.0
_FILE_POLL_TIMEOUT_S: float = 120.0
_MAX_FILE_POLLS: int = int(_FILE_POLL_TIMEOUT_S / _FILE_POLL_INTERVAL_S)

TModel = TypeVar("TModel", bound=BaseModel)

try:
    from tenacity import (
        retry,
        retry_if_exception,
        stop_after_attempt,
        wait_exponential,
    )
except ModuleNotFoundError:  # pragma: no cover - fallback when tenacity absent

    def retry(*_args: Any, **_kwargs: Any) -> Any:  # type: ignore[no-redef]
        """No-op decorator used when tenacity is not installed."""

        def _decorator(func: Any) -> Any:
            return func

        return _decorator

    def retry_if_exception(  # type: ignore[no-redef]
        *_args: Any, **_kwargs: Any
    ) -> Any:
        return None

    def stop_after_attempt(*_args: Any, **_kwargs: Any) -> Any:  # type: ignore[no-redef]
        return None

    def wait_exponential(*_args: Any, **_kwargs: Any) -> Any:  # type: ignore[no-redef]
        return None


if TYPE_CHECKING:  # pragma: no cover - typing only
    from google.genai import Client as GenAIClient


class GeminiError(RuntimeError):
    """Raised when a Gemini operation fails in a non-retryable way."""


def _is_transient_error(exc: BaseException) -> bool:
    """Return True for transient Gemini HTTP/network errors safe to retry."""
    if isinstance(exc, GeminiError):
        return False
    for attr in ("status_code", "code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and (val in (408, 429) or val >= 500):
            return True
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    try:
        import httpx

        if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
            return True
    except ModuleNotFoundError:  # pragma: no cover
        pass
    try:
        import requests

        if isinstance(
            exc,
            (requests.exceptions.Timeout, requests.exceptions.ConnectionError),
        ):
            return True
    except ModuleNotFoundError:  # pragma: no cover
        pass
    cls_name = type(exc).__name__
    return "Timeout" in cls_name or "Connection" in cls_name


_RETRY_PREDICATE = retry_if_exception(_is_transient_error)


def _retry_decorator(func: Any) -> Any:
    if _RETRY_PREDICATE is None:  # pragma: no cover
        return func
    return retry(
        retry=_RETRY_PREDICATE,
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1, min=1, max=20),
        reraise=True,
    )(func)


def _file_state(file_obj: Any) -> str:
    state = getattr(file_obj, "state", "")
    if state is None:
        return ""
    val = getattr(state, "value", state)
    return str(val).upper()


class GeminiClient:
    """Wraps Gemini Files API upload/delete and Interactions API structured calls.

    The SDK client is injected so tests can pass a mock without a real API key.
    """

    def __init__(self, client: GenAIClient, model: str) -> None:
        if not model or not model.startswith("gemini-"):
            raise GeminiError(
                f"Unsupported model '{model}'. Expected a Gemini model starting "
                "with 'gemini-'."
            )
        self._client = client
        self._model = model
        self._file_uris: dict[str, str] = {}

    @classmethod
    def from_api_key(cls, api_key: str, model: str) -> GeminiClient:
        """Build a client from an API key using the real google-genai SDK."""
        from google import genai

        return cls(genai.Client(api_key=api_key), model)

    @_retry_decorator
    def _upload_validated(self, data: bytes, filename: str) -> Any:
        return self._client.files.upload(
            file=io.BytesIO(data),
            config={"mime_type": "application/pdf", "display_name": filename},
        )

    @_retry_decorator
    def _get_file(self, name: str) -> Any:
        return self._client.files.get(name=name)

    def upload_pdf(self, data: bytes, filename: str) -> str:
        """Validate and upload PDF bytes to the Files API and return file.name."""
        validate_pdf(data)
        uploaded = self._upload_validated(data, filename)
        name = getattr(uploaded, "name", None)
        if not name:
            raise GeminiError("Gemini Files API upload returned no file name.")

        deadline = time.monotonic() + _FILE_POLL_TIMEOUT_S
        polls = 0
        while _file_state(uploaded) == "PROCESSING":
            if time.monotonic() >= deadline or polls >= _MAX_FILE_POLLS:
                raise GeminiError(
                    f"Gemini file '{name}' remained PROCESSING after "
                    f"{int(_FILE_POLL_TIMEOUT_S)}s."
                )
            time.sleep(_FILE_POLL_INTERVAL_S)
            polls += 1
            uploaded = self._get_file(str(name))

        if _file_state(uploaded) == "FAILED":
            raise GeminiError(f"Gemini file '{name}' failed processing.")

        uri = getattr(uploaded, "uri", None) or name
        self._file_uris[str(name)] = str(uri)
        return str(name)

    def delete_file(self, file_id: str) -> bool:
        """Delete a remote file; return True on success, False on failure."""
        self._file_uris.pop(file_id, None)
        try:
            self._client.files.delete(name=file_id)
            return True
        except Exception:
            return False

    @staticmethod
    def _log_cache_usage(interaction: Any) -> None:
        """Log implicit prompt-cache token counts if present on the response."""
        usage = getattr(interaction, "usage", None)
        if usage is None:
            return
        total_input = getattr(usage, "total_input_tokens", None)
        total_cached = getattr(usage, "total_cached_tokens", None)
        if total_input is None and total_cached is None:
            return
        logger.info(
            "prompt_cache usage: total_input_tokens=%s total_cached_tokens=%s",
            total_input,
            total_cached,
        )

    @_retry_decorator
    def _create_interaction(
        self,
        *,
        system: str,
        input_payload: Any,
        schema: type[TModel],
    ) -> TModel:
        """Call interactions.create with store=False and validate JSON output."""
        interaction = self._client.interactions.create(
            model=self._model,
            system_instruction=system,
            input=input_payload,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": schema.model_json_schema(),
            },
            store=False,
        )
        self._log_cache_usage(interaction)
        status = getattr(interaction, "status", None)
        if status != "completed":
            raise GeminiError(
                f"Gemini interaction did not complete (status={status!r})."
            )
        output_text = getattr(interaction, "output_text", None)
        if not isinstance(output_text, str):
            raise GeminiError("Gemini interaction returned no output_text.")
        try:
            return schema.model_validate_json(output_text)
        except (ValidationError, ValueError, TypeError) as exc:
            raise GeminiError(
                f"Gemini response failed schema validation: {exc}"
            ) from exc

    def _document_input(self, file_id: str, user_text: str) -> list[dict[str, str]]:
        """Place the uploaded document first for implicit caching, then user text."""
        uri = self._file_uris.get(file_id, file_id)
        return [
            {"type": "document", "uri": uri, "mime_type": "application/pdf"},
            {"type": "text", "text": user_text},
        ]

    def rerank_figures(
        self,
        question_text: str,
        support_text: str,
        candidates: list[dict[str, object]],
    ) -> FigureRerankResult:
        """Rerank a small set of figure candidates for a question."""
        return self._create_interaction(
            system=FIGURE_RERANK_SYSTEM_PROMPT,
            input_payload=figure_rerank_user_prompt(
                question_text, support_text, candidates
            ),
            schema=FigureRerankResult,
        )

    def plan_coverage(self, file_id: str, max_questions: int) -> CoveragePlan:
        """Run Pass 1 and return a validated CoveragePlan."""
        return self._create_interaction(
            system=COVERAGE_SYSTEM_PROMPT,
            input_payload=self._document_input(
                file_id, coverage_user_prompt(max_questions)
            ),
            schema=CoveragePlan,
        )

    def generate_mcqs(
        self,
        file_id: str,
        topic: str,
        count: int,
        learner_level: str,
        id_prefix: str,
        focus_pages: list[int] | None = None,
    ) -> MCQBatch:
        """Run Pass 2 for a single topic batch and return validated MCQs."""
        return self._create_interaction(
            system=MCQ_SYSTEM_PROMPT,
            input_payload=self._document_input(
                file_id,
                mcq_user_prompt(
                    topic, count, learner_level, id_prefix, focus_pages
                ),
            ),
            schema=MCQBatch,
        )

    def generate_figure_mcqs(
        self,
        file_id: str,
        bundle: FigureBundle,
        count: int = 1,
        id_prefix: str = "fig-",
    ) -> MCQBatch:
        """Generate MCQs grounded directly in a single extracted FigureBundle."""
        return self._create_interaction(
            system=FIGURE_GROUNDED_SYSTEM_PROMPT,
            input_payload=self._document_input(
                file_id,
                figure_grounded_user_prompt(bundle, count, id_prefix),
            ),
            schema=MCQBatch,
        )
