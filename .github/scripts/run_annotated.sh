#!/usr/bin/env bash
# Runs a CI command; if it fails, raises its key output lines as a GitHub annotation.
# Annotations are readable on the run page and through the public checks API, without
# downloading the job log.
# Usage: .github/scripts/run_annotated.sh "<title>" <command> [args...]
set -uo pipefail
title=$1
shift
log=$(mktemp)

"$@" 2>&1 | tee "$log"
status=${PIPESTATUS[0]}
[[ $status -eq 0 ]] && exit 0

python3 - "$title" "$log" <<'PY'
import sys

title, path = sys.argv[1], sys.argv[2]
lines = [line.rstrip() for line in open(path, errors="replace") if line.strip()]
keys = ("FAILED", "AssertionError", "Exception", "was violated", "What went wrong", "Could not",
        "error:", "Error:", "BROKEN", "failed", "assert ")
picked = [line for line in lines if any(key in line for key in keys)][-60:]
message = "\n".join(picked + ["--- last lines ---"] + lines[-40:])[-60000:]
escape = lambda text: text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
print(f"::error title={escape(title).replace(',', ';').replace('::', ':')}::{escape(message)}")
PY
exit "$status"
