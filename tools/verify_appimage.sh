#!/usr/bin/env bash
# Verify a built PMMP AppImage: launcher present, app boots, screenshot works.
set -euo pipefail
APP="${1:-/root/PM-Music/dist/PMMP-1.0.0-x86_64.AppImage}"
OUT="${2:-/tmp/opencode/verify_shot.png}"

echo "== $APP ($(du -h "$APP" | cut -f1))"
TMP="$(mktemp -d)"
cd "$TMP"
"$APP" --appimage-extract >/dev/null 2>&1
SQ="$TMP/squashfs-root"

echo "AppRun size: $(wc -c < "$SQ/AppRun") bytes (must be > 0)"
[ -s "$SQ/AppRun" ] || { echo "FAIL: empty AppRun"; exit 1; }
[ -s "$SQ/usr/lib/pmmp/lib/python3.13/runpy.py" ] || { echo "FAIL: no stdlib"; exit 1; }
[ -d "$SQ/usr/lib/pmmp/lib/python3.13/site-packages/PySide6" ] || { echo "FAIL: no PySide6"; exit 1; }

QT_QPA_PLATFORM=offscreen timeout 40 "$SQ/AppRun" --screenshot "$OUT" 2000 >/dev/null 2>&1 || true
if [ -s "$OUT" ]; then
    echo "OK: app booted and wrote $OUT ($(du -h "$OUT" | cut -f1))"
else
    echo "FAIL: app did not produce a screenshot"
    exit 1
fi
rm -rf "$TMP"