"""Mock Webhook Receiver Server for FRS Dispatch Testing.

Listens on http://localhost:3000/webhook (or any path).
Validates HMAC-SHA256 signature, decodes and saves incoming biometric images,
and provides a web viewer at http://localhost:3000/view-image to inspect the image.
Zero external dependencies (uses standard library http.server).
"""

import base64
import hashlib
import hmac
import json
import os
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# Safe UTF-8 console output for Windows
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Secret key: FRS_WEBHOOK_HMAC_SECRET is the source of truth. A non-empty
# webhook.hmac_secret in config.yaml is accepted as a legacy fallback.
SECRET_KEY = os.environ.get("FRS_WEBHOOK_HMAC_SECRET", "")
config_path = Path(__file__).resolve().parent.parent / "config.yaml"
if not SECRET_KEY and config_path.exists():
    try:
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            cfg_data = yaml.safe_load(f)
            SECRET_KEY = (cfg_data.get("webhook") or {}).get("hmac_secret") or ""
    except Exception:
        pass
if not SECRET_KEY:
    print("[!] FRS_WEBHOOK_HMAC_SECRET is not set; HMAC verification will fail.")

# Shared in-memory state for latest received dispatch
LATEST_DISPATCH = {
    "received_at": None,
    "data": None,
    "photo_bytes": None,
    "is_valid_hmac": False,
    "saved_path": None,
}

OUTPUT_IMAGE_PATH = Path(__file__).resolve().parent.parent / "results" / "received_webhook_image.jpg"


class WebhookHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        url_path = self.path.split("?")[0].rstrip("/")

        # 1. View image dashboard
        if url_path in ("/view-image", "/image", "/viewer"):
            self._serve_viewer_html()
            return

        # 2. Raw JPEG image binary
        if url_path in ("/photo", "/raw-image", "/photo.jpg"):
            self._serve_raw_photo()
            return

        # 3. Default API status
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        resp = {
            "status": "online",
            "message": "Mock Webhook Server is running and listening for POST requests",
            "webhook_endpoint": "http://localhost:3000/webhook",
            "image_viewer": "http://localhost:3000/view-image",
            "has_received_photo": LATEST_DISPATCH["photo_bytes"] is not None,
            "last_received": LATEST_DISPATCH["received_at"],
        }
        self.wfile.write(json.dumps(resp, indent=2).encode("utf-8"))

    def do_POST(self):
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length)

            try:
                data = json.loads(raw_body.decode("utf-8"))
            except Exception as e:
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": f"Invalid JSON: {e}"}).encode("utf-8"))
                return

            # Compute HMAC-SHA256 signature
            received_sig = data.get("signature", "")
            clean_payload = {k: v for k, v in data.items() if k != "signature"}
            payload_str = json.dumps(clean_payload, sort_keys=True).encode("utf-8")
            expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), payload_str, hashlib.sha256).hexdigest()
            is_valid = hmac.compare_digest(received_sig, expected_sig) if received_sig else False

            # Extract fields
            person_id = data.get("id", "N/A")
            name = data.get("name", "N/A")
            camera_id = data.get("camera_id", "N/A")
            timing = data.get("timing_details", {})
            photo = data.get("photo")

            # Decode and save image if present
            photo_bytes = None
            saved_file_str = "None"
            if photo and isinstance(photo, str):
                try:
                    # Strip base64 prefix
                    b64_content = photo
                    if "base64," in b64_content:
                        b64_content = b64_content.split("base64,")[-1]
                    photo_bytes = base64.b64decode(b64_content)

                    # Ensure results directory exists
                    OUTPUT_IMAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
                    with open(OUTPUT_IMAGE_PATH, "wb") as img_file:
                        img_file.write(photo_bytes)
                    saved_file_str = f"{OUTPUT_IMAGE_PATH.name} ({len(photo_bytes) / 1024:.1f} KB)"
                except Exception as img_err:
                    saved_file_str = f"Error decoding image: {img_err}"

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # Update in-memory state
            LATEST_DISPATCH["received_at"] = now_str
            LATEST_DISPATCH["data"] = data
            LATEST_DISPATCH["photo_bytes"] = photo_bytes
            LATEST_DISPATCH["is_valid_hmac"] = is_valid
            LATEST_DISPATCH["saved_path"] = str(OUTPUT_IMAGE_PATH) if photo_bytes else None

            # Terminal log
            print("\n" + "=" * 68, flush=True)
            print(f"[{now_str}] INCOMING FRS WEBHOOK DISPATCH RECEIVED", flush=True)
            print("=" * 68, flush=True)
            print(f"  Person ID      : {person_id}", flush=True)
            print(f"  Person Name    : {name}", flush=True)
            print(f"  Camera ID      : {camera_id}", flush=True)
            print(f"  Timings        : {json.dumps(timing)}", flush=True)
            if photo_bytes:
                print(f"  Photo Saved    : [OK] results/received_webhook_image.jpg ({len(photo_bytes) / 1024:.1f} KB)", flush=True)
                print(f"  View in Web UI : http://localhost:3000/view-image", flush=True)
            else:
                print(f"  Photo Saved    : None received", flush=True)
            print(f"  Received Sig   : {received_sig or 'None'}", flush=True)
            print(f"  Expected Sig   : {expected_sig}", flush=True)
            if is_valid:
                print("  HMAC Status    : [VALID SIGNATURE - MATCHED]", flush=True)
            else:
                print("  HMAC Status    : [INVALID OR MISMATCHED SIGNATURE]", flush=True)
            print("=" * 68 + "\n", flush=True)

            # Response
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            response_body = {
                "status": "success",
                "message": "Data and biometric image received successfully",
                "received_id": person_id,
                "hmac_verified": is_valid,
                "image_saved": saved_file_str,
                "view_url": "http://localhost:3000/view-image",
                "received_at": now_str,
            }
            self.wfile.write(json.dumps(response_body, indent=2).encode("utf-8"))
        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _serve_viewer_html(self):
        """Serve an interactive HTML viewer showing the received photo and metadata."""
        data = LATEST_DISPATCH["data"] or {}
        person_id = data.get("id", "No dispatch received yet")
        name = data.get("name", "N/A")
        camera_id = data.get("camera_id", "N/A")
        timing = data.get("timing_details", {})
        has_photo = LATEST_DISPATCH["photo_bytes"] is not None
        is_valid = LATEST_DISPATCH["is_valid_hmac"]
        received_at = LATEST_DISPATCH["received_at"] or "N/A"

        sig_badge = (
            '<span style="background: #10b981; color: white; padding: 4px 12px; border-radius: 9999px; font-weight: bold;">HMAC VERIFIED</span>'
            if is_valid
            else '<span style="background: #ef4444; color: white; padding: 4px 12px; border-radius: 9999px; font-weight: bold;">HMAC UNVERIFIED</span>'
        )

        image_html = (
            '<img src="/photo" alt="Dispatched Biometric Capture" style="max-width: 100%; border-radius: 12px; box-shadow: 0 10px 25px rgba(0,0,0,0.5); border: 1px solid #334155;" />'
            if has_photo
            else '<div style="padding: 60px 20px; background: #1e293b; border-radius: 12px; color: #94a3b8; font-size: 16px;">No image received yet. Send a POST request to <code>http://localhost:8000/api/share/dispatch</code> to view it here.</div>'
        )

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>FRS Dispatched Image Inspector</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      background: #0f172a;
      color: #f8fafc;
      margin: 0;
      padding: 30px 20px;
      display: flex;
      justify-content: center;
    }}
    .container {{
      max-width: 760px;
      width: 100%;
      background: #1e293b;
      border: 1px solid #334155;
      border-radius: 16px;
      padding: 30px;
      box-shadow: 0 20px 40px rgba(0,0,0,0.6);
    }}
    h1 {{
      font-size: 24px;
      margin-top: 0;
      color: #38bdf8;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .meta-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 15px;
      margin: 20px 0;
      background: #0f172a;
      padding: 16px;
      border-radius: 10px;
      border: 1px solid #334155;
      font-size: 14px;
    }}
    .meta-item strong {{ color: #94a3b8; display: block; font-size: 12px; text-transform: uppercase; margin-bottom: 4px; }}
    .image-box {{
      text-align: center;
      margin: 24px 0;
    }}
    .actions {{
      display: flex;
      gap: 12px;
      justify-content: center;
      margin-top: 20px;
    }}
    .btn {{
      background: #38bdf8;
      color: #0f172a;
      text-decoration: none;
      padding: 10px 20px;
      border-radius: 8px;
      font-weight: 600;
      font-size: 14px;
      display: inline-block;
      transition: background 0.2s;
    }}
    .btn:hover {{ background: #7dd3fc; }}
    .btn-secondary {{
      background: #334155;
      color: #f8fafc;
    }}
    .btn-secondary:hover {{ background: #475569; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>
      <span>FRS Dispatched Image Inspector</span>
      {sig_badge}
    </h1>
    <div class="meta-grid">
      <div class="meta-item"><strong>Person ID</strong> {person_id}</div>
      <div class="meta-item"><strong>Person Name</strong> {name}</div>
      <div class="meta-item"><strong>Camera ID</strong> {camera_id}</div>
      <div class="meta-item"><strong>Received At</strong> {received_at}</div>
      <div class="meta-item" style="grid-column: span 2;">
        <strong>Timing Details</strong>
        {json.dumps(timing)}
      </div>
    </div>
    <div class="image-box">
      {image_html}
    </div>
    <div class="actions">
      <a href="/view-image" class="btn">Refresh View</a>
      <a href="/photo" target="_blank" class="btn btn-secondary">Open Raw Image</a>
      <a href="http://localhost:8000/api/external/verification/{person_id}" target="_blank" class="btn btn-secondary">View REST API Payload</a>
    </div>
  </div>
</body>
</html>"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def _serve_raw_photo(self):
        """Return raw JPEG bytes."""
        if LATEST_DISPATCH["photo_bytes"]:
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(LATEST_DISPATCH["photo_bytes"])))
            self.end_headers()
            self.wfile.write(LATEST_DISPATCH["photo_bytes"])
        elif OUTPUT_IMAGE_PATH.exists():
            with open(OUTPUT_IMAGE_PATH, "rb") as f:
                img_data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(img_data)))
            self.end_headers()
            self.wfile.write(img_data)
        else:
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "No image has been received yet"}).encode("utf-8"))

    def log_message(self, format, *args):
        return


def run_server(port: int = 3000):
    server_address = ("127.0.0.1", port)
    httpd = HTTPServer(server_address, WebhookHandler)
    print("=" * 68, flush=True)
    print(f" Mock Webhook Server Listening on http://localhost:{port}/webhook", flush=True)
    print(f" Live Webhook Image Viewer at http://localhost:{port}/view-image", flush=True)
    print(f" Configured HMAC Secret    : {SECRET_KEY}", flush=True)
    print(" Ready to receive and display dispatched biometric images.", flush=True)
    print(" Press Ctrl+C to stop.", flush=True)
    print("=" * 68 + "\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down mock webhook server...", flush=True)
        httpd.server_close()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    run_server(port)
