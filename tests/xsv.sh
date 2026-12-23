#!/bin/sh
# Builds xsv 0.13.0 from its source, to compare with.
#
#   tests/xsv.sh DIR          puts the program at DIR/xsv
#   tests/xsv.sh DIR BSV      runs xsv's own tests, but with BSV in the place of xsv
#
# Needs git and Rust. Set RUSTUP_TOOLCHAIN=1.52.1 for a program that acts like the one xsv released.
# Built with a newer Rust it writes -0 instead of 0, and it sorts NaN in another order.
set -eu

commit=2b4cbaa0eecf7b507a612632fe00289b1b358c15
mkdir -p "$1"
dir=$(cd "$1" && pwd)
src=$dir/source
if [ ! -d "$src/src" ]; then
    git init -q "$src"
    git -C "$src" fetch -q --depth 1 https://github.com/BurntSushi/xsv "$commit"
    git -C "$src" -c advice.detachedHead=false checkout -q FETCH_HEAD
fi
export CARGO_TARGET_DIR="$dir/target"
export CARGO_TARGET_AARCH64_APPLE_DARWIN_LINKER="$(cd "$(dirname "$0")" && pwd)/link.sh"

if [ $# = 1 ]; then
    [ -x "$dir/xsv" ] && exit
    cargo build --release --locked --manifest-path "$src/Cargo.toml"
    cp "$dir/target/release/xsv" "$dir/xsv"
    exit
fi

bsv=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
tests=$(cargo test --no-run --locked --message-format=json --manifest-path "$src/Cargo.toml" | sed -n 's/.*"executable":"\([^"]*tests-[^"]*\)".*/\1/p' | tail -1)
[ -x "$tests" ] || { echo "xsv's tests weren't built" >&2; exit 1; }
# They run the program that is next to them.
rm -rf "$dir/suite"
mkdir "$dir/suite"
cp "$tests" "$dir/suite/tests"
cp "$bsv" "$dir/suite/xsv"
cd "$src"
"$dir/suite/tests"
