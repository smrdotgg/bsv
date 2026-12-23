#!/bin/sh
# Gets the programs that bench.py compares with: their latest releases, and xsv and dsv from source.
#
#   bench/rivals.sh DIR
set -eu

mkdir -p "$1"
dir=$(cd "$1" && pwd)
here=$(cd "$(dirname "$0")" && pwd)

# fetch NAME URL SHA256 FILE: takes one file out of an archive.
fetch() {
    if [ -x "$dir/$1" ]; then return; fi
    tmp=$(mktemp -d)
    curl -fsSL --retry 5 -o "$tmp/archive" "$2"
    if command -v sha256sum >/dev/null; then sum=$(sha256sum "$tmp/archive"); else sum=$(shasum -a 256 "$tmp/archive"); fi
    [ "${sum%% *}" = "$3" ] || { echo "wrong checksum: $2" >&2; exit 1; }
    mkdir "$tmp/files"
    case "$2" in
        *.zip) unzip -q "$tmp/archive" "$4" -d "$tmp/files" ;;
        *) tar -xzf "$tmp/archive" -C "$tmp/files" ;;
    esac
    cp "$(find "$tmp/files" -type f -name "${4##*/}" | head -1)" "$dir/$1"
    chmod +x "$dir/$1"
    rm -rf "$tmp"
}

qsv=https://github.com/dathere/qsv/releases/download/30.0.0/qsv-30.0.0
xan=https://github.com/medialab/xan/releases/download/0.61.0/xan
zsv=https://github.com/liquidaty/zsv/releases/download/v1.4.4/zsv-1.4.4
csvtk=https://github.com/shenwei356/csvtk/releases/download/v0.39.0/csvtk
case "$(uname -s)-$(uname -m)" in
    Linux-x86_64)
        fetch qsv $qsv-x86_64-unknown-linux-gnu.zip a726a562d4e39452d01c5db43ec994fdeb4e71d3fe32a9404e18cdb96fa02866 qsv
        fetch xan $xan-x86_64-unknown-linux-gnu.tar.gz 5324bf4efbc9ebf3eaf8870842581b65d6ba14af11cfd24df84b0795d7bbba2a xan
        fetch zsv $zsv-amd64-linux-clang.tar.gz 7c4440a9d5da6053243c60c0758dd913dd6b3a5ede579defc5c6b76afc2d35f8 zsv
        fetch csvtk ${csvtk}_linux_amd64.tar.gz 8d7a4fa97f847098715431c9a3cb265b7ba0f0a74f154f4ec9abc4ec8ef751a9 csvtk ;;
    Linux-aarch64)
        # zsv has no build for this one.
        fetch qsv $qsv-aarch64-unknown-linux-gnu.zip 8b151e53852b9a2aac628098984be18fc25724daede37ba04e797e3fcd483d0b qsv
        fetch xan $xan-aarch64-unknown-linux-gnu.tar.gz db1c275787927ea33ab923cc2031293e29c6782c7157931a7c13451b2813d25b xan
        fetch csvtk ${csvtk}_linux_arm64.tar.gz d9d0ea8b822c565b634dbb240e686e653ebea0c7f4d92bc3588156f71957c3ba csvtk ;;
    Darwin-arm64)
        fetch qsv $qsv-aarch64-apple-darwin.zip 96c1af729e4415ae554fba3937995f5facabebc5efc2f35be975a04fda05c5ad qsv
        fetch xan $xan-aarch64-apple-darwin.tar.gz 2d04cf7f4edaefdb8a7ad87c0c4830327dedd7815bd51d7a4dc41590506ac21e xan
        fetch zsv $zsv-arm64-macosx-gcc.tar.gz 7b6359846742141361311c68b74ce80dd24c85f03df8b8361376fe48ccbd9222 zsv
        fetch csvtk ${csvtk}_darwin_arm64.tar.gz c7a93cc2701ee0469791df3f33647b468a21fcde4aa4220d48b810534bd9550c csvtk ;;
esac
if [ ! -x "$dir/xsv" ]; then
    "$here/../tests/xsv.sh" "$dir/.build"
    cp "$dir/.build/xsv" "$dir/xsv"
    rm -rf "$dir/.build"
fi
if [ ! -x "$dir/dsv" ]; then
    # Without Parquet, which has nothing to do with this and takes long to build.
    cargo install dsv --version 0.13.2 --locked --no-default-features --root "$dir/.dsv"
    cp "$dir/.dsv/bin/dsv" "$dir/dsv"
    rm -rf "$dir/.dsv"
fi
for p in xsv dsv qsv xan zsv csvtk; do
    [ ! -x "$dir/$p" ] || printf '%s: %s\n' "$p" "$("$dir/$p" $([ $p = csvtk ] || [ $p = zsv ] && echo version || echo --version) 2>/dev/null | head -1)"
done
