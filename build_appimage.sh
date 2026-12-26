#!/usr/bin/env bash
# Build a self-contained PDF2Anki-x86_64.AppImage: it bundles its own Python and
# all dependencies, and uses nothing from .venv or this folder at run time.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="$ROOT/build/appimage"
APPDIR="$WORK/AppDir"
CACHE="$WORK/cache"
OUT="$ROOT/PDF2Anki-x86_64.AppImage"
ICON="$ROOT/assets/icons/pdf2anki.svg"

PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
PY_SHA="482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
TOOL_SHA="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"

fetch() { # url sha256 destination
  if ! echo "$2  $3" | sha256sum -c --status >/dev/null 2>&1; then
    curl -fL --retry 3 -o "$3" "$1"
    echo "$2  $3" | sha256sum -c --status || { echo "ERROR: checksum mismatch: $3"; exit 1; }
  fi
}

[[ -f "$ROOT/app.py" && -f "$ICON" ]] || { echo "ERROR: run this from the repository"; exit 1; }
for tool in curl sha256sum file; do
  command -v "$tool" >/dev/null || { echo "ERROR: please install '$tool'"; exit 1; }
done
mkdir -p "$CACHE"
rm -rf "$APPDIR" "$OUT"
mkdir -p "$APPDIR/opt/PDF2Anki"

echo "==> Bundling Python"
fetch "$PY_URL" "$PY_SHA" "$CACHE/python.tar.gz"
tar -xzf "$CACHE/python.tar.gz" -C "$APPDIR/opt/PDF2Anki"   # creates python/
PY="$APPDIR/opt/PDF2Anki/python/bin/python3"

echo "==> Installing the app and its dependencies"
"$PY" -I -m pip install --quiet --disable-pip-version-check "$ROOT"
cp "$ROOT/app.py" "$APPDIR/opt/PDF2Anki/app.py"

cat > "$APPDIR/opt/PDF2Anki/launch.py" <<'PY'
"""Start Streamlit on this computer only, on a free port, and open the browser."""

import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

# Optional keys file. Variables already set in the environment win.
config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
load_dotenv(config_home / "pdf2anki" / ".env")


def free_port() -> int:
    for port in range(8501, 8521):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise SystemExit("No free port between 8501 and 8520.")


def open_browser(port: int) -> None:
    for _ in range(120):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.5)
    else:
        return
    subprocess.run(["xdg-open", f"http://127.0.0.1:{port}"], check=False)


port = free_port()
print(f"PDF2Anki: http://127.0.0.1:{port}  (Ctrl+C to stop)", flush=True)
if not os.environ.get("PDF2ANKI_NO_BROWSER"):
    threading.Thread(target=open_browser, args=(port,), daemon=True).start()

from streamlit.web.cli import main  # noqa: E402

sys.argv = [
    "streamlit",
    "run",
    str(Path(__file__).with_name("app.py")),
    "--global.developmentMode=false",
    "--server.headless=true",
    "--server.address=127.0.0.1",
    f"--server.port={port}",
    "--server.fileWatcherType=none",
    "--browser.gatherUsageStats=false",
]
sys.exit(main())
PY

cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "$0")")"
# -I ignores PYTHONPATH, PYTHONHOME and packages installed in your home folder.
exec "$HERE/opt/PDF2Anki/python/bin/python3" -I "$HERE/opt/PDF2Anki/launch.py" "$@"
EOF
chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/PDF2Anki.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=PDF2Anki
Comment=Generate MCQs from PDF files
Exec=PDF2Anki
Icon=PDF2Anki
Categories=Education;
Terminal=true
EOF
cp "$ICON" "$APPDIR/PDF2Anki.svg"
ln -s PDF2Anki.svg "$APPDIR/.DirIcon"

echo "==> Checking the bundle"
"$PY" -I -c "import anthropic, google.genai, genanki, keyring, pymupdf, secretstorage, streamlit, pdf2anki.gemini_client, pdf2anki.key_store"

echo "==> Building the AppImage"
fetch "$TOOL_URL" "$TOOL_SHA" "$CACHE/appimagetool"
chmod +x "$CACHE/appimagetool"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$CACHE/appimagetool" "$APPDIR" "$OUT"

echo "==> Done: $OUT"
