#!/usr/bin/env bash
# End-to-end tests against the running stack (scripts/up.sh), with the GitHub mock as the
# ticketing target:
#   1. the Postman collection with Newman (API contract, auth, idempotency, webhooks)
#   2. the Playwright suite in Chromium (operator sign-in and the report lifecycle in the UI)
# Playwright's HTML report and failure traces are written to e2e/artifacts/.
# Usage: scripts/e2e.sh [api|ui]
set -euo pipefail
cd "$(dirname "$0")/.."

what=${1:-all}
if [[ "$what" == all || "$what" == api ]]; then
  echo "==> API (Newman)"
  docker compose run --rm --no-deps newman
fi
if [[ "$what" == all || "$what" == ui ]]; then
  echo "==> UI (Playwright)"
  docker compose run --rm --no-deps playwright
fi
