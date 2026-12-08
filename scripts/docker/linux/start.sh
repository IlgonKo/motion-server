#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: bash scripts/docker/linux/start.sh [--build]"
}
BUILD_SERVER=0
for option in "$@"; do
  case "${option}" in
    --build) BUILD_SERVER=1 ;;
    --help|-h) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
load_compose_environment
cd "${PROJECT_ROOT}"

echo "Using env file: ${ENV_FILE}"
echo "Using compose env file: ${COMPOSE_ENV_FILE}"
grep -E '^(MOTION_SERVER_BACKEND|MOTION_SERVER_BUS|MOTION_SERVER_DEVICE_CONFIG_ROOT|PYSOEM_INTERFACE)=' "${COMPOSE_ENV_FILE}" || true

"${COMPOSE[@]}" config --quiet
if [[ "${BUILD_SERVER}" == "1" ]]; then
  echo "Building Motion Server image"
  "${COMPOSE[@]}" build motion_server
fi

echo "Starting Motion Server container"
if ! "${COMPOSE[@]}" up -d --no-build --force-recreate motion_server; then
  "${COMPOSE[@]}" logs --tail 50 motion_server >&2 || true
  exit 1
fi
"${COMPOSE[@]}" ps motion_server
echo "Logs: docker logs -f motion-server"
