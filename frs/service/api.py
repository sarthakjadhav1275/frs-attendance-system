from __future__ import annotations
"""FastAPI backend for FRS."""
import asyncio
import queue

import base64
import logging
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from fastapi import Body, Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from frs.config import load_config
from frs.service.db import Database, Person, Embedding
from frs.core.quality import assess
from frs.service.door import DoorController
from frs.service.attendance import AttendanceService
from frs.service.runner import Runner
from frs.service.auth import (
    hash_password,
    verify_password,
    LoginThrottler,
    TokenManager,
    PasswordPolicyError,
)

logger = logging.getLogger(__name__)

# Load config
cfg = load_config()

app = FastAPI(title="Face Recognition System API", version="1.0.0")

# CORS setup: strictly restricted to localhost and 127.0.0.1 on port 5173
ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security services: rate-limited login and expiring session tokens
# Services
db = Database()
attendance_service = AttendanceService(db)
runner = Runner()

# Background runner thread
runner_thread = threading.Thread(target=runner.run, daemon=True)
runner_thread.start()

# Security services: rate-limited login and expiring session tokens
throttler = LoginThrottler(max_failures=5, lock_duration_s=60.0)
token_manager = TokenManager(default_ttl_s=3600)


# Authentication dependency
async def verify_admin_token(request: Request) -> str:
    """Validate admin token from Authorization header (supports Bearer or Basic with scrypt)."""
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise HTTPException(status_code=401, detail="Missing authorization header")

    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token_manager.verify_token(token):
            return token
        raise HTTPException(status_code=401, detail="Invalid or expired admin session token")

    elif auth_header.startswith("Basic "):
        try:
            import base64
            decoded = base64.b64decode(auth_header[6:].strip()).decode("utf-8")
            parts = decoded.split(":", 1)
            password = parts[1] if len(parts) > 1 else parts[0]
            stored_hash = db.get_admin_password_hash()
            if stored_hash and verify_password(password, stored_hash):
                return password
        except Exception:
            pass
        raise HTTPException(status_code=401, detail="Invalid admin credentials")

    raise HTTPException(status_code=401, detail="Unsupported authorization scheme")


# --- Public routes ---

dist_dir = Path("dist")


@app.get("/")
def index():
    """Root endpoint: serves React SPA if built, else fallback status page."""
    if (dist_dir / "index.html").exists():
        return FileResponse(dist_dir / "index.html")
    return HTMLResponse("<!DOCTYPE html><html><body><h1>FRS System Running</h1></body></html>")


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/api/auth/status")
async def auth_status():
    """Check if initial admin password setup has been completed."""
    stored_hash = db.get_admin_password_hash()
    return {
        "setup_required": stored_hash is None,
        "mode": cfg.storage.mode,
    }


@app.post("/api/auth/setup")
async def auth_setup(request: Request):
    """Initial setup endpoint: set admin password on first run."""
    stored_hash = db.get_admin_password_hash()
    if stored_hash is not None:
        raise HTTPException(status_code=400, detail="Admin password has already been set.")

    try:
        body = await request.json()
        password = body.get("password")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    try:
        h = hash_password(password)
        db.set_admin_password_hash(h)
        token = token_manager.create_token()
        return {"message": "Admin password set successfully", "token": token, "expires_in": 3600}
    except PasswordPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/auth/login")
async def login(request: Request):
    """Admin login endpoint with scrypt verification, login lockout, and expiring tokens."""
    client_ip = request.client.host if request.client else "127.0.0.1"

    is_locked, remaining_s = throttler.is_locked(client_ip)
    if is_locked:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed login attempts. Account locked. Retry in {int(remaining_s)} seconds.",
            headers={"Retry-After": str(int(remaining_s))},
        )

    stored_hash = db.get_admin_password_hash()
    if stored_hash is None:
        raise HTTPException(status_code=403, detail="Setup required: visit /api/auth/setup to configure admin password.")

    password = None
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Basic "):
        try:
            import base64
            decoded = base64.b64decode(auth_header[6:].strip()).decode("utf-8")
            parts = decoded.split(":", 1)
            password = parts[1] if len(parts) > 1 else parts[0]
        except Exception:
            pass
    else:
        try:
            body = await request.json()
            password = body.get("password") or body.get("admin_password")
        except Exception:
            pass

    if not password or not verify_password(password, stored_hash):
        locked, rem = throttler.record_failure(client_ip)
        if locked:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed login attempts. Locked for {int(rem)} seconds.",
                headers={"Retry-After": str(int(rem))},
            )
        raise HTTPException(status_code=401, detail="Invalid admin credentials")

    throttler.record_success(client_ip)
    token = token_manager.create_token(ttl_s=3600)
    return {"token": token, "expires_in": 3600}


# --- Protected routes ---

@app.get("/api/stats", dependencies=[Depends(verify_admin_token)])
async def get_stats():
    """Quick system metrics for the dashboard."""
    today = datetime.now().strftime("%Y-%m-%d")
    with db._connect() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(id) FROM person WHERE active = 1")
        total_people = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(DISTINCT person_id) FROM attendance WHERE date = ?", (today,))
        today_attendance = cursor.fetchone()[0] or 0

        cursor.execute("SELECT COUNT(id) FROM event WHERE ts LIKE ?", (f"{today}%",))
        today_events = cursor.fetchone()[0] or 0

    return {
        "total_people": total_people,
        "today_attendance": today_attendance,
        "today_events": today_events,
        "mode": cfg.storage.mode,
        "door_state": runner.door.state if hasattr(runner, "door") else "closed",
        "camera_active": runner.cap is not None and runner.cap.isOpened() if hasattr(runner, "cap") else False,
    }


@app.get("/api/people", dependencies=[Depends(verify_admin_token)])
async def list_people():
    """List all active enrolled people with embedding count."""
    people: List[Dict[str, Any]] = []
    with db._connect() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.id, p.name, p.role, p.consent_at, p.active, COUNT(e.id) AS embedding_count
            FROM person p
            LEFT JOIN embedding e ON p.id = e.person_id
            WHERE p.active = 1
            GROUP BY p.id
            ORDER BY p.name ASC
        """)
        for row in cursor.fetchall():
            people.append({
                "id": row["id"],
                "name": row["name"],
                "role": row["role"],
                "consent_at": row["consent_at"],
                "active": bool(row["active"]),
                "embedding_count": row["embedding_count"] or 0,
            })
    return {"people": people}


@app.post("/api/people", dependencies=[Depends(verify_admin_token)])
def add_person(person: dict):
    """Add a new person."""
    if "id" not in person or "name" not in person:
        raise HTTPException(status_code=400, detail="Fields 'id' and 'name' are required")

    new_person = Person(
        id=str(person["id"]),
        name=str(person["name"]),
        role=person.get("role"),
        consent_at=person.get("consent_at", datetime.now().isoformat()),
        active=bool(person.get("active", True)),
    )
    if db.add_person(new_person):
        return {"message": "Person added successfully", "id": new_person.id}
    raise HTTPException(status_code=400, detail="Person already exists")


@app.get("/api/people/{person_id}", dependencies=[Depends(verify_admin_token)])
def get_person(person_id: str):
    """Get details of a specific person."""
    person = db.get_person(person_id)
    if person:
        return {
            "id": person.id,
            "name": person.name,
            "role": person.role,
            "consent_at": person.consent_at,
            "active": person.active,
        }
    raise HTTPException(status_code=404, detail="Person not found")


@app.patch("/api/people/{person_id}", dependencies=[Depends(verify_admin_token)])
def update_person(person_id: str, updates: dict):
    """Update or disable a person."""
    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    new_name = updates.get("name", person.name)
    new_role = updates.get("role", person.role)
    new_active = updates.get("active", person.active)

    with db._connect() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE person SET name = ?, role = ?, active = ? WHERE id = ?",
            (new_name, new_role, int(new_active), person_id),
        )
        conn.commit()

    return {"message": "Person updated successfully", "id": person_id}


@app.delete("/api/people/{person_id}", dependencies=[Depends(verify_admin_token)])
async def remove_person(person_id: str):
    """Remove a person and their data."""
    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    if db.remove_person(person_id):
        runner.gallery.remove(person_id)
        return {"message": "Person removed successfully", "id": person_id}
    raise HTTPException(status_code=500, detail="Failed to remove person")


@app.post("/api/enroll/{person_id}/start", dependencies=[Depends(verify_admin_token)])
async def start_enrollment(person_id: str):
    """Start guided enrollment for a person."""
    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    runner.publish_event({
        "type": "enroll_progress",
        "person_id": person_id,
        "captured": 0,
        "needed": int(cfg.operation.enroll_images_needed),
        "hint": "Look straight at the camera",
    })
    return {"message": f"Enrollment started for {person.name}", "person_id": person_id}


@app.post("/api/enroll/{person_id}/cancel", dependencies=[Depends(verify_admin_token)])
async def cancel_enrollment(person_id: str):
    """Cancel guided enrollment."""
    runner.publish_event({
        "type": "prompt",
        "text": f"Enrollment cancelled for {person_id}",
    })
    return {"message": "Enrollment cancelled"}


@app.post("/api/enroll/{person_id}/snap", dependencies=[Depends(verify_admin_token)])
def enroll_snap(person_id: str):
    """Capture a face sample from the live camera for enrollment."""
    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    if not runner.is_camera_active():
        runner.start_camera()

    frame = runner.get_latest_frame()
    if frame is None and runner.cap and runner.cap.isOpened():
        ok, frame = runner.cap.read()
    if frame is None:
        raise HTTPException(status_code=503, detail="Camera frame unavailable")

    faces = runner.detector.detect(frame)
    if not faces:
        raise HTTPException(status_code=422, detail="No face detected. Please position yourself in front of the camera.")

    face = faces[0]
    quality = assess(frame, face)
    if not quality.passed:
        detail = quality.hint or "Face quality check failed. Please look straight into the camera."
        raise HTTPException(status_code=422, detail=detail)

    try:
        emb = runner.embedder.embed(frame, face)
        embedding_record = Embedding(
            person_id=person_id,
            vector=emb.astype(np.float32).tobytes(),
            quality=float(quality.face_size_px),
            created_at=datetime.now().isoformat(),
        )
        db.add_embedding(embedding_record)
        runner.gallery.add(person_id, emb)

        with db._connect() as conn:
            c = conn.cursor()
            c.execute("SELECT COUNT(id) FROM embedding WHERE person_id = ?", (person_id,))
            count = c.fetchone()[0]

        needed = int(cfg.operation.enroll_images_needed)
        runner.publish_event({
            "type": "enroll_progress",
            "person_id": person_id,
            "captured": count,
            "needed": needed,
            "hint": f"Captured {count}/{needed} samples successfully",
        })

        return {
            "success": True,
            "person_id": person_id,
            "captured": count,
            "needed": needed,
            "quality": quality.face_size_px,
        }
    except Exception as exc:
        logger.error("Enrollment snap failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/enroll/{person_id}/upload", dependencies=[Depends(verify_admin_token)])
async def enroll_upload(person_id: str, file: UploadFile = File(...)):
    """Upload a headshot photo for enrollment."""
    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    content = await file.read()
    nparr = np.frombuffer(content, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Invalid image file")

    faces = runner.detector.detect(frame)
    if not faces:
        raise HTTPException(status_code=422, detail="No face detected in the uploaded photo")

    face = faces[0]
    quality = assess(frame, face)
    if quality.face_size_px < cfg.quality.min_face_px:
        raise HTTPException(status_code=422, detail="Face too small. Please upload a clear headshot.")

    try:
        emb = runner.embedder.embed(frame, face)
        embedding_record = Embedding(
            person_id=person_id,
            vector=emb.astype(np.float32).tobytes(),
            quality=float(quality.face_size_px),
            created_at=datetime.now().isoformat(),
        )
        db.add_embedding(embedding_record)
        runner.gallery.add(person_id, emb)

        with db._connect() as conn:
            c = conn.cursor()
            c.execute("SELECT COUNT(id) FROM embedding WHERE person_id = ?", (person_id,))
            count = c.fetchone()[0]

        return {
            "success": True,
            "person_id": person_id,
            "captured": count,
            "needed": int(cfg.operation.enroll_images_needed),
            "quality": quality.face_size_px,
        }
    except Exception as exc:
        logger.error("Enrollment upload failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))



@app.get("/api/attendance", dependencies=[Depends(verify_admin_token)])
async def get_attendance(date: Optional[str] = Query(None)):
    """Get attendance records, optionally filtered by date (YYYY-MM-DD)."""
    records = attendance_service.get_attendance(date)
    return {"attendance": records}


@app.get("/api/attendance/export.csv", dependencies=[Depends(verify_admin_token)])
def export_attendance_csv(date: Optional[str] = Query(None)):
    """Export attendance records as CSV."""
    csv_data = attendance_service.export_csv(date)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=attendance_{date or 'all'}.csv"},
    )


@app.get("/api/events", dependencies=[Depends(verify_admin_token)])
async def get_events(
    mode: Optional[str] = None,
    decision: Optional[str] = None,
    from_ts: Optional[str] = None,
    to_ts: Optional[str] = None,
):
    """Get event log with optional filters."""
    conditions: List[str] = []
    params: List[Any] = []

    if mode:
        conditions.append("mode = ?")
        params.append(mode)
    if decision:
        conditions.append("decision = ?")
        params.append(decision)
    if from_ts:
        conditions.append("ts >= ?")
        params.append(from_ts)
    if to_ts:
        conditions.append("ts <= ?")
        params.append(to_ts)

    query = "SELECT * FROM event"
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY id DESC LIMIT 200"

    with db._connect() as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        events = [dict(row) for row in cursor.fetchall()]

    return {"events": events}


@app.get("/api/mode", dependencies=[Depends(verify_admin_token)])
async def get_mode():
    """Get current operating mode (attendance or entry)."""
    return {"mode": cfg.storage.mode}


@app.put("/api/mode", dependencies=[Depends(verify_admin_token)])
async def set_mode(payload: Optional[dict] = Body(default=None), mode: Optional[str] = None):
    """Set operating mode (attendance or entry). Accepts JSON body or query param."""
    target_mode = (payload.get("mode") if payload else None) or mode
    if target_mode not in ["attendance", "entry"]:
        raise HTTPException(status_code=400, detail="Invalid mode. Must be 'attendance' or 'entry'")
    cfg.storage.mode = target_mode
    return {"message": "Mode set successfully", "mode": target_mode}


@app.get("/api/config", dependencies=[Depends(verify_admin_token)])
async def get_config():
    """Get read-only thresholds and system settings."""
    return {
        "tau_attendance": cfg.thresholds.tau_attendance,
        "tau_entry": cfg.thresholds.tau_entry,
        "margin_delta": cfg.thresholds.margin_delta,
        "mode": cfg.storage.mode,
        "door_open_s": cfg.operation.door_open_s,
        "passive_threshold": cfg.liveness.passive_threshold,
    }


# --- Video and WebSocket streams ---

@app.get("/api/camera/status")
def get_camera_status():
    """Get real-time camera hardware power state."""
    active = runner.is_camera_active() if hasattr(runner, "is_camera_active") else False
    return {"active": active}


@app.post("/api/camera/toggle", dependencies=[Depends(verify_admin_token)])
def toggle_camera(payload: Optional[dict] = Body(default=None)):
    """Toggle camera hardware power on or off."""
    desired = payload.get("active") if payload else None
    if desired is True:
        active = runner.start_camera()
    elif desired is False:
        runner.stop_camera()
        active = False
    else:
        if runner.is_camera_active():
            runner.stop_camera()
            active = False
        else:
            active = runner.start_camera()
    return {
        "active": active,
        "message": "Camera hardware activated" if active else "Camera entered standby mode",
    }


def generate_frames():
    """Generate MJPEG frames from the runner thread's latest frame."""
    placeholder_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    cv2.putText(placeholder_frame, "Camera Standby (Powered Off)", (110, 230),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (180, 190, 205), 2)
    cv2.putText(placeholder_frame, "Switch camera on to begin vision inference", (100, 270),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 110, 130), 1)
    _, placeholder_buf = cv2.imencode(".jpg", placeholder_frame)
    placeholder_bytes = placeholder_buf.tobytes()

    while True:
        if runner.is_camera_active():
            frame = runner.get_latest_frame()
            if frame is not None:
                ret, buffer = cv2.imencode(".jpg", frame)
                frame_bytes = buffer.tobytes() if ret else placeholder_bytes
            else:
                frame_bytes = placeholder_bytes
        else:
            frame_bytes = placeholder_bytes

        yield (b"--frame\r\n"
               b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n\r\n")
        time.sleep(1.0 / max(float(cfg.camera.fps), 1.0))


@app.get("/api/video")
def video_feed():
    """MJPEG video stream endpoint."""
    return StreamingResponse(
        generate_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    """WebSocket endpoint for streaming live events and prompts."""
    await websocket.accept()
    q = runner.subscribe_events()
    try:
        # Send initial door state
        await websocket.send_json({"type": "door", "state": runner.door.state})
        last_ping = time.time()
        while True:
            try:
                event = q.get_nowait()
                await websocket.send_json(event)
            except queue.Empty:
                await asyncio.sleep(0.05)
                if time.time() - last_ping > 2.0:
                    await websocket.send_json({"type": "ping", "ts": datetime.now().isoformat()})
                    last_ping = time.time()
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected.")
    finally:
        runner.unsubscribe_events(q)




# --- Database & Storage Control Endpoints ---

@app.delete("/api/people/{person_id}/embeddings", dependencies=[Depends(verify_admin_token)])
def clear_person_embeddings(person_id: str):
    """Clear face embeddings for a specific person."""
    deleted = db.clear_embeddings(person_id)
    runner.gallery.remove(person_id)
    return {"message": f"Cleared {deleted} embeddings for {person_id}", "deleted": deleted}


@app.delete("/api/database/embeddings", dependencies=[Depends(verify_admin_token)])
def clear_all_embeddings():
    """Clear ALL face embeddings in database and in memory."""
    deleted = db.clear_embeddings()
    runner.gallery.clear()
    return {"message": f"Cleared all {deleted} face embeddings", "deleted": deleted}


@app.delete("/api/database/attendance", dependencies=[Depends(verify_admin_token)])
def clear_attendance_records():
    """Clear all attendance records."""
    deleted = db.clear_attendance()
    return {"message": f"Cleared {deleted} attendance records", "deleted": deleted}


@app.delete("/api/database/events", dependencies=[Depends(verify_admin_token)])
def clear_event_logs():
    """Clear all event logs."""
    deleted = db.clear_events()
    return {"message": f"Cleared {deleted} event logs", "deleted": deleted}


@app.post("/api/database/reset", dependencies=[Depends(verify_admin_token)])
async def reset_database(request: Request):
    """Factory reset: clear all people, embeddings, attendance, and events. Requires 'WIPE_ALL' confirmation."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    if body.get("confirmation") != "WIPE_ALL":
        raise HTTPException(status_code=400, detail="Confirmation word 'WIPE_ALL' required to wipe all data.")

    db.reset_all()
    runner.gallery.clear()
    return {"message": "Factory reset complete: all records cleared"}


# --- SPA static files & client-side routing ---
if (dist_dir / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(dist_dir / "assets")), name="assets")

@app.get("/{full_path:path}")
def serve_spa_route(full_path: str):
    target = dist_dir / full_path
    if target.is_file():
        return FileResponse(target)
    if (dist_dir / "index.html").exists():
        return FileResponse(dist_dir / "index.html")
    raise HTTPException(status_code=404, detail="Page not found")
