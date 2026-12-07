#!/usr/bin/env bash
# Runs the Postman collection with Newman inside the compose network.
# Expects the stack to be up (scripts/up.sh) and the GitHub mock to be the ticketing target.
set -euo pipefail
cd "$(dirname "$0")/.."

docker compose run --rm --no-deps newman
