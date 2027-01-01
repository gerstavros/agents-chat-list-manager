#!/usr/bin/env bash
# Builds the prebuilt Arch package (.pkg.tar.zst) for the release.
# Uses host makepkg when available (Arch/Manjaro), otherwise an Arch Docker container.
set -euo pipefail
cd "$(dirname "$0")/../.."
VERSION="${1:?usage: build_arch_pkg.sh VERSION BINARY}"
BIN_SRC="${2:?usage: build_arch_pkg.sh VERSION BINARY}"
VERSION="${VERSION#v}"
PKG="agents-chat-list-manager"
BIN="agentchatmanager"
DESKTOP="agents-chat-list-manager.desktop"
OUT="dist/packages"
mkdir -p "$OUT"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp "$BIN_SRC" "$WORK/$BIN"
cp "packaging/linux/$DESKTOP" "$WORK/$DESKTOP"
cp "app/ui/logo.png" "$WORK/agents-chat-list-manager.png"
cp "LICENSE" "$WORK/LICENSE"
cat > "$WORK/PKGBUILD" <<EOF
pkgname=${PKG}-bin
pkgver=${VERSION}
pkgrel=1
pkgdesc="Desktop GUI to browse, search, rename and export AI coding agent conversations"
arch=('x86_64')
url="https://github.com/gerstavros/${PKG}"
license=('GPL-3.0-or-later')
depends=('hicolor-icon-theme' 'zstd')
provides=('${PKG}')
conflicts=('${PKG}')
options=('!strip')
source_x86_64=('${BIN}' '${DESKTOP}' 'agents-chat-list-manager.png' 'LICENSE')
sha256sums_x86_64=('SKIP' 'SKIP' 'SKIP' 'SKIP')

package() {
    install -Dm755 "\${srcdir}/${BIN}" "\${pkgdir}/usr/bin/${BIN}"
    install -Dm644 "\${srcdir}/${DESKTOP}" "\${pkgdir}/usr/share/applications/${PKG}.desktop"
    install -Dm644 "\${srcdir}/agents-chat-list-manager.png" "\${pkgdir}/usr/share/icons/hicolor/512x512/apps/${PKG}.png"
    install -Dm644 "\${srcdir}/LICENSE" "\${pkgdir}/usr/share/licenses/\${pkgname}/LICENSE"
}
EOF

if command -v makepkg >/dev/null 2>&1; then
    (cd "$WORK" && PKGEXT=.pkg.tar.zst makepkg -f --nodeps --noconfirm >/dev/null)
    cp "$WORK"/*.pkg.tar.zst "$OUT/"
elif command -v docker >/dev/null 2>&1; then
    HOST_UID="$(id -u)"
    HOST_GID="$(id -g)"
    docker run --rm \
        -e HOST_UID="$HOST_UID" -e HOST_GID="$HOST_GID" \
        -v "$WORK:/build" -w /build archlinux:latest bash -c '
        set -e
        pacman -Syu --noconfirm --needed base-devel zstd shadow >/dev/null
        groupadd -g "$HOST_GID" hostuser 2>/dev/null || true
        useradd -m -u "$HOST_UID" -g "$HOST_GID" builder
        chown -R "$HOST_UID:$HOST_GID" /build
        su builder -c "cd /build && PKGEXT=.pkg.tar.zst makepkg -f --nodeps --noconfirm" >/dev/null
    '
    cp "$WORK"/*.pkg.tar.zst "$OUT/"
else
    echo "error: neither makepkg nor docker is available to build the Arch package" >&2
    exit 1
fi
