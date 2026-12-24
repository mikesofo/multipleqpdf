"""Provider-neutral protocol for LLM quiz generation clients."""

from __future__ import annotations

from typing import Protocol

from .schemas import CoveragePlan, FigureBundle, FigureRerankResult, MCQBatch


class QuizClient(Protocol):
    """Interface shared by LLM providers (Claude, Gemini) for the MCQ pipeline."""

    def upload_pdf(self, data: bytes, filename: str) -> str:
        """Validate and upload PDF bytes, returning a provider file identifier."""
        ...

    def delete_file(self, file_id: str) -> bool:
        """Delete a previously uploaded remote file; return True on success."""
        ...

    def plan_coverage(self, file_id: str, max_questions: int) -> CoveragePlan:
        """Run Pass 1 and return a validated CoveragePlan."""
        ...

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
        ...

    def generate_figure_mcqs(
        self,
        file_id: str,
        bundle: FigureBundle,
        count: int = 1,
        id_prefix: str = "fig-",
    ) -> MCQBatch:
        """Generate MCQs grounded directly in a single extracted FigureBundle."""
        ...

    def rerank_figures(
        self,
        question_text: str,
        support_text: str,
        candidates: list[dict[str, object]],
    ) -> FigureRerankResult:
        """Rerank a small set of figure candidates for a question."""
        ...
