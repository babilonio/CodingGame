#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
build=${CR012_BUILD_DIR:-/tmp/opencode/cr012-tests-build}
cxx=${CXX:-g++}

if [[ $# -gt 0 ]]; then
    candidate=$1
elif [[ -f "$here/../candidate.cpp" ]]; then
    candidate="$here/../candidate.cpp"
else
    candidate="$here/../../cr011/r11/candidate.cpp"
fi
if [[ ! -f "$candidate" ]]; then
    echo "candidate source not found: $candidate" >&2
    exit 1
fi
candidate=$(cd "$(dirname "$candidate")" && pwd)/$(basename "$candidate")
echo "[candidate] source: $candidate"

mkdir -p "$build/smoke"
cand_macro="-DCR012_CANDIDATE_FILE=\"$candidate\""

run_modes() {
    local suffix=$1
    local opt=$2
    shift 2
    local san_flags=("$@")
    for mode in 0 1 2; do
        local bin="$build/smoke/candidate_smoke_${suffix}_mode${mode}"
        echo "[candidate] build mode=$mode ($suffix)"
        "$cxx" -std=c++17 "$opt" -Wall -Wextra -Wpedantic -Werror \
            "${san_flags[@]}" \
            "-DCR012_MODE=$mode" "$cand_macro" \
            "$here/candidate_smoke.cpp" -o "$bin"
        "$bin"
        "$bin" --signature > "$build/smoke/signature_${suffix}_mode${mode}.txt"
    done
    for other in 1 2; do
        local base="$build/smoke/signature_${suffix}_mode0.txt"
        local cur="$build/smoke/signature_${suffix}_mode${other}.txt"
        if ! cmp -s "$base" "$cur"; then
            echo "training invariance FAIL: mode0 vs mode${other} ($suffix)" >&2
            diff -u "$base" "$cur" || true
            exit 1
        fi
    done
    echo "[candidate] training signature identical across modes 0/1/2 ($suffix)"
}

run_modes strict -O2
if [[ "${CR012_NO_SANITIZER:-0}" != "1" ]]; then
    run_modes san -O1 -g -fsanitize=address,undefined \
        -fno-sanitize-recover=all -fno-omit-frame-pointer
fi
