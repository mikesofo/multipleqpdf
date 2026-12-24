#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_NAME="PDF2Anki"
APPDIR="$ROOT/AppDir"
APPIMAGE_OUT="$ROOT/${APP_NAME}-x86_64.AppImage"
APPIMAGETOOL="$ROOT/appimagetool-x86_64.AppImage"
ICON_SRC="$ROOT/assets/icons/pdf2anki.svg"

echo "==> Checking requirements"
[[ -d "$ROOT/.venv" ]] || { echo "ERROR: Missing virtual environment: $ROOT/.venv"; exit 1; }
[[ -f "$ROOT/app.py" ]] || { echo "ERROR: Missing app.py: $ROOT/app.py"; exit 1; }
[[ -f "$ICON_SRC" ]] || { echo "ERROR: Missing icon: $ICON_SRC"; exit 1; }

echo "==> Cleaning previous build"
rm -rf "$APPDIR" "$APPIMAGE_OUT"

echo "==> Creating AppDir layout"
mkdir -p "$APPDIR/usr/bin"
mkdir -p "$APPDIR/usr/share/applications"
mkdir -p "$APPDIR/usr/share/icons/hicolor/scalable/apps"
mkdir -p "$APPDIR/opt/$APP_NAME"

echo "==> Copying application files"
cp "$ROOT/app.py" "$APPDIR/opt/$APP_NAME/app.py"
cp -a "$ROOT/.venv" "$APPDIR/opt/$APP_NAME/.venv"

cat > "$APPDIR/opt/$APP_NAME/run.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

APP_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$APP_ROOT/.venv/bin/activate"

export STREAMLIT_SERVER_HEADLESS=true
export STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

python -m streamlit run "$APP_ROOT/app.py" \
  --server.headless true \
  --server.port 8501 \
  --browser.gatherUsageStats false &
STREAMLIT_PID=$!

for _ in $(seq 1 60); do
  if python - <<'PY'
import socket
s = socket.socket()
s.settimeout(0.2)
try:
    s.connect(("127.0.0.1", 8501))
    raise SystemExit(0)
except OSError:
    raise SystemExit(1)
finally:
    s.close()
PY
  then
    xdg-open "http://localhost:8501" >/dev/null 2>&1 || true
    break
  fi
  sleep 0.5
done

wait "$STREAMLIT_PID"
EOF

chmod +x "$APPDIR/opt/$APP_NAME/run.sh"

cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
exec "$HERE/opt/PDF2Anki/run.sh" "$@"
EOF

chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/${APP_NAME}.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=PDF2Anki
Comment=Generate MCQs from PDF files
Exec=PDF2Anki
Icon=PDF2Anki
Categories=Office;Education;Utility;
Terminal=true
EOF

cp "$APPDIR/${APP_NAME}.desktop" "$APPDIR/usr/share/applications/${APP_NAME}.desktop"
cp "$ICON_SRC" "$APPDIR/${APP_NAME}.svg"
cp "$ICON_SRC" "$APPDIR/usr/share/icons/hicolor/scalable/apps/${APP_NAME}.svg"
ln -sf "${APP_NAME}.svg" "$APPDIR/.DirIcon"

echo "==> Fetching appimagetool if needed"
if [[ ! -f "$APPIMAGETOOL" ]]; then
  curl -L \
    -o "$APPIMAGETOOL" \
    https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-x86_64.AppImage
fi

chmod +x "$APPIMAGETOOL"

echo "==> Building AppImage"
ARCH=x86_64 "$APPIMAGETOOL" "$APPDIR" "$APPIMAGE_OUT"

echo "==> Build complete"
echo "$APPIMAGE_OUT"
