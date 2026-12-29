#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
build=${CR012_BUILD_DIR:-/tmp/opencode/cr012-tests-build}
cxx=${CXX:-g++}
mkdir -p "$build"

echo "[mechanics] strict C++17 build"
"$cxx" -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
    "$here/mechanics_regression_test.cpp" \
    -o "$build/mechanics_regression_test"
"$build/mechanics_regression_test"

if [[ "${CR012_NO_SANITIZER:-0}" != "1" ]]; then
    echo "[mechanics] ASan+UBSan build"
    "$cxx" -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror \
        -fsanitize=address,undefined -fno-sanitize-recover=all \
        -fno-omit-frame-pointer \
        "$here/mechanics_regression_test.cpp" \
        -o "$build/mechanics_regression_test_san"
    "$build/mechanics_regression_test_san"
fi
