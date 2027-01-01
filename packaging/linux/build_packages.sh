#!/usr/bin/env bash
# Builds .deb, .rpm, Arch package and AUR metadata for a release.
# Usage: packaging/linux/build_packages.sh VERSION
set -euo pipefail
cd "$(dirname "$0")/../.."
VERSION="${1:?usage: build_packages.sh VERSION}"
VERSION="${VERSION#v}"
PKG="agents-chat-list-manager"
BIN="agentchatmanager"
REPO="agents-chat-list-manager"
BIN_SRC="dist/${BIN}"
DESKTOP="packaging/linux/${PKG}.desktop"
ICON_SRC="app/ui/logo.png"
LICENSE_SRC="LICENSE"
AUR_LICENSE_SRC="packaging/linux/LICENSE.aur"
if [ ! -x "$BIN_SRC" ]; then
    echo "error: missing $BIN_SRC (run ./build.sh first)" >&2
    exit 1
fi
OUT="dist/packages"
rm -rf "$OUT"
mkdir -p "$OUT"
SHA256="$(sha256sum "$BIN_SRC" | awk '{print $1}')"
ICON_SHA256="$(sha256sum "$ICON_SRC" | awk '{print $1}')"
LICENSE_SHA256="$(sha256sum "$LICENSE_SRC" | awk '{print $1}')"
SOURCE_URL="https://github.com/gerstavros/${REPO}/releases/download/v${VERSION}/${BIN}"

# ---- .deb ----
DEB_DIR="$(mktemp -d)"
trap 'rm -rf "$DEB_DIR" "${RPM_TOP:-}"' EXIT
install -Dm755 "$BIN_SRC" "$DEB_DIR/usr/bin/${BIN}"
install -Dm644 "$DESKTOP" "$DEB_DIR/usr/share/applications/${PKG}.desktop"
install -Dm644 "$ICON_SRC" "$DEB_DIR/usr/share/icons/hicolor/512x512/apps/${PKG}.png"
install -Dm644 "$LICENSE_SRC" "$DEB_DIR/usr/share/doc/${PKG}/LICENSE"
mkdir -p "$DEB_DIR/usr/share/doc/${PKG}"
cat > "$DEB_DIR/usr/share/doc/${PKG}/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: ${PKG}
Upstream-Contact: GerStavros <contact@gerstavros.com>
Source: https://github.com/gerstavros/${REPO}

Files: *
Copyright: 2026-2027 GerStavros <contact@gerstavros.com>
License: GPL-3.0-or-later

License: GPL-3.0-or-later
 The complete text of the GNU General Public License version 3 is installed at
 /usr/share/doc/${PKG}/LICENSE.
EOF
mkdir -p "$DEB_DIR/DEBIAN"
cat > "$DEB_DIR/DEBIAN/control" <<EOF
Package: ${PKG}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: GerStavros <contact@gerstavros.com>
Depends: libc6, libx11-6, libxext6, libxft2, libfontconfig1, zstd
Description: AI Agents Chat List Manager - desktop GUI for AI coding agent conversations
 Unified conversation list, search, transcript viewer, rename, copy,
 delete and export for Claude Code, Codex, Qwen Code, codewhale-tui,
 opencode and Zed.
EOF
dpkg-deb --root-owner-group --build "$DEB_DIR" "$OUT/${PKG}_${VERSION}_amd64.deb"
rm -rf "$DEB_DIR"

# ---- .rpm ----
RPM_TOP="$(mktemp -d)"
mkdir -p "$RPM_TOP"/{BUILD,RPMS,SOURCES,SPECS,SRPMS,BUILDROOT}
SPEC="$RPM_TOP/SPECS/${PKG}.spec"
cat > "$SPEC" <<EOF
%global debug_package %{nil}
Name: ${PKG}
Version: ${VERSION}
Release: 1
Summary: AI Agents Chat List Manager
License: GPL-3.0-or-later
Packager: GerStavros <contact@gerstavros.com>
BuildArch: x86_64
AutoReqProv: no
Requires: glibc, libX11, libXext, libXft, fontconfig, zstd
%description
AI Agents Chat List Manager - desktop GUI to browse, search, view, rename, copy, delete and export conversations from Claude Code, Codex, Qwen Code, codewhale-tui, opencode and Zed.
%install
mkdir -p %{buildroot}/usr/bin %{buildroot}/usr/share/applications %{buildroot}/usr/share/icons/hicolor/512x512/apps %{buildroot}/usr/share/licenses/${PKG}
install -m 755 ${PWD}/${BIN_SRC} %{buildroot}/usr/bin/${BIN}
install -m 644 ${PWD}/${DESKTOP} %{buildroot}/usr/share/applications/${PKG}.desktop
install -m 644 ${PWD}/${ICON_SRC} %{buildroot}/usr/share/icons/hicolor/512x512/apps/${PKG}.png
install -m 644 ${PWD}/${LICENSE_SRC} %{buildroot}/usr/share/licenses/${PKG}/LICENSE
%files
/usr/bin/${BIN}
/usr/share/applications/${PKG}.desktop
/usr/share/icons/hicolor/512x512/apps/${PKG}.png
/usr/share/licenses/${PKG}/LICENSE
EOF
rpmbuild --define "_topdir $RPM_TOP" -bb "$SPEC" >/dev/null
cp "$RPM_TOP/RPMS/x86_64/${PKG}-${VERSION}-1.x86_64.rpm" "$OUT/"
rm -rf "$RPM_TOP"
RPM_TOP=""

# ---- Arch package ----
bash packaging/linux/build_arch_pkg.sh "$VERSION" "$BIN_SRC"

# ---- AUR (binary package) PKGBUILD + .SRCINFO ----
sed -e "s|@PKGVER@|${VERSION}|g" \
    -e "s|@SOURCE_URL@|${SOURCE_URL}|g" \
    -e "s|@SHA256@|${SHA256}|g" \
    -e "s|@ICON_SHA256@|${ICON_SHA256}|g" \
    -e "s|@LICENSE_SHA256@|${LICENSE_SHA256}|g" \
    packaging/linux/PKGBUILD.aur.in > "$OUT/PKGBUILD"
cp "$ICON_SRC" "$OUT/agents-chat-list-manager.png"
cp "$AUR_LICENSE_SRC" "$OUT/LICENSE"
cp "$LICENSE_SRC" "$OUT/GPL-3.0-or-later.txt"
cat > "$OUT/.SRCINFO" <<EOF
pkgbase = ${PKG}-bin
	pkgdesc = Desktop GUI to browse, search, rename and export AI coding agent conversations
	pkgver = ${VERSION}
	pkgrel = 1
	url = https://github.com/gerstavros/${REPO}
	arch = x86_64
	license = GPL-3.0-or-later
	depends = hicolor-icon-theme
	depends = zstd
	provides = ${PKG}
	conflicts = ${PKG}
	options = !strip
	source_x86_64 = agentchatmanager-${VERSION}::${SOURCE_URL}
	source_x86_64 = agents-chat-list-manager.png
	source_x86_64 = GPL-3.0-or-later.txt
	sha256sums_x86_64 = ${SHA256}
	sha256sums_x86_64 = ${ICON_SHA256}
	sha256sums_x86_64 = ${LICENSE_SHA256}

pkgname = ${PKG}-bin
EOF
tar -czf "$OUT/${PKG}-bin-${VERSION}.aur.tar.gz" -C "$OUT" PKGBUILD .SRCINFO LICENSE GPL-3.0-or-later.txt agents-chat-list-manager.png
rm -f "$OUT/PKGBUILD" "$OUT/.SRCINFO" "$OUT/LICENSE" "$OUT/GPL-3.0-or-later.txt" "$OUT/agents-chat-list-manager.png"
echo "Packages built in $OUT:"
ls -lh "$OUT"
