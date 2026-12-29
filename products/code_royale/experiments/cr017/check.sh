#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export CR012_BUILD_DIR="$PWD/../../../../build/cr017/tests"
mkdir -p "$CR012_BUILD_DIR"
flags=(-std=c++17 -Wall -Wextra -Wpedantic -Werror)
# Compile the original mine tests against the new source in the build tree.
sed "s|#include \"candidate.cpp\"|#include \"$PWD/candidate.cpp\"|" ../cr013/test.cpp > "$CR012_BUILD_DIR/mine.cpp"
for src in selection.cpp test.cpp "$CR012_BUILD_DIR/mine.cpp"; do
    for mode in strict san; do
        opts=(-O2)
        if [[ $mode == san ]]; then
            opts=(-O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer)
        fi
        "${CXX:-g++}" "${flags[@]}" "${opts[@]}" -I../cr013 "$src" -o "$CR012_BUILD_DIR/unit"
        "$CR012_BUILD_DIR/unit"
    done
done
bash ../cr012/tests/run_all_tests.sh "$PWD/candidate.cpp"
