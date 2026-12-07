#!/usr/bin/env bash
# Sends reports from simulated devices, then shows where each one ended up.
# Usage: scripts/demo.sh [count]
set -euo pipefail
cd "$(dirname "$0")/.."

count=${1:-6}
docker compose run --rm --no-deps device-sim --count "$count" --replay

echo
echo "waiting for the connector to create tickets..."
sleep 8
docker compose logs --no-log-prefix --since 60s connector | grep -E "ReportListener|retrying" | sed -E 's/^.*(ReportListener|connector\.retry) *: //' || true
echo
echo "Open http://localhost:18000/ui to see the reports, and http://localhost:18090 to close an issue."
