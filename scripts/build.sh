#!/usr/bin/env bash
# Builds the application images with plain `docker build` (works without buildx).
set -euo pipefail
cd "$(dirname "$0")/.."

build() {
  local tag=$1 dockerfile=$2 context=$3
  echo "==> building $tag"
  docker build -q --target runtime -f "$dockerfile" -t "$tag" "$context" > /dev/null
}

build fieldlink/ingest-api:local  services/ingest-api/Dockerfile  .
build fieldlink/connector:local   services/connector/Dockerfile   .
build fieldlink/github-mock:local services/github-mock/Dockerfile services/github-mock
build fieldlink/device-sim:local  services/device-sim/Dockerfile  services/device-sim
echo "images built"
