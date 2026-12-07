"""Simulated set-top boxes that send diagnostic reports to the ingest API.

Each run gets a token with the OAuth2 client-credentials grant, then posts --count reports,
each with its own Idempotency-Key. --replay re-sends the first report with the same key to
show that a retry does not create a second report.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx

SCENARIOS = [
    ("video", "high", "Playback stalls after HDMI resolution change", "Decoder underflow 3 s after switching 2160p to 1080p."),
    ("remote", "medium", "Remote unpaired after standby", "BLE bond lost on resume; IR fallback active."),
    ("network", "high", "Wi-Fi drops every 20 minutes", "WPA3 rekey fails on 5 GHz; DHCP renew succeeds after reconnect."),
    ("update", "critical", "OTA update fails at 87%", "Signature check failed on the system partition."),
    ("crash", "high", "Launcher crashed on boot", "ANR in input dispatch after first-time setup."),
    ("other", "low", "Clock drifts by 2 minutes a day", "NTP sync disabled by operator profile."),
]
OPERATORS = ["op-uk-1", "op-de-2", "op-mx-1", "op-ae-1"]


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        sys.exit(f"environment variable {name} is required")
    return value


def get_token(client: httpx.Client, token_url: str, client_id: str, secret: str, attempts: int = 30) -> str:
    for attempt in range(1, attempts + 1):
        try:
            response = client.post(token_url, data={"grant_type": "client_credentials"}, auth=(client_id, secret))
            response.raise_for_status()
            return response.json()["access_token"]
        except httpx.HTTPError as exc:
            if attempt == attempts:
                raise
            print(f"waiting for Keycloak ({attempt}/{attempts}): {exc}")
            time.sleep(2)
    raise RuntimeError("unreachable")


def make_report(index: int) -> dict:
    category, severity, summary, details = random.choice(SCENARIOS)
    return {
        "device_id": f"stb-{random.randint(1, 500):05d}",
        "firmware_version": random.choice(["14.2.7", "14.3.0", "15.0.1"]),
        "category": category,
        "severity": severity,
        "summary": summary,
        "details": details,
        "attributes": {"operator": random.choice(OPERATORS), "sequence": str(index)},
        "occurred_at": (datetime.now(timezone.utc) - timedelta(seconds=random.randint(5, 600))).isoformat(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--replay", action="store_true", help="re-send the first report with the same Idempotency-Key")
    parser.add_argument("--interval", type=float, default=0.3, help="seconds between reports")
    args = parser.parse_args()

    ingest_url = env("INGEST_URL", "http://localhost:18000").rstrip("/")
    with httpx.Client(timeout=10) as client:
        token = get_token(client, env("TOKEN_URL"), env("CLIENT_ID", "device-sim"), env("CLIENT_SECRET"))
        headers = {"Authorization": f"Bearer {token}"}
        first: tuple[str, dict] | None = None
        for index in range(1, args.count + 1):
            key, body = str(uuid.uuid4()), make_report(index)
            response = client.post(f"{ingest_url}/v1/reports", json=body, headers={**headers, "Idempotency-Key": key})
            response.raise_for_status()
            report = response.json()
            first = first or (key, body)
            print(f"{response.status_code} {report['id']} {report['device_id']} [{report['severity']}] {report['summary']} -> {report['status']}")
            time.sleep(args.interval)

        if args.replay and first:
            key, body = first
            response = client.post(f"{ingest_url}/v1/reports", json=body, headers={**headers, "Idempotency-Key": key})
            print(f"replay with the same Idempotency-Key -> {response.status_code} {response.json()['id']} (no new report)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
