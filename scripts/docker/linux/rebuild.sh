#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
  --help|-h) echo "Usage: bash scripts/docker/linux/rebuild.sh"; exit 0 ;;
esac
if [[ $# -ne 0 ]]; then
  echo "Usage: bash scripts/docker/linux/rebuild.sh" >&2
  exit 2
fi
exec bash "$(dirname "${BASH_SOURCE[0]}")/start.sh" --build
