#!/bin/bash
set -eu
cd "$(dirname "$0")"
B=../../../../build/tf004
mkdir -p "$B"
flags=(-std=c++17 -Wall -Wextra -Wpedantic)
g++ "${flags[@]}" -O2 candidate.cpp -o "$B/candidate"
g++ "${flags[@]}" -O1 -g -no-pie -fsanitize=address,undefined -fno-sanitize-recover=all \
    -fno-omit-frame-pointer candidate.cpp -o "$B/sanitized"
g++ "${flags[@]}" -O3 -DCHALLENGER bench.cpp -lcrypto -o "$B/bench"
g++ "${flags[@]}" -O3 -DCHALLENGER diagnose.cpp -lcrypto -o "$B/diagnose"
g++ "${flags[@]}" -O2 ledger.cpp -lcrypto -o "$B/ledger"
for target in replay mechanics; do
    g++ "${flags[@]}" -O2 ../tf003/"$target".cpp -lcrypto -o "$B/$target"
done
