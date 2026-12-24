# Task 03: remember API keys in the system keyring

Read AGENTS.md first. Use Code mode. Run this after Task 02 is fully
committed. Commit at every step that says so. If you run out of steps, the
next session starts at the first step that has no commit yet.

Needs two files in `docs/`: this one and `TASK-03-key-store.patch`.

What the user gets: under each key field, a "Remember this key" button that
saves the typed key in the desktop's keyring, and a "Forget saved key" button.
On KDE Plasma 6 the keyring is KWallet through its Secret Service daemon
(`ksecretd`); on GNOME it is GNOME Keyring. A remembered key is used in later
sessions when the field is blank and no environment key is set. Keys are never
written to files, logs or widget values. Without a usable keyring the buttons
are hidden and a caption says why.

1. Check. Run `git log --oneline -8`. If "Choose Claude or Gemini, each with
   its own model and key" isn't there, stop: Task 02 must be finished first.
   If `src/pdf2anki/key_store.py` or `tests/test_key_store.py` already exists,
   stop and report.

2. Key store module, from a tested patch.

   - Add `"keyring>=25.7"` to `dependencies` in `pyproject.toml`, then run
     `pip install -e ".[dev]"`. On Linux this also installs SecretStorage and
     jeepney (pure Python, Secret Service over D-Bus).
   - Run `git apply --check docs/TASK-03-key-store.patch`, then
     `git apply docs/TASK-03-key-store.patch`. If the check fails, stop and
     report; don't hand-edit to make it fit. The patch adds
     `src/pdf2anki/key_store.py` and `tests/test_key_store.py` (8 tests, in
     memory only). It was tested with ruff, mypy and the full suite.
   - The module's API: `keyring_status()` returns
     `KeyringStatus(available, backend)`; `load_key(provider)`; `load_all()`;
     `save_key(provider, key)`, which raises `KeyStoreError` with a message
     that is safe to show; `forget_key(provider)`, which returns a bool; and
     `mask(key)`, which returns "…abcd". The providers are "claude" and
     "gemini", and the service name is "pdf2anki". The fail and null backends
     and the `keyrings.alt` file backends count as unavailable.
   - Add a guard to `tests/conftest.py` so no test ever reads or writes the
     real keyring. Put it at the top, right after
     `from __future__ import annotations`, and merge it with the existing
     imports. Every import below the `os.environ` line needs `# noqa: E402`:

     ```python
     import os
     from collections.abc import Callable, Iterator

     # Tests must never read or write the real system keyring. Set before keyring
     # picks a backend; tests that need one install an in-memory backend.
     os.environ["PYTHON_KEYRING_BACKEND"] = "keyring.backends.fail.Keyring"

     import keyring  # noqa: E402
     import pymupdf as fitz  # noqa: E402
     import pytest  # noqa: E402
     from keyring.backends import fail  # noqa: E402


     @pytest.fixture(autouse=True)
     def _no_real_keyring() -> Iterator[None]:
         """Start every test with the "no keyring" backend."""
         previous = keyring.get_keyring()
         keyring.set_keyring(fail.Keyring())
         try:
             yield
         finally:
             keyring.set_keyring(previous)
     ```

   - Delete `docs/TASK-03-key-store.patch` (don't commit it). Run the checks.
     Commit `pyproject.toml`, `src/pdf2anki/key_store.py`,
     `tests/test_key_store.py`, `tests/conftest.py` and
     `docs/TASK-03-remember-keys.md` as "Add a key store for the system
     keyring".

3. Key order in `config.py`. A key comes from the first of:

   1. the typed field (blank or whitespace counts as empty);
   2. the environment: `ANTHROPIC_API_KEY` for Claude, or `GEMINI_API_KEY`
      then `GOOGLE_API_KEY` for Gemini (`.env` counts as environment);
   3. the remembered key.

   Add `resolve_key(provider, typed, saved) -> tuple[str | None, str]`, which
   returns the key and its source: "typed", "env:<NAME>", "saved" or "none".
   `get_api_key` and `get_gemini_api_key` keep working and take an optional
   `saved` argument. `config.py` must not import `keyring`; the app passes the
   saved keys in. Test the whole order for both providers, including blank and
   whitespace-only typed values. Checks; commit "Use remembered keys after
   typed and environment keys".

4. UI in `app.py`.

   - Once per session, keep `key_store.keyring_status()` and
     `key_store.load_all()` in `st.session_state`. Don't call the keyring on
     every rerun: while the wallet is locked, each call can open an unlock
     prompt.
   - Under each key field, in this order:
     - If the keyring is available and the typed key is not blank and
       differs from the saved one: a "Remember this key" button. On click,
       call `save_key`, update the session copy, and show
       `st.success("Saved in the system keyring.")`. On `KeyStoreError`, show
       `st.error` with its message.
     - If a saved key exists: a "Forget saved key" button. On click, call
       `forget_key`, update the session copy and confirm.
     - Then a caption naming the key source, placed after the buttons so it
       is current without a rerun: "Key: typed, not saved", "Key: from
       GEMINI_API_KEY", "Key: remembered (…abcd)" or "No key". If an
       environment key is in use while a remembered key exists, add "(the
       remembered key is not used while GEMINI_API_KEY is set)".
   - Widget keys: `remember_claude`, `forget_claude`, `remember_gemini`,
     `forget_gemini`.
   - If the keyring isn't available, show no buttons, and one caption under
     both columns: "Keys can't be remembered on this computer: no system
     keyring found (backend: NAME). Type them each session or put them in
     `.env`."
   - Never put a remembered key into a widget value or anywhere on the page,
     because it would be sent to the browser. Only `mask(key)` may be shown.
   - Key field help: "If blank, uses ANTHROPIC_API_KEY or a remembered key."
     and the same for Gemini with its two variables.
   - Build the provider client from the resolved key, so a remembered key
     enables generation like any other key.
   - Checks; commit "Add Remember and Forget buttons for API keys".

5. Docs. This task allows the AGENTS.md edits.

   - README: a "Remembering keys" section covering:
     - what the two buttons do, and the order: typed, then environment, then
       remembered;
     - where keys go: KWallet via `ksecretd` on KDE Plasma 6, GNOME Keyring
       on GNOME, or any Secret Service provider, such as KeePassXC;
     - that the desktop may ask to unlock the wallet;
     - how to check the backend: `python -m keyring --list-backends`;
     - how to remove a key outside the app, with
       `keyring del pdf2anki anthropic_api_key` (or `gemini_api_key`) or the
       desktop's wallet manager.
   - AGENTS.md Layout: add a row for `src/pdf2anki/key_store.py`: "Optional
     key storage in the system keyring; never writes files".
   - AGENTS.md rule 10 becomes: "Never commit secrets. Keys come from the key
     fields, the environment (`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`,
     `GOOGLE_API_KEY`) or `.env`, or the system keyring after the user clicks
     Remember. Never write a key to a file, a log, an error message or a
     widget value."
   - AGENTS.md How to work: add "Tests never touch the real keyring:
     `tests/conftest.py` forces the fail backend, and tests that need a
     keyring install the in-memory one from `tests/test_key_store.py`.
     Outside tests, only `python -m keyring --list-backends` is allowed, to
     report the backend."
   - Checks; commit "Document remembered keys".

6. Report the backend without reading or writing any key. In the venv, run
   `python -m keyring --list-backends` and
   `python -c "import keyring; print(keyring.get_keyring())"`, and put both
   outputs in the report. If the only backends are `fail.Keyring` or a
   chainer with priority -1, say that the Remember buttons will stay hidden on
   this computer.

7. Don't push. Report: each commit with its files, the check results, the
   backend output, and what you could not test: the real keyring and clicking
   through the UI. Then ask the user to test by hand: type a key, click
   Remember, restart the app, check that the caption says "Key: remembered
   (…abcd)", then click Forget.
