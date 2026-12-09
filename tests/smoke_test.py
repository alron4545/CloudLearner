"""Post-deployment smoke test: checks the LIVE app in Azure.

Run by the deploy pipeline after every deployment, or by hand:

    BASE_URL=https://<your-app>.azurecontainerapps.io python tests/smoke_test.py

It retries for a while because Container Apps can scale to zero, so the first
request may wait for a fresh copy of the app to start ("cold start").
"""

from __future__ import annotations

import os
import sys
import time

import requests

BASE_URL = os.environ.get("BASE_URL", "").rstrip("/")
EXPECTED_VERSION = os.environ.get("EXPECTED_VERSION")


def wait_for(path: str, attempts: int = 20, delay: float = 6.0) -> requests.Response:
    last_error = None
    for i in range(1, attempts + 1):
        try:
            resp = requests.get(f"{BASE_URL}{path}", timeout=15)
            if resp.status_code == 200:
                return resp
            last_error = f"HTTP {resp.status_code}"
        except requests.RequestException as err:
            last_error = str(err)
        print(f"  {path}: attempt {i}/{attempts} failed ({last_error}), retrying...")
        time.sleep(delay)
    raise SystemExit(f"FAIL {path}: {last_error}")


def main() -> int:
    if not BASE_URL.startswith("https://"):
        print("Set BASE_URL to the app's https:// address")
        return 2

    checks = []

    health = wait_for("/healthz").json()
    checks.append(("/healthz says ok", health.get("status") == "ok"))
    if EXPECTED_VERSION:
        # Wait until the new revision is the one answering.
        for _ in range(20):
            if health.get("version") == EXPECTED_VERSION:
                break
            time.sleep(6)
            health = wait_for("/healthz").json()
        checks.append((f"running version {EXPECTED_VERSION}", health.get("version") == EXPECTED_VERSION))

    ready = wait_for("/readyz").json()
    checks.append(("/readyz can reach Table Storage", ready.get("storage") is True))

    home = wait_for("/")
    checks.append(("home page renders", "THE VAULT" in home.text))
    checks.append(("jargon is highlighted", 'class="jargon"' in home.text))
    checks.append(("security headers present", "default-src 'self'" in home.headers.get("Content-Security-Policy", "")))
    checks.append(("served over HTTPS", home.url.startswith("https://")))

    glossary = wait_for("/jargon-buster")
    checks.append(("Jargon Buster page renders", "Scary words" in glossary.text))

    failed = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        failed += not ok
    print(f"\n{len(checks) - failed}/{len(checks)} smoke checks passed against {BASE_URL}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
