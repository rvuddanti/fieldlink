#!/usr/bin/env bash
# Builds images and starts the stack, then waits until every service is healthy.
# Usage: scripts/up.sh [--no-build]
set -euo pipefail
cd "$(dirname "$0")/.."

[[ "${1:-}" == "--no-build" ]] || scripts/build.sh
docker compose up -d --no-build --wait --wait-timeout 300

cat <<EOF

FieldLink is running.
  Operator UI   http://localhost:18001         (operator / operator)
  API docs      http://localhost:18000/docs
  GitHub mock   http://localhost:18090         (close an issue to fire the webhook)
  Keycloak      http://localhost:18080         (admin / admin, realm "fieldlink")
  RabbitMQ      http://localhost:15673         (fieldlink / fieldlink)
  Connector     http://localhost:18081/actuator/health

Next:  scripts/demo.sh     # send reports from simulated devices
       scripts/e2e.sh      # Newman (API) and Playwright (UI) end-to-end tests
EOF
