#!/usr/bin/env bash
# Build a .deb for PMMP from the same bundled layout the AppImage uses.
# Run packaging/build_appimage.sh first (it produces dist/PMMP.AppDir).
# Requires: dpkg-deb (Debian/Ubuntu).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$ROOT/dist"
APPDIR="$DIST/PMMP.AppDir"
VER="$(sed -n 's/.*__version__ = "\(.*\)".*/\1/p' "$ROOT/pmmp/__init__.py")"

# Package tools (rpmbuild in particular) reject absolute symlinks inside the
# payload; replace them with plain copies of their targets.
dereference_absolute_symlinks() {
  local root="$1" l t
  while IFS= read -r -d '' l; do
    t="$(readlink "$l")"
    case "$t" in
      /*) rm -f "$l"; cp -aL "$t" "$l" 2>/dev/null || true ;;
    esac
  done < <(find "$root" -type l -print0)
}

[ -d "$APPDIR" ] || { echo "run packaging/build_appimage.sh first" >&2; exit 1; }

STAGE="$DIST/deb-stage"
rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/usr/bin"

cat > "$STAGE/DEBIAN/control" << EOF
Package: pmmp
Version: $VER
Section: sound
Priority: optional
Architecture: amd64
License: GPL-3.0-only
Maintainer: PM-Music-Player <pmmp@localhost>
Description: PMMP - PM-Music-Player
 A modern, directory-based music player.
 Supports MP3, FLAC, WAV, OGG and OPUS. Library is organised by
 directories you add, not by albums.
EOF

cp -a "$APPDIR/usr/lib/pmmp" "$STAGE/usr/lib/"
cp -a "$APPDIR/usr/share/pmmp" "$STAGE/usr/share/"
cp -a "$APPDIR/usr/share/applications" "$STAGE/usr/share/" 2>/dev/null || true
cp -a "$APPDIR/usr/share/icons" "$STAGE/usr/share/" 2>/dev/null || true

PYVER="$(ls "$APPDIR/usr/lib/pmmp/bin" | grep -oE 'python3\.[0-9]+$' | head -1)"
[ -n "$PYVER" ] || PYVER="python3"
dereference_absolute_symlinks "$STAGE/usr"
cat > "$STAGE/usr/bin/pmmp" << EOF
#!/bin/sh
HERE="/usr"
export PYTHONHOME="\$HERE/lib/pmmp"
export PYTHONPATH="\$HERE/share/pmmp:\$HERE/lib/pmmp/lib/$PYVER/site-packages"
export LD_LIBRARY_PATH="\$HERE/lib/pmmp/lib:\${LD_LIBRARY_PATH:-}"
export PYTHONNOUSERSITE=1
exec "\$HERE/lib/pmmp/bin/$PYVER" -P -m pmmp "\$@"
EOF
chmod 755 "$STAGE/usr/bin/pmmp"

OUT="$DIST/pmmp_${VER}_amd64.deb"
dpkg-deb --build --root-owner-group "$STAGE" "$OUT"
echo "== done: $OUT ($(du -h "$OUT" | cut -f1)) =="