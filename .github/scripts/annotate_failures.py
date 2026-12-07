"""Turns e2e failures into GitHub Actions annotations.

Annotations show on the run summary and on pull requests, and are readable through the public
checks API, so a failure can be diagnosed without downloading the job log.
Usage (in CI, after a failed step): python3 .github/scripts/annotate_failures.py
"""

from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

NEWMAN_REPORT = Path("newman/newman-junit.xml")
SERVICES = ["ingest-api", "connector", "github-mock", "keycloak", "web-ui"]
MAX_ANNOTATIONS = 9  # GitHub keeps 10 error annotations per step


def escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")


def error(title: str, message: str) -> None:
    print(f"::error title={escape(title).replace(',', ';').replace('::', ':')}::{escape(message)}")


def newman_failures() -> list[tuple[str, str]]:
    if not NEWMAN_REPORT.exists():
        return []
    failures = []
    for case in ET.parse(NEWMAN_REPORT).iter("testcase"):
        for failure in case.findall("failure"):
            message = failure.get("message") or (failure.text or "").strip()
            failures.append((f"Newman: {case.get('classname', '')} / {case.get('name', '')}", message[:2000]))
    return failures


def service_logs(service: str, lines: int = 40) -> str:
    """The service's last log lines, without stack-trace frames, which would crowd out the messages."""
    result = subprocess.run(
        ["docker", "compose", "logs", "--no-color", "--no-log-prefix", "--tail", "400", service],
        capture_output=True,
        text=True,
        check=False,
    )
    kept = [
        line
        for line in (result.stdout + result.stderr).splitlines()
        if line.strip() and not line.lstrip().startswith(("at ", "... ")) and "~[" not in line
    ]
    return "\n".join(kept[-lines:])


def main() -> None:
    budget = MAX_ANNOTATIONS
    for title, message in newman_failures()[:4]:
        error(title, message)
        budget -= 1
    for service in SERVICES[:budget]:
        logs = service_logs(service)
        if logs:
            error(f"Last log lines: {service}", logs[-6000:])


if __name__ == "__main__":
    main()
