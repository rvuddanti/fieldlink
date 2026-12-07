#!/usr/bin/env bash
# Runs every unit and contract test suite inside Docker (the `test` build stages).
set -euo pipefail
cd "$(dirname "$0")/.."

run() {
  echo "==> $1"
  docker build -q --target "${4:-test}" -f "$2" "$3" > /dev/null
  echo "    passed"
}

run "ingest-api (pytest)"     services/ingest-api/Dockerfile  .
run "github-mock (pytest)"    services/github-mock/Dockerfile services/github-mock
run "connector (JUnit)"       services/connector/Dockerfile   .
run "web-ui (tsc + vite)"     web-ui/Dockerfile               web-ui    build
echo "all test suites passed"
