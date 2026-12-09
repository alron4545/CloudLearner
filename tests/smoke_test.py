"""Post-deployment smoke test: checks the LIVE app in Azure.

Run by the deploy pipeline after every deployment, or by hand:

    BASE_URL=https://<your-app>.azurecontainerapps.io python tests/smoke_test.py

It retries for a while because Container Apps can scale to zero, so the first
request may wait for a fresh copy of the app to start ("cold start").
"""

from __future__ import annotations

import io
import os
import re
import secrets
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

    admin = requests.get(f"{BASE_URL}/admin/", timeout=15, allow_redirects=False)
    login_redirect = admin.status_code == 302 and "/admin/login" in admin.headers.get("Location", "")
    checks.append(("dashboard requires login", login_redirect))

    checks.extend(sandbox_round_trip())

    failed = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        failed += not ok
    print(f"\n{len(checks) - failed}/{len(checks)} smoke checks passed against {BASE_URL}")
    return 1 if failed else 0


def sandbox_round_trip() -> list[tuple[str, bool]]:
    """Upload a real photo through the live app to Blob Storage, read it back, then delete it.

    This proves the whole chain works in Azure: managed identity -> RBAC role ->
    private blob container -> Table Storage metadata.
    """
    from PIL import Image

    s = requests.Session()
    page = s.get(f"{BASE_URL}/sandbox/", timeout=20)
    # The page HTML-escapes the apostrophe, so match text without one.
    if "connected yet" in page.text:
        print("SKIP  sandbox round trip (blob storage not provisioned yet; run terraform apply)")
        return []

    def token(html: str) -> str:
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    username = f"ci-smoke-{secrets.token_hex(3)}"
    pin = f"{secrets.randbelow(10000):04d}"
    form = {"username": username, "pin": pin, "csrf_token": token(page.text)}
    s.post(f"{BASE_URL}/sandbox/enter", data=form, timeout=20)

    photo = io.BytesIO()
    Image.new("RGB", (64, 48), (43, 42, 107)).save(photo, format="PNG")
    page = s.get(f"{BASE_URL}/sandbox/", timeout=20)
    resp = s.post(
        f"{BASE_URL}/sandbox/upload",
        data={"csrf_token": token(page.text)},
        files={"photo": ("smoke.png", photo.getvalue(), "image/png")},
        timeout=30,
    )
    match = re.search(r"/sandbox/uploads/(\w+)", resp.url)
    results = [("sandbox upload stored in Blob Storage", resp.status_code == 200 and match is not None)]
    if not match:
        return results
    upload_id = match.group(1)
    results.append(("trace page shows the blob", "Saved to Blob Storage" in resp.text))

    image = s.get(f"{BASE_URL}/sandbox/image/{upload_id}", timeout=20)
    results.append(("photo downloads back as JPEG", image.status_code == 200 and image.content[:2] == b"\xff\xd8"))
    stranger = requests.get(f"{BASE_URL}/sandbox/image/{upload_id}", timeout=20)
    results.append(("photo is private to its owner", stranger.status_code in (403, 404)))

    s.post(f"{BASE_URL}/sandbox/uploads/{upload_id}/delete", data={"csrf_token": token(resp.text)}, timeout=20)
    gone = s.get(f"{BASE_URL}/sandbox/image/{upload_id}", timeout=20)
    results.append(("delete removes it", gone.status_code == 404))
    return results


if __name__ == "__main__":
    sys.exit(main())
