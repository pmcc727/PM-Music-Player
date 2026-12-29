#!/usr/bin/env bash
# Build an RPM for PMMP from the same bundled layout the AppImage uses.
# Run packaging/build_appimage.sh first (it produces dist/PMMP.AppDir).
# Requires: rpmbuild (rpm package on Debian/Ubuntu, rpm-build on Fedora/RHEL).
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

TOP="$DIST/rpm-top"
rm -rf "$TOP"
mkdir -p "$TOP"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}

# Stage the payload the same way the .deb script does.
STAGE="$DIST/rpm-stage"
rm -rf "$STAGE"
mkdir -p "$STAGE/usr/bin" "$STAGE/usr/lib" "$STAGE/usr/share/applications" \
         "$STAGE/usr/share/icons/hicolor/512x512/apps"
cp -a "$APPDIR/usr/lib/pmmp" "$STAGE/usr/lib/"
cp -a "$APPDIR/usr/share/pmmp" "$STAGE/usr/share/"
cp -a "$APPDIR/usr/share/applications/pmmp.desktop" "$STAGE/usr/share/applications/"
cp -a "$APPDIR/usr/share/icons/hicolor/512x512/apps/pmmp.png" \
      "$STAGE/usr/share/icons/hicolor/512x512/apps/"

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

cat > "$TOP/SPECS/pmmp.spec" << EOF
Name:           pmmp
Version:        $VER
Release:        1%{?dist}
Summary:        PMMP - PM-Music-Player, a modern directory-based music player
License:        GPL-3.0-only
BuildArch:      x86_64

%description
PMMP (PM-Music-Player) is a modern music player organised around the
directories you add rather than albums. Supports MP3, FLAC, WAV, OGG, OPUS.

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}/usr
cp -a "$STAGE/usr/." %{buildroot}/usr/

%files
/usr/lib/pmmp
/usr/share/pmmp
/usr/share/applications/pmmp.desktop
/usr/share/icons/hicolor/512x512/apps/pmmp.png
/usr/bin/pmmp

%changelog
EOF

rpmbuild --define "_topdir $TOP" -bb "$TOP/SPECS/pmmp.spec"
RPM="$(find "$TOP/RPMS" -name '*.rpm' -print | head -1)"
[ -n "$RPM" ] || { echo "rpm build produced no package" >&2; exit 1; }
OUT="$DIST/$(basename "$RPM")"
[ "$RPM" = "$OUT" ] || mv "$RPM" "$OUT"
echo "== done: $OUT ($(du -h "$OUT" | cut -f1)) =="