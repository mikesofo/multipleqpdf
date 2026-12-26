# PDF2Anki (`pdf2anki-mcq`)

PDF2Anki is a local Streamlit application that generates Anki multiple-choice question (`.apkg`) decks from PDFs using Anthropic's Claude API or Google's Gemini API. It supports text-only questions as well as figure-grounded cards with cropped PDF images embedded directly into the exported deck.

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

### Provider and Model Choice

Choose the provider (**Claude** or **Gemini**, default **Claude**) and model in the UI before generating:

**Claude models:**

- **Haiku** (`claude-haiku-5-5`) — fastest / cheapest
- **Sonnet** (`claude-sonnet-5-5`) — balanced default
- **Opus** (`claude-opus-5-5`) — stronger reasoning
- **Fable** (`claude-fable-5-1`) — premium top tier

**Gemini models:**

- **Carbon** (`gemini-4-carbon`) — strongest reasoning
- **Neon** (`gemini-4-neon`) — balanced default
- **Hydrogen** (`gemini-4-hydrogen`) — fast and efficient
- **Helium** (`gemini-helium`) — fast, high volume
- **Flash-Lite** (`gemini-3.5-flash-lite`) — cheapest

### Review, Editing, and `.apkg` Export

Every generated question has four distinct options (`A`–`D`), one correct answer, an explanation, and 1-based source page citations. Before exporting, you can:

- Edit the topic, question stem, options, correct answer, explanation, and source pages
- For figure-grounded questions, toggle image inclusion, change the image page, adjust the normalized crop rectangle (`x0`, `y0`, `x1`, `y1`) or use the full page, and preview the rendered PNG crop
- Delete individual questions or regenerate a single question with the selected model
- Validate all cards and export a ready-to-import `.apkg` package (built with `genanki`, including embedded PNG crops for figure-grounded cards)

## Setup and Running from Source

Requires Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Configure your API key(s) via `.env` or the environment (or paste them into the masked input fields in the UI):

```bash
cp .env.example .env
```

```dotenv
ANTHROPIC_API_KEY=sk-ant-...
GEMINI_API_KEY=...
```

For Gemini, `GOOGLE_API_KEY` is also accepted as an environment fallback when `GEMINI_API_KEY` and the UI key field are blank.

### Remembering keys

Under each API key field, **Remember this key** saves the typed key in your desktop's keyring, and **Forget saved key** removes it. A key is used in this order: the typed field, then the environment (`.env` counts as environment), then the remembered key.

Keys are stored in the system keyring: KWallet through its Secret Service daemon (`ksecretd`) on KDE Plasma 6, GNOME Keyring on GNOME, or any other Secret Service provider such as KeePassXC. Your desktop may ask you to unlock the wallet when a key is read or saved. Keys are never written to files, logs or widget values by the app.

To check which keyring backend is in use:

```bash
python -m keyring --list-backends
```

To remove a key outside the app, use the desktop's wallet manager or:

```bash
python -m keyring del pdf2anki anthropic_api_key
python -m keyring del pdf2anki gemini_api_key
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

The test suite uses mocked Anthropic and Gemini clients by default. Opt-in live integration tests run only when a key and its switch are both set: `ANTHROPIC_API_KEY` with `RUN_ANTHROPIC_INTEGRATION=1`, or `GEMINI_API_KEY` with `RUN_GEMINI_INTEGRATION=1`.

## Building the Linux AppImage

Build `PDF2Anki-x86_64.AppImage` from the repository root:

```bash
./build_appimage.sh
```

It needs `curl`, `sha256sum`, `file` and an internet connection. It downloads a pinned, checksum-verified Python and `appimagetool`, installs the app and its dependencies into the bundle, and uses nothing from `.venv`. The result is for x86_64 Linux and does not depend on the build folder. Rebuild it after changing the code.

The AppImage serves only this computer (`127.0.0.1`), on the first free port from 8501 to 8520. It does not read the repository's `.env`; it uses environment variables, `~/.config/pdf2anki/.env` or keys remembered in the system keyring.

The older v1.0.0 release is not self-contained and runs only on the machine that built it.

## Privacy

Do not commit your API keys. Remove patient identifiers from clinical PDFs before uploading. Uploaded PDFs are deleted from the selected provider's Files API (Anthropic or Google) in a `finally` block after generation unless you explicitly tick the temporary retention checkbox in the UI. Gemini Interactions API requests always pass `store=False` so Google does not retain request payloads.
