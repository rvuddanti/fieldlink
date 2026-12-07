#!/usr/bin/env bash
# Stops the stack. --purge also deletes the database and queue volumes.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "${1:-}" == "--purge" ]]; then
  docker compose down -v --remove-orphans
else
  docker compose down --remove-orphans
fi
