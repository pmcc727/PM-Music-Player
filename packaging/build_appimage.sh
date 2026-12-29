#!/usr/bin/env bash
# Build the PMMP AppImage (x86_64).
#
# Usage: packaging/build_appimage.sh
# Requires: appimagetool (set $APPTOOL or place it in PATH), a Debian/Ubuntu-like
#           host with python3.13 + the project venv (.venv).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$ROOT/dist"
APPDIR="$DIST/PMMP.AppDir"
VER="$(sed -n 's/.*__version__ = "\(.*\)".*/\1/p' "$ROOT/pmmp/__init__.py")"

# locate appimagetool (prefer an already-extracted copy to avoid FUSE)
APPTOOL="${APPTOOL:-}"
if [ -z "$APPTOOL" ]; then
    if [ -x /tmp/opencode/appimage/squashfs-root/AppRun ]; then
        APPTOOL=/tmp/opencode/appimage/squashfs-root/AppRun
    elif [ -x "$HOME/.cache/appimagetool/squashfs-root/AppRun" ]; then
        APPTOOL="$HOME/.cache/appimagetool/squashfs-root/AppRun"
    elif command -v appimagetool >/dev/null 2>&1; then
        APPTOOL=appimagetool
    else
        echo "appimagetool not found; see README" >&2
        exit 1
    fi
fi

echo "== PMMP $VER: assembling AppDir =="
rm -rf "$APPDIR"
mkdir -p "$APPDIR"/usr/lib/pmmp/bin \
         "$APPDIR"/usr/lib/pmmp/lib \
         "$APPDIR"/usr/share/pmmp \
         "$APPDIR"/usr/share/applications \
         "$APPDIR"/usr/share/icons/hicolor/512x512/apps \
         "$APPDIR"/usr/share/metainfo

PYVER="$(ls "$ROOT/.venv/lib")"          # e.g. python3.13
PYBIN="$ROOT/.venv/bin/$PYVER"

# --- python runtime -------------------------------------------------------
cp "/usr/bin/$PYVER" "$APPDIR/usr/lib/pmmp/bin/$PYVER"
if ldd "/usr/bin/$PYVER" | grep -q libpython; then
    cp /usr/lib/x86_64-linux-gnu/libpython"$PYVER".so.1.0 \
       "$APPDIR/usr/lib/pmmp/lib/" 2>/dev/null || true
fi

# stdlib + site-packages (PySide6, mutagen)
mkdir -p "$APPDIR/usr/lib/pmmp/lib/$PYVER/site-packages"
cp -a "/usr/lib/$PYVER/." "$APPDIR/usr/lib/pmmp/lib/$PYVER/"
rm -rf "$APPDIR/usr/lib/pmmp/lib/$PYVER/dist-packages" \
       "$APPDIR/usr/lib/pmmp/lib/$PYVER/test" \
       "$APPDIR/usr/lib/pmmp/lib/$PYVER/lib2to3" \
       "$APPDIR/usr/lib/pmmp/lib/$PYVER/idlelib" \
       "$APPDIR/usr/lib/pmmp/lib/$PYVER/tkinter" 2>/dev/null || true
for pkg in PySide6 mutagen shiboken6; do
    cp -a "$ROOT/.venv/lib/$PYVER/site-packages/$pkg" \
           "$APPDIR/usr/lib/pmmp/lib/$PYVER/site-packages/"
done
# dist-info dirs keep pip metadata consistent
cp -a "$ROOT/.venv/lib/$PYVER/site-packages/"*.dist-info \
      "$APPDIR/usr/lib/pmmp/lib/$PYVER/site-packages/" 2>/dev/null || true

# prune Qt modules/plugins PMMP does not use (keeps the AppImage small)
SP="$APPDIR/usr/lib/pmmp/lib/$PYVER/site-packages"
rm -rf "$SP"/PySide6/QtWebEngine* "$SP"/PySide6/Qt3D* "$SP"/PySide6/QtCharts* \
       "$SP"/PySide6/QtScxml* "$SP"/PySide6/QtQml* "$SP"/PySide6/QtQuick* \
       "$SP"/PySide6/QtBluetooth* "$SP"/PySide6/QtNfc* "$SP"/PySide6/QtSerial* \
       "$SP"/PySide6/QtWebSockets* "$SP"/PySide6/QtHttpServer* "$SP"/PySide6/QtLocation* \
       "$SP"/PySide6/QtPosition* "$SP"/PySide6/QtSensors* "$SP"/PySide6/QtDataVisualization* \
       "$SP"/PySide6/Qt/plugins/qmltooling "$SP"/PySide6/Qt/plugins/designer \
       "$SP"/PySide6/Qt/plugins/geoservices "$SP"/PySide6/Qt/plugins/position \
       "$SP"/PySide6/Qt/plugins/sensors "$SP"/PySide6/Qt/plugins/texttospeech \
       "$SP"/PySide6/Qt/plugins/canbus "$SP"/PySide6/Qt/plugins/networkinformation \
       "$SP"/PySide6/Qt/plugins/sqldrivers "$SP"/PySide6/Qt/plugins/sceneparsers \
       "$SP"/PySide6/Qt/plugins/renderplugins "$SP"/PySide6/Qt/plugins/renderers \
       "$SP"/PySide6/Qt/plugins/vectorimageformats "$SP"/PySide6/Qt/plugins/assetimporters \
       "$SP"/PySide6/typesystems 2>/dev/null || true

# --- app code -------------------------------------------------------------
cp -a "$ROOT/pmmp" "$APPDIR/usr/share/pmmp/pmmp"
find "$APPDIR/usr/share/pmmp" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

# --- icon / desktop / AppRun ----------------------------------------------
QT_QPA_PLATFORM=offscreen "$ROOT/.venv/bin/python" "$ROOT/tools/make_icon.py" \
    "$APPDIR/usr/share/icons/hicolor/512x512/apps/pmmp.png" 512
cp "$APPDIR/usr/share/icons/hicolor/512x512/apps/pmmp.png" "$APPDIR/pmmp.png"

cat > "$APPDIR/pmmp.desktop" << EOF
[Desktop Entry]
Type=Application
Name=PMMP
GenericName=Music Player
Comment=PM-Music-Player - a modern, directory-based music player
Exec=AppRun
Icon=pmmp
Terminal=false
Categories=AudioVideo;Audio;AudioVideo;Player;Music;
Keywords=music;player;audio;mp3;flac;wav;ogg;opus;
StartupWMClass=PMMP
EOF
cp "$APPDIR/pmmp.desktop" "$APPDIR/usr/share/applications/pmmp.desktop"

cat > "$APPDIR/AppRun" << 'EOF'
#!/bin/sh
# PMMP launcher
HERE="$(dirname "$(readlink -f "$0")")"
export PYTHONHOME="$HERE/usr/lib/pmmp"
export PYTHONPATH="$HERE/usr/share/pmmp:$HERE/usr/lib/pmmp/lib/python3.13/site-packages"
export LD_LIBRARY_PATH="$HERE/usr/lib/pmmp/lib:${LD_LIBRARY_PATH:-}"
export PYTHONNOUSERSITE=1
exec "$HERE/usr/lib/pmmp/bin/python3.13" -P -m pmmp "$@"
EOF
chmod +x "$APPDIR/AppRun"

# --- build ----------------------------------------------------------------
OUT="$DIST/PMMP-${VER}-x86_64.AppImage"
echo "== building $OUT =="
ARCH=x86_64 "$APPTOOL" "$APPDIR" "$OUT"
echo "== done: $OUT ($(du -h "$OUT" | cut -f1)) =="