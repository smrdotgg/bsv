#!/bin/sh
# Links a Rust program on macOS without the metadata that is in each Rust library. Rust 1.52 counts
# on the linker to skip it, but Apple's refuses such a file by now. (Rust goes by the name to tell
# what kind of linker this is.)
set -eu
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
n=0
for a do
    shift
    case $a in
    *.rlib)
        n=$((n + 1))
        cp "$a" "$dir/$n.rlib"
        chmod u+w "$dir/$n.rlib"
        if ar t "$dir/$n.rlib" | grep -qx lib.rmeta; then ar d "$dir/$n.rlib" lib.rmeta; fi
        a=$dir/$n.rlib
        ;;
    esac
    set -- "$@" "$a"
done
cc "$@"
