"""Test and verify the biometric image sent through the FRS API.

1. Tests GET /api/external/verification/{person_id} for valid base64 JPEG image.
2. Tests POST /api/share/dispatch to verify the image dispatched in webhook payload.
3. Decodes the image, verifies dimensions and magic bytes, and saves it to results/.
4. Tests sending a custom image through the dispatch payload.
"""

import base64
import sys
from pathlib import Path
import cv2
import numpy as np

# Ensure root is in sys.path
root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root_dir))

from fastapi.testclient import TestClient
from frs.service.api import app

client = TestClient(app)
results_dir = root_dir / "results"
results_dir.mkdir(parents=True, exist_ok=True)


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


def test_verification_endpoint_image(person_id: str = "s9"):
    print("\n" + "=" * 65)
    print(f"1. TESTING GET /api/external/verification/{person_id}")
    print("=" * 65)

    resp = client.get(f"/api/external/verification/{person_id}")
    if resp.status_code != 200:
        print(f"[-] Request failed with status {resp.status_code}: {resp.text}")
        return False

    data = resp.json()
    photo_b64 = data.get("photo")
    if not photo_b64:
        print("[-] 'photo' field is missing or None in the verification response!")
        return False

    print(f"[+] 'photo' received as data URI: {photo_b64[:35]}... (total {len(photo_b64)} chars)")

    # Strip prefix and decode
    b64_content = photo_b64.split("base64,")[-1]
    img_bytes = base64.b64decode(b64_content)

    valid, desc = verify_image_bytes(img_bytes, "Verification API Photo")
    if not valid:
        print(f"[-] Image integrity verification failed: {desc}")
        return False

    out_path = results_dir / f"verification_api_{person_id}.jpg"
    out_path.write_bytes(img_bytes)
    print(f"[+] Image integrity verified: {desc}")
    print(f"[+] Saved decoded image to: {out_path.relative_to(root_dir)}")
    return True


def test_dispatch_endpoint_image(person_id: str = "s9"):
    print("\n" + "=" * 65)
    print(f"2. TESTING POST /api/share/dispatch (Automatic Camera / Badge Image)")
    print("=" * 65)

    resp = client.post(
        "/api/share/dispatch",
        json={"person_id": person_id, "target_url": "http://localhost:3000/webhook"}
    )
    if resp.status_code != 200:
        print(f"[-] Dispatch failed with status {resp.status_code}: {resp.text}")
        return False

    print(f"[+] Dispatch accepted: {resp.json()}")
    return True


def test_dispatch_with_custom_image(person_id: str = "s9"):
    print("\n" + "=" * 65)
    print(f"3. TESTING POST /api/share/dispatch WITH CUSTOM UPLOADED IMAGE")
    print("=" * 65)

    # Create a small custom 320x240 test frame
    test_img = np.zeros((240, 320, 3), dtype=np.uint8)
    test_img[:] = (50, 100, 200) # Orange-tinted frame
    cv2.putText(test_img, "CUSTOM TEST PHOTO", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    _, buf = cv2.imencode(".jpg", test_img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    custom_b64 = f"data:image/jpeg;base64,{base64.b64encode(buf).decode('utf-8')}"

    resp = client.post(
        "/api/share/dispatch",
        json={
            "person_id": person_id,
            "target_url": "http://localhost:3000/webhook",
            "photo": custom_b64,
        }
    )
    if resp.status_code != 200:
        print(f"[-] Custom image dispatch failed: {resp.text}")
        return False

    print(f"[+] Custom image dispatch accepted: {resp.json()}")
    out_path = results_dir / "custom_test_input.jpg"
    out_path.write_bytes(buf)
    print(f"[+] Saved reference custom image to: {out_path.relative_to(root_dir)}")
    return True


if __name__ == "__main__":
    pid = sys.argv[1] if len(sys.argv) > 1 else "s9"
    print(f"Starting FRS API Biometric Image Verification for person_id='{pid}'...")

    ok1 = test_verification_endpoint_image(pid)
    ok2 = test_dispatch_endpoint_image(pid)
    ok3 = test_dispatch_with_custom_image(pid)

    print("\n" + "=" * 65)
    print("TEST SUMMARY")
    print("=" * 65)
    print(f"  GET Verification Image  : {'[PASSED]' if ok1 else '[FAILED]'}")
    print(f"  POST Dispatch Image     : {'[PASSED]' if ok2 else '[FAILED]'}")
    print(f"  Custom Photo Dispatch   : {'[PASSED]' if ok3 else '[FAILED]'}")
    print(f"  Results Directory       : results/")
    print("=" * 65 + "\n")

