#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
export CR012_BUILD_DIR="$PWD/../../../../build/cr013/tests"
mkdir -p "$CR012_BUILD_DIR"
flags=(-std=c++17 -Wall -Wextra -Wpedantic -Werror)
"${CXX:-g++}" "${flags[@]}" -O2 test.cpp -o "$CR012_BUILD_DIR/mine_test"
"$CR012_BUILD_DIR/mine_test"
"${CXX:-g++}" "${flags[@]}" -O1 -g -fsanitize=address,undefined \
    -fno-sanitize-recover=all -fno-omit-frame-pointer test.cpp -o "$CR012_BUILD_DIR/mine_san"
"$CR012_BUILD_DIR/mine_san"
bash ../cr012/tests/run_all_tests.sh "$PWD/candidate.cpp"
python3 ../cr012/test_compare.py
python3 test_experiment.py
