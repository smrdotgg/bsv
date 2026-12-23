#!/bin/sh
# Builds xsv 0.13.0 from its source, to compare with.
#
#   tests/xsv.sh DIR          puts the program at DIR/xsv
#   tests/xsv.sh DIR BSV      runs xsv's own tests, but with BSV in the place of xsv
#
# Needs git and Rust.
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

if [ $# = 1 ]; then
    [ -x "$dir/xsv" ] && exit
    cargo build --release --locked --manifest-path "$src/Cargo.toml"
    cp "$dir/target/release/xsv" "$dir/xsv"
    exit
fi

cargo test --no-run --locked --manifest-path "$src/Cargo.toml"
# The tests run the program that is next to them.
rm -f "$dir/target/debug/xsv"
cp "$2" "$dir/target/debug/xsv"
for t in "$dir"/target/debug/deps/tests-*; do
    if [ -x "$t" ] && [ -f "$t" ]; then "$t"; fi
done
