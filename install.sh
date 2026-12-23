#!/bin/sh
# Installs bsv, or updates it:
#
#   curl -fsSL https://raw.githubusercontent.com/smrdotgg/bsv/main/install.sh | sh
#
# BSV_DIR is where to put it (~/.local/bin), BSV_VERSION which one to get (the latest).
set -eu

repo=https://github.com/smrdotgg/bsv

fail() {
    echo "bsv: $*" >&2
    exit 1
}

# What this machine runs, as in the names of the archives.
platform() {
    case "$(uname -s)-$(uname -m)" in
        Linux-x86_64 | Linux-amd64)
            if grep -qw avx2 /proc/cpuinfo && grep -qw bmi2 /proc/cpuinfo && grep -qw movbe /proc/cpuinfo; then echo linux-x64; else echo linux-x64-baseline; fi ;;
        Linux-aarch64 | Linux-arm64)
            if grep -qw asimddp /proc/cpuinfo; then echo linux-arm64; else echo linux-arm64-baseline; fi ;;
        Darwin-arm64) echo macos-arm64 ;;
        Darwin-x86_64)
            # An Intel shell can run on Apple silicon.
            if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ]; then echo macos-arm64; fi ;;
    esac
}

fetch() {
    if command -v curl >/dev/null; then curl -fsSL --retry 3 -o "$2" "$1"
    elif command -v wget >/dev/null; then wget -qO "$2" "$1"
    else fail "needs curl or wget"; fi
}

checksum() {
    if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1
}

# In a function, so that a download that breaks off runs nothing.
main() {
    name=$(platform)
    [ -n "$name" ] || fail "there is no build for $(uname -s) on $(uname -m). See $repo#build"
    dir=${BSV_DIR:-$HOME/.local/bin}
    if [ -n "${BSV_VERSION:-}" ]; then from=$repo/releases/download/v${BSV_VERSION#v}; else from=$repo/releases/latest/download; fi

    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    fetch "$from/bsv-$name.tar.gz" "$tmp/bsv.tar.gz" || fail "can't download $from/bsv-$name.tar.gz"
    fetch "$from/SHA256SUMS" "$tmp/SHA256SUMS" || fail "can't download $from/SHA256SUMS"
    want=$(sed -n "s/^\([0-9a-f]*\)  bsv-$name.tar.gz\$/\1/p" "$tmp/SHA256SUMS")
    [ -n "$want" ] && [ "$(checksum "$tmp/bsv.tar.gz")" = "$want" ] || fail "the download is damaged: its checksum is wrong"
    tar -xzf "$tmp/bsv.tar.gz" -C "$tmp" bsv
    version=$("$tmp/bsv" --version 2>"$tmp/error" | head -1 | cut -d" " -f1) || true
    [ -n "$version" ] || fail "it doesn't run here: $(head -1 "$tmp/error"). It needs glibc 2.34 or later on Linux, and macOS 15 or later on a Mac"

    mkdir -p "$dir"
    # Replaces a running one safely.
    mv -f "$tmp/bsv" "$dir/.bsv.new" && mv -f "$dir/.bsv.new" "$dir/bsv"
    echo "Installed bsv $version in $dir"
    case ":$PATH:" in
        *":$dir:"*) ;;
        *) echo "That isn't on your PATH yet. Add this to your shell's startup file:"; echo "  export PATH=\"$dir:\$PATH\"" ;;
    esac
}

main
