# Task 02: captions beside figures, and Claude or Gemini with separate keys

Read AGENTS.md first. Use Code mode. Part A fixes figure captions, Part B
adds Gemini next to Claude. Commit at every step that says so. If you run out
of steps, the next session starts at the first step that has no commit yet.

Needs two files in `docs/`: this one and `TASK-02-captions.patch`.

## Part A: captions beside figures

Seen on a 27-page journal article with 14 figures: the app found only 2
figure bundles, and one of them had the wrong caption. Each image sits in the
right column with its caption beside it in the left column, but the code only
looks above and below an image. It also matches single lines, so a body-text
line under an image that mentioned "(Fig. 13)" became the caption of Figure
11, and real captions kept only their first line.

`docs/TASK-02-captions.patch` is the fix. It was tested on a clean checkout of
5f043f2: ruff and mypy pass, 168 tests pass (1 skipped), and the article gives
14 bundles, figure 1 to figure 14. It changes `src/pdf2anki/pdf_media.py` and
`src/pdf2anki/figure_rerank.py` and adds `tests/test_side_captions.py`. What it
does:

- A caption is a whole text block that starts with a label and a number
  (Figure, Fig., Figs., Plate, Scheme or Table, then 3, 3A or 2.1). A sentence
  that only mentions a figure is never a caption.
- Caption text is the whole block. A word split by a hyphen at a line end is
  joined again when the next line starts in lower case.
- An image pairs with a caption below or above it (horizontal overlap, gap up
  to 6% of the page height, measured to the block's nearest edge) or beside it
  (vertical overlap of at least half the shorter height, gap up to 6% of the
  page width). Pairing is one to one, nearest pair first.
- The figure label comes from the caption's own leading label, not from other
  figures the caption mentions.
- An image placed twice on a page is listed twice, not four times.
- Every caption lookup uses this: figure bundles, figure metadata, reranker
  candidates, and the "captioned" checks in `best_image_crop_for_text` and
  `select_image_crop`.

A1. Run `git status`. If `src/pdf2anki/pdf_media.py` or
    `src/pdf2anki/figure_rerank.py` has uncommitted changes, or
    `tests/test_side_captions.py` already exists, stop and report. Otherwise
    run
    `git apply --check docs/TASK-02-captions.patch`, then
    `git apply docs/TASK-02-captions.patch`. If the check fails, stop and
    report the error. Don't hand-edit the code to make it fit.

A2. Run the three checks. Delete `docs/TASK-02-captions.patch` (don't commit
    it). Commit `src/pdf2anki/pdf_media.py`, `src/pdf2anki/figure_rerank.py`,
    `tests/test_side_captions.py` and `docs/TASK-02-captions-and-gemini.md`
    as "Find captions beside figures; ignore figure mentions in body text".

A3. Ask the user for the path of the test PDF. Don't copy it into the repo and
    don't commit it. Run, with the path in place of PATH:

    ```
    python -c "import sys; from pdf2anki.pdf_media import extract_figure_bundles as f; b = f(open(sys.argv[1], 'rb').read()); print(len(b)); [print(x.page_number, x.figure_label, x.caption_text[:60]) for x in b]" PATH
    ```

    Expected: 14 bundles, figure 1 to figure 14, with page 13 = figure 11.
    Put the output in the report.

## Part B: choose Claude or Gemini, each with its own model and key

The user picks one provider per run. Each provider has its own model list and
its own key field. A key comes from its field or from the environment (`.env`
works, because `config.py` calls `load_dotenv`). The app never writes keys to
disk.

B1. Provider-neutral interface, no behaviour change.

- New `src/pdf2anki/llm_client.py` with a `QuizClient` Protocol holding the
  methods the app uses, with the same signatures and defaults as
  `AnthropicClient`: `upload_pdf`, `delete_file`, `plan_coverage`,
  `generate_mcqs`, `generate_figure_mcqs`, `rerank_figures`.
- Type `workflow.py` and `app.py` against `QuizClient` instead of
  `AnthropicClient`. `figure_rerank.py` keeps its `_RerankClient` protocol.
  `AnthropicClient` itself doesn't change.
- Change "Claude returned no replacement question." in `workflow.py` to "The
  model returned no replacement question." In docstrings and comments that say
  "Claude" where either provider now runs (`prompts.py`, `figure_rerank.py`,
  `pdf_media.py`, `schemas.py`), say "the model".
- Checks; commit "Add a provider-neutral client interface".

B2. Gemini client. New `src/pdf2anki/gemini_client.py` with `GeminiError` and
`GeminiClient(client, model)` plus `GeminiClient.from_api_key(api_key, model)`,
implementing `QuizClient` with the `google-genai` SDK and its Interactions API.
Add `"google-genai>=3.12"` to `dependencies` in `pyproject.toml` and install
it into the venv with `pip install -e ".[dev]"`.

These calls were checked against google-genai 3.12.0. If the installed SDK
differs, follow the SDK and say so in the report.

- Upload: `client.files.upload(file=io.BytesIO(data), config={"mime_type":
  "application/pdf", "display_name": filename})`. While `file.state` is
  `PROCESSING`, poll `client.files.get(name=file.name)` every 2 s for up to
  120 s, and raise `GeminiError` on `FAILED` or on timeout. Return `file.name`
  (like `files/abc123`) as the file id, and keep a name → `file.uri` map in
  the client.
- Delete: `client.files.delete(name=file_id)`. Return True or False and never
  raise, like `AnthropicClient.delete_file`.
- Generate:

  ```python
  interaction = client.interactions.create(
      model=self._model,
      system_instruction=system,
      input=[
          {"type": "document", "uri": uri, "mime_type": "application/pdf"},
          {"type": "text", "text": user_text},
      ],
      response_format={
          "type": "text",
          "mime_type": "application/json",
          "schema": schema.model_json_schema(),
      },
      store=False,
  )
  ```

  Every call needs `store=False`: by default Google keeps Interactions
  requests (55 days on paid keys, 1 day on free keys), and these PDFs can be
  clinical. For `rerank_figures`, which sends no PDF, use `input=user_text`.
- Use the same prompts from `prompts.py` and the same schema per method as
  `AnthropicClient`. Don't set `max_output_tokens`.
- If `interaction.status` isn't `"completed"`, raise `GeminiError` naming the
  status. Parse with `schema.model_validate_json(interaction.output_text)`. A
  validation error raises `GeminiError` and is not retried.
- Retry only transient errors, with tenacity as in `anthropic_client.py`: an
  exception whose `status_code` (Interactions errors) or `code` (Files errors)
  is 408, 429 or 500 and above, or a connection or timeout error. Read those
  attributes with `getattr`; don't import from private `google.genai._...`
  modules.
- Caching is implicit and needs the same document-first prefix on every call.
  Log `usage.total_input_tokens` and `usage.total_cached_tokens` at INFO on a
  `pdf2anki.gemini` logger (`usage` can be None).
- Accept only model ids that start with `gemini-`; otherwise raise
  `GeminiError`.
- New `tests/test_gemini_client.py` with a `MagicMock` SDK client and no
  network. Cover: the request shape (document first, `store=False`, schema
  present); parsing into `MCQBatch`; waiting from `PROCESSING` to `ACTIVE`;
  `delete_file` returning False on error; a retry on a 429-like error and none
  on a validation error; a status other than `completed` raising.
- Add one live test next to the Anthropic one in `tests/test_workflow.py`,
  skipped unless both `GEMINI_API_KEY` and `RUN_GEMINI_INTEGRATION=1` are set.
  It mirrors `test_live_integration_generate_deck` with
  `gemini-3.5-flash-lite`. Never set those variables yourself.
- Checks; commit "Add a Gemini client".

B3. Config and UI.

- `config.py`: keep `MODEL_CHOICES` (Claude) as it is and add:

  ```python
  GEMINI_MODEL_CHOICES: dict[str, tuple[str, str]] = {
      "Carbon": ("gemini-4-carbon", "strongest reasoning"),
      "Neon": ("gemini-4-neon", "balanced default"),
      "Hydrogen": ("gemini-4-hydrogen", "fast and efficient"),
      "Helium": ("gemini-helium", "fast, high volume"),
      "Flash-Lite": ("gemini-3.5-flash-lite", "cheapest"),
  }
  DEFAULT_GEMINI_MODEL_CHOICE: str = "Neon"
  ```

  plus `gemini_model_id_for_choice`, which works like `model_id_for_choice`.
  Don't add `gemini-4-argon`: Google deprecated it, and calls to it are billed
  as Carbon. `Settings` gets `provider` ("claude" or "gemini", default
  "claude") and `gemini_api_key`. Add `get_gemini_api_key(override)`, which
  reads the override, then `GEMINI_API_KEY`, then `GOOGLE_API_KEY`. Existing
  functions keep working with their current arguments.
- `app.py`: replace the key field and model box at the top with:
  - a horizontal "Provider" radio, Claude or Gemini, default Claude, with a
    session key;
  - two columns. Left: "Claude model" (keep the widget key `model_choice`)
    and "Anthropic API key (optional if set in environment)". Right: "Gemini
    model" and "Google API key (optional if set in environment)". Both keys
    are password fields, with help that names the environment variable;
  - a caption such as "Using: Claude · claude-sonnet-5-5" or "Using: Gemini ·
    gemini-4-neon".
- Put client creation in a small function, such as
  `build_client(settings) -> QuizClient | None`, that returns `AnthropicClient`
  or `GeminiClient` for the chosen provider, or None without a key.
- Every later message names the chosen provider: the upload warning
  ("Uploaded files are deleted from Anthropic" or "from Google"), the
  retain-file checkbox, the no-key info, the "Generation disabled" caption and
  the remote-file warnings. Generation stays disabled when the chosen provider
  has no key, even if the other provider has one.
- Keep the existing 32 MB and 600-page PDF checks for both providers.
- `.env.example`: add `GEMINI_API_KEY=` with a one-line comment.
- README: the provider choice, both model lists, both keys, and that Gemini
  requests use `store=False` and the uploaded file is deleted afterwards.
- Tests: the Gemini choice mapping and default; the key order (override, then
  `GEMINI_API_KEY`, then `GOOGLE_API_KEY`); `Settings` defaulting to Claude;
  `build_client` returning the right class or None (patch `from_api_key`).
- Checks; commit "Choose Claude or Gemini, each with its own model and key".

B4. Update AGENTS.md (this task allows it), then commit "Update AGENTS.md for
Gemini":

- Project: "with the Claude API" becomes "with the Claude or Gemini API".
- Layout: add a row for `src/pdf2anki/llm_client.py` ("`QuizClient` protocol
  shared by both providers") and one for `src/pdf2anki/gemini_client.py`
  ("Gemini Files API upload and delete, Interactions API with `store=False`,
  retries"). In the `config.py` row, "Claude model choices" becomes "Claude
  and Gemini model choices". In the `figure_rerank.py` row, "Claude reranker"
  becomes "Model reranker". In the `tests/` row, add "and a mocked Gemini SDK".
- Commands: replace the live-test bullet with "Live API tests run only when a
  key and its switch are both set: `ANTHROPIC_API_KEY` with
  `RUN_ANTHROPIC_INTEGRATION=1`, or `GEMINI_API_KEY` with
  `RUN_GEMINI_INTEGRATION=1`. Never set them unless the user asks; live calls
  cost money."
- Product rules: rule 8 becomes "The uploaded PDF is deleted from the
  provider (Anthropic or Google) in a `finally` block unless the user ticks
  the retain box. Gemini requests always use `store=False`." Rule 10 becomes
  "Never commit secrets. Keys come from the key fields, `ANTHROPIC_API_KEY`,
  `GEMINI_API_KEY`, `GOOGLE_API_KEY` or `.env`."
- How to work: the staged-key check becomes
  `git diff --cached | grep -cE "sk-ant-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}"`.
  The caching sentence becomes "Prompt caching works only if
  `cache_read_input_tokens` (Claude) or `total_cached_tokens` (Gemini) is
  above 0 on a repeated call."
- Known issues: the cache-logging line names both loggers,
  `pdf2anki.anthropic` and `pdf2anki.gemini`. Add: "Gemini support was built
  from the SDK and mocked tests only; it has not run against the live API."

B5. Don't push. Report: each commit with its files, the check results, the
Part A output for the test PDF, anything in the SDK that differed from this
task, and what you could not test (no live calls).
