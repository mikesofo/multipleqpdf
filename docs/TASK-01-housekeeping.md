# Task 01: housekeeping after v1.0.0

Read AGENTS.md first. Use Code mode. No behaviour changes in this task.

1. Look. Run `git status`, `git diff --stat` and
   `git log --oneline origin/master..HEAD`. List every modified and untracked
   file, and any local commits not yet on GitHub, in your report.

2. Ignore build output. Append to `.gitignore`:

   ```
   # Build output
   AppDir/
   build/
   dist/
   *.spec
   *.AppImage
   *.log

   # Source PDFs (copyright, patient data) and secrets
   *.pdf
   .streamlit/secrets.toml
   ```

   In `pyproject.toml`, under `[tool.mypy]`, add
   `exclude = ["^AppDir/", "^build/", "^dist/"]`. Today mypy also checks the
   stale copy of `app.py` inside `AppDir/`, which will fail once `src/`
   changes. Don't commit yet.

3. Run the three checks and record the results.

4. Save the pending work unchanged. Commit `app.py` and the modified or new
   files under `src/` and `tests/` exactly as they are, as
   "Commit pending app changes from the v1.0.0 build". This is the one
   exception to the checks-must-pass rule: commit even if a check failed in
   step 3, and don't fix anything here. If other tracked files are modified
   (apart from `.gitignore` and `pyproject.toml`), include them too and name
   them in the report. If a test needs a PDF file, don't commit it; name it in
   the report. If nothing is pending, skip this step.

5. Commit the housekeeping files as
   "Add AGENTS.md, build scripts and icon; ignore build output":
   `AGENTS.md`, `docs/TASK-01-housekeeping.md`, `.gitignore`, `pyproject.toml`,
   and whichever of `build_appimage.sh`, `publish_release.sh`, `start_app.sh`
   and `assets/icons/` exist. Leave `launcher.py` uncommitted (it belongs to
   the dropped PyInstaller build). Don't commit any other untracked file; list
   them in the report instead.

6. Update the README and version. Rewrite `README.md` to match the current
   code, not the old Phase 1 plan: what the app does; the text, figure-grounded
   and mixed modes; chapter and chunk selection for long PDFs; the question
   total; model choice; editing and `.apkg` export; setup and running from
   source; the checks; building with `./build_appimage.sh`. State plainly that
   the v1.0.0 AppImage depends on the build machine's Python environment and
   does not yet run on other computers. Check every claim against the code.
   Keep the Privacy section. No personal names or home-folder paths.
   Set the version to 1.0.0 in `pyproject.toml` and `src/pdf2anki/__init__.py`.
   Run the checks; they must pass, unless the same failure was already there
   in step 3. Commit as "Update README and version to 1.0.0".

7. Don't push. Report: each commit with its files, files left out and why,
   the check results from steps 3 and 6, and `git log --oneline -4`.
