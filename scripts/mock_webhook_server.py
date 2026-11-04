"""Mock Webhook Receiver Server for FRS Dispatch Testing.

Listens on http://localhost:3000/webhook (or any path).
Validates HMAC-SHA256 signature and logs incoming verification payload.
Zero external dependencies (uses Python standard library).
"""

import hashlib
import hmac
import json
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# Safe utf-8 reconfiguration for Windows console
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Default secret matching config.yaml
SECRET_KEY = "your-secure-hmac-secret-key-change-in-production"
config_path = Path(__file__).resolve().parent.parent / "config.yaml"
if config_path.exists():
    try:
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            cfg_data = yaml.safe_load(f)
            if "webhook" in cfg_data and "hmac_secret" in cfg_data["webhook"]:
                SECRET_KEY = cfg_data["webhook"]["hmac_secret"]
    except Exception:
        pass


class WebhookHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        resp = {
            "status": "online",
            "message": "Mock Webhook Server is running and listening for POST requests",
            "endpoint": "http://localhost:3000/webhook"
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

            received_sig = data.get("signature", "")
            # Compute expected HMAC over sorted keys excluding 'signature'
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
            photo_info = f"Present ({len(photo)} chars base64)" if photo else "None (Runner camera standby)"

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print("\n" + "=" * 65, flush=True)
            print(f"[{now_str}] INCOMING FRS WEBHOOK DISPATCH", flush=True)
            print("=" * 65, flush=True)
            print(f"  Person ID      : {person_id}", flush=True)
            print(f"  Person Name    : {name}", flush=True)
            print(f"  Camera ID      : {camera_id}", flush=True)
            print(f"  Timings        : {json.dumps(timing)}", flush=True)
            print(f"  Photo Capture  : {photo_info}", flush=True)
            print(f"  Received Sig   : {received_sig or 'None'}", flush=True)
            print(f"  Expected Sig   : {expected_sig}", flush=True)
            if is_valid:
                print("  HMAC Status    : [VALID SIGNATURE - MATCHED]", flush=True)
            else:
                print("  HMAC Status    : [INVALID OR MISMATCHED SIGNATURE]", flush=True)
            print("=" * 65 + "\n", flush=True)

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            response_body = {
                "status": "success",
                "message": "Data received and verified successfully",
                "received_id": person_id,
                "hmac_verified": is_valid,
                "received_at": now_str
            }
            self.wfile.write(json.dumps(response_body, indent=2).encode("utf-8"))
        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def log_message(self, format, *args):
        # Suppress raw HTTP logging to keep console clean
        return


def run_server(port: int = 3000):
    server_address = ("127.0.0.1", port)
    httpd = HTTPServer(server_address, WebhookHandler)
    print("=" * 65, flush=True)
    print(f" Mock Webhook Server Listening on http://localhost:{port}/webhook", flush=True)
    print(f" Configured HMAC Secret: {SECRET_KEY}", flush=True)
    print(" Ready to receive dispatched biometric attendance payloads.", flush=True)
    print(" Press Ctrl+C to stop.", flush=True)
    print("=" * 65 + "\n", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nMock server shutting down...", flush=True)
        httpd.server_close()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    run_server(port)
