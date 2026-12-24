#!/usr/bin/env bash
set -euo pipefail

TAG="${1:-v1.0.0}"
APPIMAGE="${2:-PDF2Anki-x86_64.AppImage}"
TITLE="PDF2Anki ${TAG}"

if ! command -v gh >/dev/null 2>&1; then
  echo "ERROR: GitHub CLI (gh) is not installed."
  exit 1
fi

if [[ ! -f "$APPIMAGE" ]]; then
  echo "ERROR: AppImage not found: $APPIMAGE"
  exit 1
fi

if ! gh auth status >/dev/null 2>&1; then
  echo "ERROR: You are not logged into GitHub CLI."
  echo "Run: gh auth login"
  exit 1
fi

NOTES_FILE="$(mktemp)"
cat > "$NOTES_FILE" <<NOTES
Linux AppImage release.

Install and run:

chmod +x $(basename "$APPIMAGE")
./$(basename "$APPIMAGE")
NOTES

gh release create "$TAG" "$APPIMAGE" \
  --title "$TITLE" \
  --notes-file "$NOTES_FILE"

rm -f "$NOTES_FILE"

echo "Release created successfully:"
echo "  tag:   $TAG"
echo "  asset: $APPIMAGE"
