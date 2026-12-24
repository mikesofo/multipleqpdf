# PDF2Anki (`pdf2anki-mcq`)

PDF2Anki is a local Streamlit application that generates Anki multiple-choice question (`.apkg`) decks from PDFs using Anthropic's Claude API. It supports text-only questions as well as figure-grounded cards with cropped PDF images embedded directly into the exported deck.

## Features

### Generation Modes

- **Text-based**: Builds a two-pass coverage plan and generates schema-validated text-only MCQs across the selected pages. Text-based questions never include or display images.
- **Figure-grounded**: Extracts captioned figure bundles (figure label, caption, nearby/referencing text, and image crop) from the PDF using PyMuPDF and generates questions tied directly to each figure.
- **Mixed**: Combines figure-grounded and text-based questions according to the **Figure-grounded mix** slider (`0%` = all text-based, `100%` = all figure-grounded, in 5% steps). If fewer captioned figures are available than requested, the remainder shifts automatically to text-based questions so the total count is preserved.

### Chapter and Chunk Selection

PDFs must be unencrypted, up to 32 MB and 600 pages.

- **25 pages or fewer**: Uses the whole document automatically.
- **Over 25 pages**: Offers multi-select chapter filtering derived from the PDF outline (TOC). If the PDF has no usable outline, it falls back to selectable 25-page chunks (`Pages 1-25`, `Pages 26-50`, etc.). Leaving the selection empty uses the whole document.

### Question Total

The **Total questions** slider sets a single global question total across all selected chapters or chunks. Recommended ranges and dynamic maximums scale with the selected page count:

| Selected pages | Recommended range | Default | Maximum |
|---|---|---|---|
| 1–25 | 5–10 | 10 | 20 |
| 26–50 | 8–15 | 15 | 30 |
| 51–100 | 10–20 | 20 | 40 |
| > 100 | 13–25 | 25 | 50 |

### Claude Model Choice

Choose the Claude model family in the UI before generating:

- **Haiku** (`claude-haiku-5-5`) — fastest / cheapest
- **Sonnet** (`claude-sonnet-5-5`) — balanced default
- **Opus** (`claude-opus-5-5`) — stronger reasoning
- **Fable** (`claude-fable-5-1`) — premium top tier

### Review, Editing, and `.apkg` Export

Every generated question has four distinct options (`A`–`D`), one correct answer, an explanation, and 1-based source page citations. Before exporting, you can:

- Edit the topic, question stem, options, correct answer, explanation, and source pages
- For figure-grounded questions, toggle image inclusion, change the image page, adjust the normalized crop rectangle (`x0`, `y0`, `x1`, `y1`) or use the full page, and preview the rendered PNG crop
- Delete individual questions or regenerate a single question with Claude
- Validate all cards and export a ready-to-import `.apkg` package (built with `genanki`, including embedded PNG crops for figure-grounded cards)

## Setup and Running from Source

Requires Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Configure your Anthropic API key via `.env` or the environment (or paste it into the masked input field in the UI):

```bash
cp .env.example .env
```

```dotenv
ANTHROPIC_API_KEY=sk-ant-...
```

Start the Streamlit app:

```bash
streamlit run app.py
```

Then open <http://127.0.0.1:8501> in your browser.

## Checks

With the virtual environment active (`source .venv/bin/activate`), run:

```bash
python -m ruff check .
python -m mypy .
python -m pytest -q
```

The test suite uses a mocked Anthropic client by default. The opt-in live integration test runs only when both `ANTHROPIC_API_KEY` and `RUN_ANTHROPIC_INTEGRATION=1` are set.

## Building the Linux AppImage

With `.venv` set up in the repository root, build `PDF2Anki-x86_64.AppImage` with:

```bash
./build_appimage.sh
```

The script downloads `appimagetool-x86_64.AppImage` on first run if needed and packages `app.py`, `.venv`, and a headless Streamlit launcher into `PDF2Anki-x86_64.AppImage`.

**Known limitation (v1.0.0):** The v1.0.0 AppImage is not self-contained. It copies the local `.venv` directly, retaining the build machine's Python interpreter symlink and absolute virtual environment/editable-install paths, so it depends on the build machine's Python environment and does not yet run on other computers.

## Privacy

Do not commit your API key. Remove patient identifiers from clinical PDFs before uploading. Uploaded PDFs are deleted from Anthropic's Files API in a `finally` block after generation unless you explicitly tick the temporary retention checkbox in the UI.
