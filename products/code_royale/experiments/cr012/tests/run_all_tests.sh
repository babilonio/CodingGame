#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
bash "$here/run_mechanics_tests.sh"
bash "$here/run_candidate_smoke.sh" "$@"
