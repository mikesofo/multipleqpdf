# AGENTS.md

Guidance for AI coding agents (Kilo Code, aider) working on this repository.
Where `spec.md` disagrees with this file, this file wins.

## Project

PDF2Anki (`pdf2anki-mcq`) is a local Streamlit app that turns a PDF into an
Anki multiple-choice deck (`.apkg`) with the Claude or Gemini API. Typical inputs are
pathology textbook chapters and papers with photomicrographs. It is built for
Linux; v1.0.0 is published on GitHub Releases as an AppImage.

## Layout

| Path | Role |
|---|---|
| `app.py` | Streamlit UI: upload, chapter/chunk choice, question total, mode, editor, export |
| `src/pdf2anki/config.py` | PDF limits, question caps by page count, Claude and Gemini model choices |
| `src/pdf2anki/key_store.py` | Optional key storage in the system keyring; never writes files |
| `src/pdf2anki/schemas.py` | Pydantic models: `MCQ`, `CoveragePlan`, `FigureBundle`, reranker types |
| `src/pdf2anki/llm_client.py` | `QuizClient` protocol shared by both providers |
| `src/pdf2anki/anthropic_client.py` | Files API upload and delete, `messages.parse`, prompt caching, retries |
| `src/pdf2anki/gemini_client.py` | Gemini Files API upload and delete, Interactions API with `store=False`, retries |
| `src/pdf2anki/prompts.py` | Prompt text |
| `src/pdf2anki/workflow.py` | Text, figure-grounded and mixed generation; allocation; regeneration |
| `src/pdf2anki/pdf_media.py` | PyMuPDF: validation, TOC chapters or 25-page chunks, figure bundles, caption matching, crops |
| `src/pdf2anki/figure_rerank.py` | Model reranker for figure candidates |
| `src/pdf2anki/validators.py` | Per-question checks |
| `src/pdf2anki/anki_export.py` | genanki export with embedded images |
| `tests/` | pytest with a mocked Anthropic client (`conftest.py`) and a mocked Gemini SDK |
| `build_appimage.sh` | Builds `PDF2Anki-x86_64.AppImage` |
| `docs/` | Task files for agent sessions |
| `spec.md` | Original aider build plan (historical) |
| `.aider.conf.yml`, `.aider.model.settings.yml` | aider settings; Kilo does not use them |
| `.agents/skills/developing-with-streamlit` | Streamlit's own agent skill, linked from `.venv` |

## Commands

Run from the repo root with the venv active (`source .venv/bin/activate`).

- Checks, all three must pass before a commit:
  `python -m ruff check .`, `python -m mypy .`, `python -m pytest -q`
- Run the app: `streamlit run app.py`, then open http://127.0.0.1:8501
- Build the AppImage: `./build_appimage.sh` (the output is gitignored)
- Live API tests run only when a key and its switch are both set:
  `ANTHROPIC_API_KEY` with `RUN_ANTHROPIC_INTEGRATION=1`, or `GEMINI_API_KEY`
  with `RUN_GEMINI_INTEGRATION=1`. Never set them unless the user asks; live
  calls cost money.

## Product rules (do not break)

1. Text-based questions never carry or show an image: not in the data, the
   preview or the exported deck. `MCQ._enforce_text_based_has_no_image`
   enforces this in the schema; keep it.
2. Only `figure_grounded` questions may show an image, and only from a reliable
   figure bundle: figure label, caption, nearby or referencing text, image crop.
3. A wrong image is worse than no image. If grounding is weak, drop the image
   or the figure question, or fall back to a text question. Never guess.
4. The question total is global across the selected chapters or chunks, and
   every split must add up to exactly that total.
5. Mixed mode: the "Figure-grounded mix" slider sets the figure share (0% = all
   text, 100% = all figure). A shortfall of usable figures moves to text
   questions.
6. PDFs of 25 pages or fewer use the whole document. Longer PDFs offer chapter
   selection from the outline (TOC), or 25-page chunks if there is no outline.
7. Every question has four distinct options, one correct answer, an
   explanation and at least one source page inside the selected pages.
8. The uploaded PDF is deleted from the provider (Anthropic or Google) in a
   `finally` block unless the user ticks the retain box. Gemini requests
   always use `store=False`.
9. Retry only transient API errors (rate limits, server errors). Never retry
   schema or validation failures blindly.
10. Never commit secrets. Keys come from the key fields, the environment
    (`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`) or `.env`, or the
    system keyring after the user clicks Remember. Never write a key to a file,
    a log, an error message or a widget value.

## Question style

When editing prompts: concise questions on what matters in practice
(diagnosis, key features, differentials, pitfalls). No purely historical
questions, such as who first described something or when.

## How to work

- One task per session. Read the task file, make the smallest change that does
  it, run the checks, commit.
- Commit each working part straight away, so nothing is lost if you run out of
  steps. One commit per logical part, with a clear message.
- Stage files by name; never `git add -A` or `git add .`. Check `git status`
  first. Never commit `AppDir/`, `build/`, `dist/`, `*.AppImage`, `.venv/`,
  `.env`, `*.apkg` or PDFs.
- Before each commit, run
  `git diff --cached | grep -cE "sk-ant-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}"`.
  If the count is not 0, a real key is staged: unstage and stop.
- Don't push, tag, publish releases or rewrite history; the user does that.
- Don't edit this file unless the task says so.
- Tests never touch the real keyring: `tests/conftest.py` forces the fail
  backend, and tests that need a keyring install the in-memory one from
  `tests/test_key_store.py`. Outside tests, only
  `python -m keyring --list-backends` is allowed, to report the backend.
- Report what you ran, what passed and what you could not test. Don't call
  figure grounding correct unless you compared the image with the PDF page.
  Prompt caching works only if `cache_read_input_tokens` (Claude) or
  `total_cached_tokens` (Gemini) is above 0 on a repeated call.
- If a rule here blocks the task, stop and ask rather than work around it.

## Known issues (2026-12-24)

- The AppImage is not self-contained. Its bundled `.venv` keeps the build
  machine's absolute paths: `bin/activate` sets `VIRTUAL_ENV` to the dev
  folder's `.venv`, the editable-install `.pth` points at the dev folder's
  `src/`, and `python` links to the system `/usr/bin/python` (3.14). So it runs
  the dev folder's venv and live `src/` with its own frozen copy of `app.py`.
  It fails on other computers, and changes to `src/` can break the installed
  AppImage until it is rebuilt. Fixing this is a separate task.
- The v1.0.0 tag (12d0b7d) is older than the `app.py` the AppImage was built
  from. Tag future releases from the commit that was built.
- Prompt-cache usage is logged at INFO on the `pdf2anki.anthropic` and
  `pdf2anki.gemini` loggers, which nothing configures, so it does not show in
  the terminal yet.
- Not yet tested on real PDFs: figure-grounded output, the mixed split, model
  choice, caching. Planned set: small PDF with captioned figures, long PDF with
  TOC, long PDF without TOC, PDF with few or no figures, scanned PDF.
- Planned: a per-run usage summary (model, API calls, input, cache-write,
  cache-read and output tokens, estimated cost).
- The live Gemini test passed on 2026-12-24 (one-page text PDF,
  `gemini-3.5-flash-lite`: upload, generation, delete). Figure-grounded output,
  reranking and the other Gemini models have not run live.

## Packaging notes

- PyInstaller was dropped: the frozen executable cannot run `-m streamlit`.
  The AppImage wraps a venv and a `run.sh` launcher instead.
- `run.sh` starts Streamlit headless on port 8501, waits until the port
  answers, then opens the browser with `xdg-open`.
