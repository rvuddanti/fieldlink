#!/usr/bin/env bash
# Regenerates the README screenshots in docs/images with Playwright.
# Cleanest on a fresh stack:  scripts/down.sh --purge && scripts/up.sh && scripts/e2e.sh ui
# (the e2e run produces the Playwright report that is captured too), then run this script.
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p docs/images
scripts/demo.sh 8 > /dev/null
docker compose run --rm --no-deps \
  -e SCREENSHOTS=1 \
  -v "$PWD/docs/images:/e2e/out" \
  playwright --project screenshots --reporter=list
ls -1 docs/images
