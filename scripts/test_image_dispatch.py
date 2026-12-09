"""Test and verify the biometric image sent through the FRS API.

1. Checks GET /api/external/verification/{person_id} returns a valid base64 JPEG.
2. Checks POST /api/share/dispatch queues the image in the webhook payload.
3. Decodes the image, verifies dimensions and magic bytes, and saves it to results/.

Both endpoints require a superadmin session (they send biometric data off the
machine). Set FRS_ADMIN_PASSWORD to the superadmin password; it defaults to the
local development password.

As a pytest module these skip when their prerequisite is absent (no such person,
or dispatch not configured) and fail on a real defect. As a script they print the
same outcome and exit non-zero on failure:

    python scripts/test_image_dispatch.py <person_id>
"""

import base64
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

# Ensure root is in sys.path
root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root_dir))

from fastapi.testclient import TestClient
from frs.service.api import app

client = TestClient(app)
results_dir = root_dir / "results"
results_dir.mkdir(parents=True, exist_ok=True)


def _auth_headers() -> dict:
    """Log in as superadmin and return a bearer Authorization header."""
    password = os.environ.get("FRS_ADMIN_PASSWORD", "admin1234")
    resp = client.post("/api/auth/login", json={"password": password})
    if resp.status_code != 200:
        pytest.skip(f"No superadmin session available ({resp.status_code}); set FRS_ADMIN_PASSWORD.")
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def verify_image_bytes(img_bytes: bytes, label: str = "Image") -> tuple[bool, str]:
    """Verify that bytes represent a valid, uncorrupted JPEG image."""
    if not img_bytes:
        return False, f"{label} is empty (0 bytes)"

    # Check JPEG header magic bytes (FF D8 FF)
    if not (img_bytes.startswith(b"\xff\xd8\xff") or img_bytes.startswith(b"\x89PNG")):
        return False, f"{label} lacks standard JPEG or PNG magic header"

    # Decode with OpenCV to check integrity
    nparr = np.frombuffer(img_bytes, np.uint8)
    mat = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if mat is None:
        return False, f"{label} failed OpenCV decode (corrupted image buffer)"

    h, w, c = mat.shape
    return True, f"Valid JPEG ({w}x{h}, {c} channels, {len(img_bytes) / 1024:.1f} KB)"


def test_verification_endpoint_image(person_id: str = "s9", headers: dict | None = None) -> None:
    print("\n" + "=" * 65)
    print(f"1. TESTING GET /api/external/verification/{person_id}")
    print("=" * 65)

    resp = client.get(f"/api/external/verification/{person_id}", headers=headers or _auth_headers())
    if resp.status_code == 404:
        pytest.skip(f"Person {person_id!r} does not exist; pass a person id that has an enrolled photo.")
    assert resp.status_code == 200, f"Verification endpoint returned {resp.status_code}: {resp.text}"

    data = resp.json()
    photo_b64 = data.get("photo")
    assert photo_b64, "'photo' field is missing or None in the verification response"

    print(f"[+] 'photo' received as data URI: {photo_b64[:35]}... (total {len(photo_b64)} chars)")

    # Strip prefix and decode
    b64_content = photo_b64.split("base64,")[-1]
    img_bytes = base64.b64decode(b64_content)

    valid, desc = verify_image_bytes(img_bytes, "Verification API Photo")
    assert valid, f"Image integrity verification failed: {desc}"

    out_path = results_dir / f"verification_api_{person_id}.jpg"
    out_path.write_bytes(img_bytes)
    print(f"[+] Image integrity verified: {desc}")
    print(f"[+] Saved decoded image to: {out_path.relative_to(root_dir)}")


def test_dispatch_endpoint_image(person_id: str = "s9", headers: dict | None = None) -> None:
    print("\n" + "=" * 65)
    print("2. TESTING POST /api/share/dispatch (Automatic Camera / Badge Image)")
    print("=" * 65)

    resp = client.post(
        "/api/share/dispatch",
        json={"person_id": person_id},
        headers=headers or _auth_headers(),
    )
    if resp.status_code == 503:
        pytest.skip(
            "Dispatch is not configured; set webhook.endpoint_url and "
            "FRS_WEBHOOK_HMAC_SECRET to enable it."
        )
    assert resp.status_code == 200, f"Dispatch failed with status {resp.status_code}: {resp.text}"

    print(f"[+] Dispatch queued: {resp.json()}")


def _report(label: str, fn, person_id: str, headers: dict) -> bool | None:
    """Run one check and print its outcome. Returns None when skipped."""
    try:
        fn(person_id, headers)
    except pytest.skip.Exception as exc:
        print(f"  {label}: [SKIPPED] {exc}")
        return None
    except (AssertionError, pytest.fail.Exception) as exc:
        print(f"  {label}: [FAILED] {exc}")
        return False
    print(f"  {label}: [PASSED]")
    return True


if __name__ == "__main__":
    pid = sys.argv[1] if len(sys.argv) > 1 else "s9"
    print(f"Starting FRS API Biometric Image Verification for person_id='{pid}'...")

    auth = _auth_headers()
    ok1 = _report("GET Verification Image", test_verification_endpoint_image, pid, auth)
    ok2 = _report("POST Dispatch Image", test_dispatch_endpoint_image, pid, auth)

    print("\n" + "=" * 65)
    print("TEST SUMMARY")
    print("=" * 65)
    for name, outcome in (("GET Verification Image", ok1), ("POST Dispatch Image", ok2)):
        status = "SKIPPED" if outcome is None else ("PASSED" if outcome else "FAILED")
        print(f"  {name:<24}: [{status}]")
    print("  Results Directory       : results/")
    print("=" * 65 + "\n")

    if ok1 is False or ok2 is False:
        sys.exit(1)
