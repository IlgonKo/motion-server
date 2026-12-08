#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
load_compose_environment
cd "${PROJECT_ROOT}"
"${COMPOSE[@]}" run --rm --no-deps motion_server \
  python3 -B /workspace/diagnostics/list_pysoem_adapters.py
