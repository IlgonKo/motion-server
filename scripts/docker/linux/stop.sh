#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
  --help|-h) echo "Usage: bash scripts/docker/linux/stop.sh"; exit 0 ;;
esac
if [[ $# -ne 0 ]]; then
  echo "Usage: bash scripts/docker/linux/stop.sh" >&2
  exit 2
fi

source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
cd "${PROJECT_ROOT}"
if [[ -f "${ENV_FILE}" ]]; then
  load_compose_environment
else
  COMPOSE=(docker compose -f "${COMPOSE_FILE}")
fi
"${COMPOSE[@]}" stop motion_server
"${COMPOSE[@]}" rm -f motion_server
echo "Stopped Motion Server container."
