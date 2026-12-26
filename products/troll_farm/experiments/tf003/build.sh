#!/bin/bash
set -eu
cd "$(dirname "$0")"
out=../../../../build/tf003
mkdir -p "$out"
flags=(-std=c++17 -Wall -Wextra -Wpedantic)
g++ "${flags[@]}" -O2 candidate.cpp -o "$out/candidate"
g++ "${flags[@]}" -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
    -fno-omit-frame-pointer candidate.cpp -o "$out/sanitized"
for target in replay mechanics bench diagnose; do
    g++ "${flags[@]}" -O2 "$target.cpp" -lcrypto -o "$out/$target"
done
