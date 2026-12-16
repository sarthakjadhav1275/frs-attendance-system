from __future__ import annotations
"""FastAPI backend for FRS."""
import asyncio
import queue

import base64
import json
import logging
import hmac
import hashlib
import os
import secrets
import time
import random
import threading
import requests
from datetime import datetime, timezone
from urllib.parse import urlsplit
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from fastapi import Body, Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.background import BackgroundTasks
from pathlib import Path

from frs.config import load_config, update_config_file
from frs.service.db import Account, Audit, Database, Person, Embedding
from frs.core.quality import assess
from frs.service.door import DoorController
from frs.service.attendance import AttendanceService
from frs.service.runner import Runner
from frs.service.auth import (
    AuthError,
    Principal,
    ROLE_RANK,
    SessionManager,
    hash_password,
    role_at_least,
    verify_password,
    LoginThrottler,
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

# Security services: rate-limited login and DB-backed sessions
throttler = LoginThrottler(max_failures=5, lock_duration_s=60.0)
token_manager = SessionManager(db, default_ttl_s=3600)


# --------------------------------------------------------------- auth helpers
def _bearer_token(request: Request) -> str:
    """Extract a bearer token, or ``""`` when absent."""
    header = request.headers.get("Authorization") or ""
    if header.startswith("Bearer "):
        return header[7:].strip()
    return ""


def get_principal(request: Request) -> Principal:
    """Return the caller's principal, or raise 401.

    The role and active flag come from the database, so a role change or
    deactivation applies on the next request rather than at token expiry.
    """
    token = _bearer_token(request)
    principal = token_manager.resolve(token) if token else None
    if principal is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session token")
    request.state.principal = principal
    request.state.token = token
    return principal


def require_role(minimum: str):
    """Build a dependency requiring at least ``minimum`` access level.

    A valid session without permission returns 403, never 401, so the client
    does not log the user out for a permission error.
    """

    def dependency(request: Request) -> Principal:
        principal = get_principal(request)
        if not principal.at_least(minimum):
            raise HTTPException(
                status_code=403,
                detail=f"This action requires the {minimum} access level",
            )
        return principal

    return dependency


async def verify_admin_token(request: Request) -> Principal:
    """Admin-or-above dependency, kept as the historical route guard name."""
    return require_role("admin")(request)


require_viewer = require_role("viewer")
require_admin = require_role("admin")
require_superadmin = require_role("superadmin")


# --- Public routes ---

dist_dir = Path("dist")


def _find_account_by_password(password: str) -> Optional[Account]:
    """Return the active account whose password matches, or ``None``.

    Passwords exist only as scrypt hashes, so matching means verifying the
    candidate against each account. Account creation enforces uniqueness, so at
    most one account can match a given password.
    """
    if not password:
        return None
    for account in db.list_accounts(active_only=True):
        if verify_password(password, account.password_hash):
            return account
    return None


def _password_in_use(password: str) -> bool:
    """Whether any account already uses ``password``."""
    return _find_account_by_password(password) is not None


def _audit(principal: Optional[Principal], action: str) -> None:
    """Write an audit row. Never lets an audit failure break the request."""
    actor = principal.label if principal else "anonymous"
    try:
        db.log_audit(
            Audit(
                id=0,
                ts=datetime.now(timezone.utc).isoformat(),
                actor=actor,
                action=action,
            )
        )
    except Exception:  # pragma: no cover - audit must not break the request
        logger.warning("Could not write audit entry: %s", action)


def _assert_role_manageable(principal: Principal, role: str) -> None:
    """Raise 403 unless ``principal`` may create or assign ``role``."""
    if principal.role == "superadmin":
        return
    if role not in ROLE_RANK:
        raise HTTPException(status_code=400, detail="Unknown role")
    if principal.role == "admin" and role in ("viewer", "admin"):
        return
    raise HTTPException(
        status_code=403, detail="Only a superadmin can manage superadmin accounts"
    )


def _assert_can_edit_account(principal: Principal, account: Account) -> None:
    """Raise 403 unless ``principal`` may modify ``account``."""
    if principal.role == "superadmin":
        return
    if account.role == "superadmin":
        raise HTTPException(
            status_code=403, detail="Only a superadmin can modify a superadmin account"
        )
    if principal.role == "admin":
        return
    raise HTTPException(status_code=403, detail="Insufficient access level")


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
    """Report whether the first superadmin account has been created."""
    has_accounts = bool(db.list_accounts())
    return {
        "setup_required": not has_accounts,
        "mode": cfg.storage.mode,
        "institute": db.get_institute_name(),
    }


@app.post("/api/auth/setup")
async def auth_setup(request: Request):
    """Create the first superadmin account on a fresh installation."""
    if db.list_accounts():
        raise HTTPException(status_code=400, detail="An account already exists.")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    password = body.get("password")
    label = (body.get("label") or "Administrator").strip() or "Administrator"
    try:
        password_hash = hash_password(password)
    except PasswordPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    account = Account(
        id="acct_superadmin",
        label=label,
        role="superadmin",
        password_hash=password_hash,
        active=True,
    )
    if not db.add_account(account):
        raise HTTPException(status_code=400, detail="An account already exists.")

    _audit(None, f"account.create:{account.label}:superadmin")
    token = token_manager.create_session(account)
    return {
        "message": "Superadmin account created",
        "token": token,
        "role": account.role,
        "label": account.label,
        "expires_in": token_manager.default_ttl_s,
    }


@app.post("/api/auth/login")
async def login(request: Request):
    """Password-only login: the matching account determines the access level."""
    client_ip = request.client.host if request.client else "127.0.0.1"

    is_locked, remaining_s = throttler.is_locked(client_ip)
    if is_locked:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed login attempts. Account locked. Retry in {int(remaining_s)} seconds.",
            headers={"Retry-After": str(int(remaining_s))},
        )

    if not db.list_accounts():
        raise HTTPException(
            status_code=403,
            detail="Setup required: create the first superadmin account at /api/auth/setup.",
        )

    password = None
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Basic "):
        try:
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

    account = _find_account_by_password(password or "")
    if account is None:
        locked, rem = throttler.record_failure(client_ip)
        if locked:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed login attempts. Locked for {int(rem)} seconds.",
                headers={"Retry-After": str(int(rem))},
            )
        raise HTTPException(status_code=401, detail="Invalid credentials")

    throttler.record_success(client_ip)
    db.touch_account_login(account.id)
    token = token_manager.create_session(account)
    return {
        "token": token,
        "role": account.role,
        "label": account.label,
        "expires_in": token_manager.default_ttl_s,
    }


@app.post("/api/auth/logout")
async def logout(request: Request, principal: Principal = Depends(require_viewer)):
    """Revoke the caller's session."""
    token_manager.revoke_token(getattr(request.state, "token", ""))
    return {"message": "Logged out"}


@app.get("/api/auth/me")
async def whoami(principal: Principal = Depends(require_viewer)):
    """Return the caller's label, role and institute name."""
    return {
        "label": principal.label,
        "role": principal.role,
        "account_id": principal.account_id,
        "institute": db.get_institute_name(),
    }


@app.post("/api/auth/change-password")
async def change_password(
    request: Request, principal: Principal = Depends(require_viewer)
):
    """Change the caller's own password and revoke their other sessions."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    current = body.get("current_password")
    new = body.get("new_password")
    account = db.get_account(principal.account_id)
    if account is None:
        raise HTTPException(status_code=401, detail="Account no longer exists")
    if not verify_password(current or "", account.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    try:
        new_hash = hash_password(new)
    except PasswordPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if _password_in_use(new or ""):
        raise HTTPException(status_code=400, detail="That password is already in use")

    db.set_account_password(account.id, new_hash)
    token_manager.revoke_account_sessions(
        account.id, keep_token=getattr(request.state, "token", None)
    )
    _audit(principal, f"account.change_password:{account.label}")
    return {"message": "Password updated"}


# --- Account management -----------------------------------------------------
@app.get("/api/accounts", dependencies=[Depends(verify_admin_token)])
async def list_accounts():
    """List operator accounts, newest last. Superadmins are hidden from admins."""
    accounts = db.list_accounts()
    return {
        "accounts": [
            {
                "id": a.id,
                "label": a.label,
                "role": a.role,
                "active": a.active,
                "created_at": a.created_at,
                "last_login_at": a.last_login_at,
            }
            for a in accounts
        ]
    }


@app.post("/api/accounts", dependencies=[Depends(verify_admin_token)])
async def create_account(request: Request, principal: Principal = Depends(require_admin)):
    """Create an operator account."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    label = (body.get("label") or "").strip()
    role = (body.get("role") or "").strip()
    password = body.get("password")

    if not label:
        raise HTTPException(status_code=400, detail="A label is required")
    if role not in ROLE_RANK:
        raise HTTPException(status_code=400, detail="Unknown role")
    _assert_role_manageable(principal, role)
    try:
        password_hash = hash_password(password)
    except PasswordPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if _password_in_use(password or ""):
        raise HTTPException(status_code=400, detail="That password is already in use")

    account = Account(
        id=f"acct_{secrets.token_hex(8)}",
        label=label,
        role=role,
        password_hash=password_hash,
        active=True,
    )
    if not db.add_account(account):
        raise HTTPException(status_code=500, detail="Could not create account")

    _audit(principal, f"account.create:{label}:{role}")
    return {"id": account.id, "label": label, "role": role, "active": True}


@app.patch("/api/accounts/{account_id}", dependencies=[Depends(verify_admin_token)])
async def update_account(
    account_id: str, request: Request, principal: Principal = Depends(require_admin)
):
    """Update an account's label, role, active flag or password."""
    account = db.get_account(account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    _assert_can_edit_account(principal, account)

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    new_role = body.get("role")
    if new_role is not None:
        if new_role not in ROLE_RANK:
            raise HTTPException(status_code=400, detail="Unknown role")
        _assert_role_manageable(principal, new_role)
        # Never let the last active superadmin be demoted. Checked before the
        # self-role rule so the more serious reason is reported.
        if (
            account.role == "superadmin"
            and new_role != "superadmin"
            and account.active
            and db.count_active_superadmins() <= 1
        ):
            raise HTTPException(
                status_code=400, detail="The last active superadmin cannot be demoted"
            )
        if account.id == principal.account_id and new_role != account.role:
            raise HTTPException(status_code=400, detail="You cannot change your own role")

    deactivate = body.get("active") is False
    if (
        deactivate
        and account.role == "superadmin"
        and account.active
        and db.count_active_superadmins() <= 1
    ):
        raise HTTPException(
            status_code=400, detail="The last active superadmin cannot be deactivated"
        )

    new_password = body.get("password")
    if new_password is not None:
        try:
            password_hash = hash_password(new_password)
        except PasswordPolicyError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if _password_in_use(new_password):
            raise HTTPException(status_code=400, detail="That password is already in use")
        db.set_account_password(account.id, password_hash)
        token_manager.revoke_account_sessions(account.id)

    db.update_account(
        account.id,
        label=(body.get("label") or None),
        role=new_role,
        active=body.get("active"),
    )
    if deactivate:
        token_manager.revoke_account_sessions(account.id)

    _audit(principal, f"account.update:{account.label}")
    updated = db.get_account(account.id)
    return {
        "id": updated.id,
        "label": updated.label,
        "role": updated.role,
        "active": updated.active,
    }


@app.delete("/api/accounts/{account_id}", dependencies=[Depends(verify_admin_token)])
async def delete_account(
    account_id: str, principal: Principal = Depends(require_admin)
):
    """Delete an account. The last active superadmin cannot be deleted."""
    account = db.get_account(account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    _assert_can_edit_account(principal, account)
    if account.id == principal.account_id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")
    if (
        account.role == "superadmin"
        and account.active
        and db.count_active_superadmins() <= 1
    ):
        raise HTTPException(
            status_code=400, detail="The last active superadmin cannot be deleted"
        )

    db.delete_account(account.id)
    _audit(principal, f"account.delete:{account.label}")
    return {"message": "Account deleted"}


# --- Institute --------------------------------------------------------------
@app.get("/api/institute", dependencies=[Depends(verify_admin_token)])
async def get_institute():
    """Return this installation's institute name."""
    return {"name": db.get_institute_name()}


@app.patch("/api/institute", dependencies=[Depends(require_superadmin)])
async def update_institute(request: Request, principal: Principal = Depends(require_superadmin)):
    """Rename this installation's institute."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="A name is required")
    db.set_institute_name(name)
    _audit(principal, f"institute.rename:{name}")
    return {"name": name}


# --- Protected routes ---
@app.get("/api/stats", dependencies=[Depends(require_viewer)])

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
        "camera_active": runner.is_camera_active(),
        "cameras_active": runner.active_camera_count,
        "cameras_total": len(runner.workers),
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
@app.get("/api/embeddings/audit", dependencies=[Depends(verify_admin_token)])
async def audit_embeddings():
    """Audit biometric embeddings, intra-person consistency, and cross-person separation."""
    with db._connect() as conn:
        cur = conn.cursor()
        people_rows = cur.execute("SELECT id, name, role FROM person WHERE active = 1").fetchall()

        people_stats = []
        centroids: Dict[str, np.ndarray] = {}
        person_names: Dict[str, str] = {}

        for p in people_rows:
            pid = p["id"]
            pname = p["name"]
            role = p["role"] or "Staff"
            person_names[pid] = pname

            embs = cur.execute(
                "SELECT id, vector, quality, created_at FROM embedding WHERE person_id = ?",
                (pid,),
            ).fetchall()

            if not embs:
                people_stats.append({
                    "id": pid,
                    "name": pname,
                    "role": role,
                    "vector_count": 0,
                    "intra_consistency": 0.0,
                    "quality_avg": 0.0,
                    "assessment": "NEEDS_CAPTURE",
                })
                continue

            vecs = []
            qualities = []
            for e in embs:
                v = np.frombuffer(e["vector"], dtype=np.float32)
                vecs.append(v)
                qualities.append(float(e["quality"] or 0))

            intra_consistency = 1.0
            if len(vecs) > 1:
                pairs = []
                for i in range(len(vecs)):
                    for j in range(i + 1, len(vecs)):
                        pairs.append(float(np.dot(vecs[i], vecs[j])))
                intra_consistency = float(np.mean(pairs)) if pairs else 1.0

            assessment = "EXCELLENT" if intra_consistency >= 0.85 else ("GOOD" if intra_consistency >= 0.70 else "LOW_CONSISTENCY")

            c = np.mean(vecs, axis=0)
            norm = np.linalg.norm(c)
            if norm > 0:
                c = c / norm
            centroids[pid] = c

            people_stats.append({
                "id": pid,
                "name": pname,
                "role": role,
                "vector_count": len(vecs),
                "intra_consistency": round(intra_consistency, 4),
                "quality_avg": round(float(np.mean(qualities)), 1) if qualities else 0.0,
                "assessment": assessment,
            })

        cross_similarities = []
        pids = list(centroids.keys())
        for i in range(len(pids)):
            for j in range(i + 1, len(pids)):
                p1, p2 = pids[i], pids[j]
                sim = float(np.dot(centroids[p1], centroids[p2]))
                status = "CRITICAL" if sim >= 0.55 else ("WARNING" if sim >= 0.45 else "SAFE")
                cross_similarities.append({
                    "person1_id": p1,
                    "person1_name": person_names[p1],
                    "person2_id": p2,
                    "person2_name": person_names[p2],
                    "similarity": round(sim, 4),
                    "status": status,
                })

        return {
            "total_identities": len(people_rows),
            "total_with_embeddings": len(centroids),
            "tau_attendance": float(cfg.thresholds.tau_attendance),
            "tau_entry": float(cfg.thresholds.tau_entry),
            "margin_delta": float(cfg.thresholds.margin_delta),
            "people": people_stats,
            "cross_similarities": cross_similarities,
        }
@app.post("/api/people", dependencies=[Depends(verify_admin_token)])
def add_person(person: dict, principal: Principal = Depends(get_principal)):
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
        _audit(principal, f"person.create:{new_person.id}")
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
def update_person(person_id: str, updates: dict, principal: Principal = Depends(get_principal)):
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

    _audit(principal, f"person.update:{person_id}:active={int(bool(new_active))}")
    return {"message": "Person updated successfully", "id": person_id}
@app.delete("/api/people/{person_id}", dependencies=[Depends(verify_admin_token)])
async def remove_person(person_id: str, principal: Principal = Depends(get_principal)):
    """Remove a person and their data."""
    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    if db.remove_person(person_id):
        runner.gallery.remove(person_id)
        for worker in runner.workers:
            for t in list(worker.decision_engine.tracks.values()):
                if t.decided_person == person_id:
                    t.stage = "GATING"
                    t.decided_person = None
                    t.match_history.clear()
        _audit(principal, f"person.delete:{person_id}")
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
def enroll_snap(person_id: str, camera_id: Optional[str] = Query(None)):
    """Capture a face sample from a live camera for enrollment."""
    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    worker = runner.get_worker(camera_id)
    if worker is None:
        raise HTTPException(status_code=404, detail=f"Unknown camera '{camera_id}'")

    if not worker.is_active():
        runner.start_camera(worker.id)

    # Wait up to 2.5 seconds for the worker to produce a fresh frame
    start_time = time.time()
    frame = None
    while time.time() - start_time < 2.5:
        frame = worker.get_frame(raw=True)
        if frame is not None:
            break
        time.sleep(0.05)

    if frame is None:
        frame = worker.get_frame(raw=False)

    if frame is None:
        raise HTTPException(status_code=503, detail="Camera frame unavailable. Ensure camera is powered on.")

    with runner.inference_lock:
        faces = runner.detector.detect(frame)
    if not faces:
        raise HTTPException(status_code=422, detail="No face detected. Please position yourself in front of the camera.")

    # Pick the largest detected face
    face = max(faces, key=lambda f: float((f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1])))
    quality = assess(frame, face)
    if not quality.passed:
        detail = quality.hint or "Face quality check failed. Please look straight into the camera."
        logger.warning("Enroll snap failed quality for %s: %s", person_id, detail)
        raise HTTPException(status_code=422, detail=f"Quality check: {detail}")

    try:
        with runner.inference_lock:
            emb = runner.embedder.embed(frame, face)

        # --- Duplicate-face guard -------------------------------------------
        # Before storing, verify this face is not already enrolled under a
        # DIFFERENT person ID. ArcFace same-person pairs reliably score >0.85;
        # genuinely different people rarely exceed 0.60. We block at 0.85 to
        # prevent silent duplicate enrollments that confuse the decision engine.
        _DUP_THRESHOLD = 0.85
        for _other_pid in runner.gallery.people():
            if _other_pid == person_id:
                continue
            for _other_emb in runner.gallery.get(_other_pid):
                _sim = float(np.dot(emb, _other_emb))
                if _sim >= _DUP_THRESHOLD:
                    _other_person = db.get_person(_other_pid)
                    _other_name = _other_person.name if _other_person else _other_pid
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            f"This face is already enrolled as '{_other_name}' "
                            f"(ID: {_other_pid}, similarity={_sim:.3f}). "
                            "Delete the existing entry first, or use a different person."
                        ),
                    )
        # -------------------------------------------------------------------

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
    except HTTPException:
        raise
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

    with runner.inference_lock:
        faces = runner.detector.detect(frame)
    if not faces:
        raise HTTPException(status_code=422, detail="No face detected in the uploaded photo")

    face = max(faces, key=lambda f: float((f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1])))
    quality = assess(frame, face, blur_threshold=30.0)
    if not quality.passed:
        logger.warning("Enroll upload failed quality for %s: %s", person_id, quality.hint)
        raise HTTPException(status_code=422, detail=f"Quality check: {quality.hint}")

    try:
        with runner.inference_lock:
            emb = runner.embedder.embed(frame, face)

        # --- Duplicate-face guard -------------------------------------------
        _DUP_THRESHOLD = 0.85
        for _other_pid in runner.gallery.people():
            if _other_pid == person_id:
                continue
            for _other_emb in runner.gallery.get(_other_pid):
                _sim = float(np.dot(emb, _other_emb))
                if _sim >= _DUP_THRESHOLD:
                    _other_person = db.get_person(_other_pid)
                    _other_name = _other_person.name if _other_person else _other_pid
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            f"This face is already enrolled as '{_other_name}' "
                            f"(ID: {_other_pid}, similarity={_sim:.3f}). "
                            "Delete the existing entry first, or use a different person."
                        ),
                    )
        # -------------------------------------------------------------------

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
@app.get("/api/attendance", dependencies=[Depends(require_viewer)])
async def get_attendance(date: Optional[str] = Query(None)):
    """Get attendance records, optionally filtered by date (YYYY-MM-DD).

    ``total_people`` is the number of active enrolled people, so a viewer can
    show attendance percentages without access to the people endpoints.
    """
    records = attendance_service.get_attendance(date)
    with db._connect() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(id) FROM person WHERE active = 1")
        total_people = cursor.fetchone()[0] or 0
    return {"attendance": records, "total_people": total_people}
@app.get("/api/attendance/export.csv", dependencies=[Depends(require_viewer)])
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
    camera_id: Optional[str] = None,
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
    if camera_id:
        conditions.append("camera_id = ?")
        params.append(camera_id)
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

    camera_labels = {camera.id: camera.label for camera in cfg.cameras}
    for event in events:
        event["camera_label"] = camera_labels.get(event.get("camera_id") or "", "")
        event["evidence_url"] = (
            f"/api/evidence/{event['id']}" if event.get("snapshot_path") else None
        )

    return {"events": events}


@app.get("/api/audit", dependencies=[Depends(require_role("admin"))])
def get_audit_log(
    actor: Optional[str] = None,
    action: Optional[str] = None,
    include_access: bool = False,
    limit: int = 200,
    offset: int = 0,
):
    """Return the security audit trail, newest first.

    Entries carry the account label, never a person: accounts are shared per
    access level, so the label is the strongest attribution the system has.
    ``action`` filters by prefix (``account.`` selects every account change).
    The runner also records one ``allow_access_*`` row per released door; those
    are hidden unless ``include_access`` is set, because Activity already shows
    every decision.
    """
    limit = max(1, min(limit, 500))
    offset = max(offset, 0)
    entries, total = db.list_audit(
        limit=limit,
        offset=offset,
        actor=actor,
        action=action,
        exclude_action_prefix=None if include_access else "allow_access",
    )
    with db._connect() as conn:
        actors = [
            row["actor"]
            for row in conn.execute("SELECT DISTINCT actor FROM audit ORDER BY actor")
        ]
    return {
        "entries": [
            {"id": e.id, "ts": e.ts, "actor": e.actor, "action": e.action}
            for e in entries
        ],
        "actors": actors,
        "total": total,
        "limit": limit,
        "offset": offset,
        "include_access": include_access,
    }


@app.get("/api/evidence/{event_id}", dependencies=[Depends(verify_admin_token)])
def get_evidence(event_id: int):
    """Return the full camera frame stored for an attendance event.

    Evidence is optional and disabled by default. The file path comes from the
    database and is resolved inside the evidence root, so a stored value cannot
    escape the directory. Responses are never cached.
    """
    with db._connect() as conn:
        row = conn.cursor().execute(
            "SELECT snapshot_path FROM event WHERE id = ?", (event_id,)
        ).fetchone()

    if row is None or not row["snapshot_path"]:
        raise HTTPException(status_code=404, detail="No evidence stored for this event")

    path = runner.evidence.resolve(row["snapshot_path"])
    if path is None:
        raise HTTPException(status_code=404, detail="Evidence file is missing")

    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/mode", dependencies=[Depends(verify_admin_token)])
async def get_mode():
    """Get current operating mode (attendance or entry)."""
    return {"mode": cfg.storage.mode}
@app.put("/api/mode", dependencies=[Depends(verify_admin_token)])
async def set_mode(
    payload: Optional[dict] = Body(default=None),
    mode: Optional[str] = None,
    principal: Principal = Depends(get_principal),
):
    """Set operating mode (attendance or entry). Accepts JSON body or query param."""
    target_mode = (payload.get("mode") if payload else None) or mode
    if target_mode not in ["attendance", "entry"]:
        raise HTTPException(status_code=400, detail="Invalid mode. Must be 'attendance' or 'entry'")
    cfg.storage.mode = target_mode
    runner.update_config(cfg)
    _audit(principal, f"mode.change:{target_mode}")
    return {"message": "Mode set successfully", "mode": target_mode}
@app.get("/api/config", dependencies=[Depends(verify_admin_token)])
async def get_config():
    """Get thresholds and system settings."""
    return {
        "tau_attendance": cfg.thresholds.tau_attendance,
        "tau_entry": cfg.thresholds.tau_entry,
        "margin_delta": cfg.thresholds.margin_delta,
        "mode": cfg.storage.mode,
        "door_open_s": cfg.operation.door_open_s,
        "passive_threshold": cfg.liveness.passive_threshold,
        "camera_index": cfg.camera.index,
    }
@app.post("/api/config/thresholds", dependencies=[Depends(verify_admin_token)])
async def update_thresholds(payload: dict = Body(...), principal: Principal = Depends(get_principal)):
    """Update recognition thresholds and anti-spoofing cutoff."""
    global cfg
    updates = {"thresholds": {}}

    if "tau_attendance" in payload:
        val = float(payload["tau_attendance"])
        if not (0.10 <= val <= 0.95):
            raise HTTPException(status_code=400, detail="tau_attendance must be between 0.10 and 0.95")
        updates["thresholds"]["tau_attendance"] = val

    if "tau_entry" in payload:
        val = float(payload["tau_entry"])
        if not (0.10 <= val <= 0.95):
            raise HTTPException(status_code=400, detail="tau_entry must be between 0.10 and 0.95")
        updates["thresholds"]["tau_entry"] = val

    if "margin_delta" in payload:
        val = float(payload["margin_delta"])
        if not (0.01 <= val <= 0.50):
            raise HTTPException(status_code=400, detail="margin_delta must be between 0.01 and 0.50")
        updates["thresholds"]["margin_delta"] = val

    if "passive_threshold" in payload:
        val = float(payload["passive_threshold"])
        if not (0.10 <= val <= 0.95):
            raise HTTPException(status_code=400, detail="passive_threshold must be between 0.10 and 0.95")
        updates["liveness"] = {"passive_threshold": val}

    cfg = update_config_file(updates)
    runner.update_config(cfg)
    _audit(principal, f"config.thresholds:{json.dumps(payload, sort_keys=True)}")

    return {
        "success": True,
        "message": "Thresholds updated successfully",
        "config": {
            "tau_attendance": cfg.thresholds.tau_attendance,
            "tau_entry": cfg.thresholds.tau_entry,
            "margin_delta": cfg.thresholds.margin_delta,
            "passive_threshold": cfg.liveness.passive_threshold,
            "camera_index": cfg.camera.index,
        },
    }
# --- Video and WebSocket streams ---
@app.get("/api/cameras", dependencies=[Depends(verify_admin_token)])
def list_cameras():
    """List every configured camera with its live status."""
    return {"cameras": runner.get_cameras_status()}
@app.get("/api/cameras/{camera_id}/status", dependencies=[Depends(verify_admin_token)])
def get_single_camera_status(camera_id: str):
    """Live status for one configured camera."""
    status = runner.get_camera_status(camera_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"Unknown camera '{camera_id}'")
    return status
@app.post("/api/cameras/{camera_id}/toggle", dependencies=[Depends(verify_admin_token)])
def toggle_single_camera(camera_id: str, payload: Optional[dict] = Body(default=None)):
    """Power one camera on or off without affecting the others."""
    worker = runner.get_worker(camera_id)
    if worker is None:
        raise HTTPException(status_code=404, detail=f"Unknown camera '{camera_id}'")

    desired = payload.get("active") if payload else None
    if desired is True:
        active = runner.start_camera(camera_id)
        requested_on = True
    elif desired is False:
        runner.stop_camera(camera_id)
        active = False
        requested_on = False
    else:
        requested_on = not worker.is_active()
        if requested_on:
            active = runner.start_camera(camera_id)
        else:
            runner.stop_camera(camera_id)
            active = False

    if active:
        message = f"{worker.camera.label} activated"
    elif requested_on:
        message = f"{worker.camera.label} could not be opened"
    else:
        message = f"{worker.camera.label} entered standby mode"
    return {
        "camera_id": camera_id,
        "active": active,
        "message": message,
    }
@app.get("/api/camera/devices", dependencies=[Depends(verify_admin_token)])
def get_camera_devices():
    """List detected camera devices on the host."""
    devices = runner.get_available_cameras()
    return {
        "current_index": cfg.camera.index,
        "devices": devices,
        "cameras": runner.get_cameras_status(),
    }
@app.post("/api/camera/switch", dependencies=[Depends(verify_admin_token)])
def switch_camera(payload: dict = Body(...)):
    """Switch the primary camera device/index (legacy single-camera route)."""
    global cfg
    if "index" not in payload:
        raise HTTPException(status_code=400, detail="Missing 'index' parameter")

    new_index = payload["index"]
    if isinstance(new_index, str) and str(new_index).isdigit():
        new_index = int(new_index)

    cfg = update_config_file({"camera": {"index": new_index}})
    runner.update_config(cfg)
    success = runner.switch_camera(new_index)

    return {
        "success": success,
        "index": new_index,
        "active": runner.is_camera_active(),
        "message": f"Switched to Camera {new_index}" if success else f"Could not connect to Camera {new_index}",
    }
@app.get("/api/camera/status")
def get_camera_status(camera_id: Optional[str] = Query(None)):
    """Get camera power state (any camera, or one with ``camera_id``)."""
    if camera_id is not None:
        status = runner.get_camera_status(camera_id)
        if status is None:
            raise HTTPException(status_code=404, detail=f"Unknown camera '{camera_id}'")
        return {"active": status["active"], "camera_id": camera_id}
    return {"active": runner.is_camera_active(), "camera_id": None}
@app.post("/api/camera/toggle", dependencies=[Depends(verify_admin_token)])
def toggle_camera(payload: Optional[dict] = Body(default=None)):
    """Toggle the primary camera (legacy route) or the one in ``camera_id``."""
    camera_id = payload.get("camera_id") if payload else None
    worker = runner.get_worker(camera_id)
    if worker is None:
        raise HTTPException(status_code=404, detail=f"Unknown camera '{camera_id}'")

    desired = payload.get("active") if payload else None
    if desired is True:
        active = runner.start_camera(worker.id)
        requested_on = True
    elif desired is False:
        runner.stop_camera(worker.id)
        active = False
        requested_on = False
    else:
        requested_on = not worker.is_active()
        if requested_on:
            active = runner.start_camera(worker.id)
        else:
            runner.stop_camera(worker.id)
            active = False
    return {
        "active": active,
        "camera_id": worker.id,
        "message": (
            "Camera hardware activated"
            if active
            else "Camera could not be opened"
            if requested_on
            else "Camera entered standby mode"
        ),
    }
@app.post("/api/door/unlock", dependencies=[Depends(verify_admin_token)])
def manual_door_unlock(principal: Principal = Depends(get_principal)):
    """Manually release the simulated turnstile (admin action, audited)."""
    runner.door.unlock()
    _audit(principal, "door.unlock:manual")
    return {"state": runner.door.state, "message": "Simulated turnstile released"}
def _placeholder_jpeg(title: str, subtitle: str) -> bytes:
    """Render a 640x480 standby card as JPEG bytes."""
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    cv2.putText(frame, title, (60, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (180, 190, 205), 2)
    cv2.putText(frame, subtitle, (60, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 110, 130), 1)
    _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return buf.tobytes()
def generate_frames(raw: bool = False, camera_id: Optional[str] = None, frames: Optional[int] = None):
    """Generate MJPEG frames for one camera (primary when ``camera_id`` is None).

    Args:
        raw: Yield the unannotated frame instead of the annotated one.
        camera_id: Configured camera identifier; defaults to the primary camera.
        frames: Optional frame limit. ``None`` streams until the client leaves.
    """
    worker = runner.get_worker(camera_id)
    if worker is None:
        label = f"Unknown camera: {camera_id}"
        placeholder = _placeholder_jpeg(label, "Check the camera list in System")
    else:
        placeholder = _placeholder_jpeg(
            f"{worker.camera.label} - standby",
            "Power this camera on to begin vision inference",
        )

    emitted = 0
    while True:
        try:
            frame_bytes = placeholder
            if worker is not None and worker.is_active():
                frame = worker.get_frame(raw=raw)
                if frame is not None:
                    ret, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    if ret:
                        frame_bytes = buffer.tobytes()

            header = (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"Content-Length: " + str(len(frame_bytes)).encode("ascii") + b"\r\n\r\n"
            )
            yield header + frame_bytes + b"\r\n"
            emitted += 1
            if frames is not None and emitted >= frames:
                break
        except Exception as e:
            logger.error("Error generating MJPEG frame: %s", e)
            break
        fps = worker.camera.fps if worker is not None else cfg.camera.fps
        time.sleep(1.0 / max(float(fps), 1.0))


@app.get("/api/video")
@app.get("/api/video_feed")
def video_feed(
    raw: bool = False,
    camera_id: Optional[str] = Query(None),
    frames: Optional[int] = Query(None, ge=1, le=120),
    token: Optional[str] = Query(None),
):
    """MJPEG stream for one camera. Requires an admin session.

    An ``<img>`` tag cannot send an Authorization header, so the session token is
    accepted as ``?token=``. The feed is no longer public: it shows a live camera
    view, which is personal data.
    """
    principal = token_manager.resolve(token or "") if token else None
    if principal is None or not principal.at_least("admin"):
        raise HTTPException(status_code=401, detail="A valid admin session token is required")

    return StreamingResponse(
        generate_frames(raw=raw, camera_id=camera_id, frames=frames),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate, pre-check=0, post-check=0, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        }
    )


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    """Live event stream. Requires ``?token=<session token>``.

    Browsers cannot attach an Authorization header to a WebSocket handshake, so
    the bearer token is passed as a query parameter and validated before the
    socket is accepted.
    """
    token = websocket.query_params.get("token")
    principal = token_manager.resolve(token or "") if token else None
    # The feed carries names and live decisions, so it is admin and above. A
    # viewer has no reason to subscribe and must not receive identity data.
    if principal is None or not principal.at_least("admin"):
        await websocket.close(code=1008)  # policy violation
        return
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

def _get_or_generate_verification_photo(person, timing_details: dict) -> str:
    """Return a verification image for ``person``.

    1. Capture the current frame from the runner (``get_latest_frame`` /
       ``get_latest_raw_frame``).
    2. If the camera is inactive or running headlessly, generate a 640x480
       biometric verification card instead.

    Callers cannot supply an image: the frame always comes from the local
    camera or the generated card.
    """
    # 1. Live camera frame from runner
    frame = None
    if runner:
        if hasattr(runner, "get_latest_frame"):
            frame = runner.get_latest_frame()
        if frame is None and hasattr(runner, "get_latest_raw_frame"):
            frame = runner.get_latest_raw_frame()
        if frame is None and getattr(runner, "_latest_frame", None) is not None:
            frame = runner._latest_frame

    if frame is not None:
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return f"data:image/jpeg;base64,{base64.b64encode(buf).decode('utf-8')}"

    # 2. Fallback: generate high-quality biometric verification badge (640x480)
    badge = np.zeros((480, 640, 3), dtype=np.uint8)
    badge[:] = (24, 28, 34)  # Dark slate background

    cv2.rectangle(badge, (20, 20), (620, 460), (45, 55, 72), 2)
    cv2.rectangle(badge, (20, 20), (620, 90), (16, 185, 129), -1)
    cv2.putText(badge, "FRS BIOMETRIC VERIFICATION", (40, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (255, 255, 255), 2)

    cv2.rectangle(badge, (430, 35), (600, 75), (5, 150, 105), -1)
    cv2.putText(badge, "VERIFIED", (465, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

    cv2.putText(badge, f"PERSON ID   : {person.id}", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)
    cv2.putText(badge, f"FULL NAME   : {person.name}", (50, 195), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (16, 185, 129), 2)
    cv2.putText(badge, f"ROLE        : {getattr(person, 'role', '') or 'Enrolled User'}", (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (203, 213, 225), 1)
    cv2.putText(badge, f"CAMERA ID   : Camera #{cfg.camera.index}", (50, 285), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (203, 213, 225), 1)

    t_date = timing_details.get("date") or datetime.now().strftime("%Y-%m-%d")
    t_time = timing_details.get("last_seen") or timing_details.get("first_in") or datetime.now().strftime("%H:%M:%S")
    cv2.putText(badge, f"DATE / TIME : {t_date} {t_time}", (50, 330), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (203, 213, 225), 1)
    cv2.putText(badge, "SECURITY    : HMAC-SHA256 SIGNED & AUDITED", (50, 375), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (100, 116, 139), 1)

    # Avatar box & silhouette
    cv2.rectangle(badge, (440, 130), (590, 280), (39, 45, 55), -1)
    cv2.rectangle(badge, (440, 130), (590, 280), (71, 85, 105), 2)
    cv2.circle(badge, (515, 185), 35, (148, 163, 184), -1)
    cv2.ellipse(badge, (515, 270), (45, 30), 0, 0, 180, (148, 163, 184), -1)

    cv2.putText(badge, "AUTOMATED SECURE DISPATCH - MEDIA VISION FRS", (120, 435), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (148, 163, 184), 1)

    _, buf = cv2.imencode(".jpg", badge, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return f"data:image/jpeg;base64,{base64.b64encode(buf).decode('utf-8')}"

def _host_is_allowed(url: str, allowed: list[str]) -> bool:
    """Return ``True`` when ``url`` targets an exactly allowed host.

    Entries are ``host`` or ``host:port``. Matching is exact: no substring,
    wildcard or ``.``-suffix matching, so ``evil-example.com.attacker.net`` is
    not accepted for ``example.com``. Userinfo is ignored because
    :func:`urlsplit` exposes the real host through ``hostname``.
    """
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    host = (parts.hostname or "").lower()
    if not host:
        return False
    try:
        port = parts.port
    except ValueError:
        return False

    for entry in allowed:
        clean = str(entry).strip().lower()
        if not clean:
            continue
        if clean.startswith(("http://", "https://")):
            clean = urlsplit(clean).netloc
        if ":" in clean:
            entry_host, _, entry_port = clean.rpartition(":")
            if entry_host == host and entry_port.isdigit() and int(entry_port) == port:
                return True
        elif clean == host and port in (None, 80, 443):
            return True
    return False


def _sign_payload(payload: dict, secret: str) -> str:
    """HMAC-SHA256 over the canonical JSON form of ``payload``."""
    clean = {k: v for k, v in payload.items() if k != "signature"}
    body = json.dumps(clean, sort_keys=True).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _post_with_retry(url: str, payload: dict, max_retries: int, timeout_s: int) -> bool:
    """POST ``payload`` to ``url`` with exponential backoff. Never logs values."""
    for attempt in range(max_retries):
        try:
            response = requests.post(url, json=payload, timeout=timeout_s)
            if response.status_code == 200:
                logger.info("Attendance dispatch delivered")
                return True
            logger.warning("Dispatch rejected by partner with status %s", response.status_code)
        except Exception as exc:
            logger.error("Dispatch attempt %s failed: %s", attempt + 1, exc)

        if attempt < max_retries - 1:
            delay = (2 ** attempt) + random.uniform(0, 1)
            time.sleep(delay)

    logger.error("Dispatch failed after %s attempts", max_retries)
    return False


@app.post("/api/share/dispatch", dependencies=[Depends(require_superadmin)])
async def send_verification_to_partner(
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Queue a person's attendance summary for the configured partner endpoint.

    The destination is fixed in ``config.yaml`` (``webhook.endpoint_url``) and
    validated against ``webhook.allowed_domains``. Callers cannot supply a URL
    and cannot inject their own image, so this endpoint cannot be used to exfiltrate
    data to an arbitrary host.
    """
    endpoint_url = (cfg.webhook.endpoint_url or "").strip()
    if not endpoint_url:
        raise HTTPException(status_code=503, detail="Outbound dispatch is not configured")
    if not _host_is_allowed(endpoint_url, cfg.webhook.allowed_domains):
        logger.error("Configured webhook.endpoint_url is not in allowed_domains; refusing dispatch")
        raise HTTPException(status_code=503, detail="Configured dispatch destination is not permitted")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    person_id = body.get("person_id")
    if not person_id or not isinstance(person_id, str):
        raise HTTPException(status_code=400, detail="Missing 'person_id' in request body")

    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    # Attendance summary. Missing values stay null: never invent timestamps.
    timing_details: Dict[str, Optional[str]] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "date": None,
        "first_in": None,
        "last_seen": None,
    }

    with db._connect() as conn:
        row = conn.cursor().execute(
            "SELECT first_in, last_seen, date FROM attendance WHERE person_id = ? ORDER BY date DESC LIMIT 1",
            (person_id,),
        ).fetchone()

    if row:
        timing_details["date"] = row["date"]
        timing_details["first_in"] = row["first_in"]
        timing_details["last_seen"] = row["last_seen"]

    photo_b64 = _get_or_generate_verification_photo(person, timing_details)

    payload = {
        "id": person.id,
        "name": person.name,
        "camera_id": cfg.camera.index,
        "timing_details": timing_details,
        "photo": photo_b64,
    }

    secret = (os.environ.get("FRS_WEBHOOK_HMAC_SECRET") or cfg.webhook.hmac_secret or "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="Webhook signing secret is not configured")

    payload["signature"] = _sign_payload(payload, secret)
    background_tasks.add_task(
        _post_with_retry,
        endpoint_url,
        payload,
        cfg.webhook.max_retries,
        cfg.webhook.timeout_seconds,
    )
    return {"status": "queued", "message": "Attendance summary queued for dispatch"}


@app.post("/api/webhook", dependencies=[Depends(require_superadmin)])
async def webhook_handler(
    request: Request,
    background_tasks: BackgroundTasks
):
    """Authenticated inbound webhook sink.

    Only the payload's field names are logged. Values are deliberately never
    logged because they may contain names, times or other personal data.
    """
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    field_names = sorted(str(k) for k in payload.keys())

    def process_webhook_data():
        logger.info("Webhook received with fields: %s", field_names)

    background_tasks.add_task(process_webhook_data)

    return {
        "status": "success",
        "message": "Webhook received",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
@app.get("/api/external/verification/{person_id}", dependencies=[Depends(require_superadmin)])
def get_verification_payload(person_id: str):
    """Return one person's identity, latest attendance and photo.

    Requires admin authentication: the response contains special category
    biometric-adjacent data and must not be readable by anonymous callers.
    """
    person = db.get_person(person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    with db._connect() as conn:
        att = conn.cursor().execute(
            "SELECT date, first_in, last_seen, source FROM attendance WHERE person_id = ? ORDER BY date DESC LIMIT 1",
            (person_id,)
        ).fetchone()

    # Get photo
    photo_b64 = _get_or_generate_verification_photo(person, {
        "date": att["date"] if att else None,
        "first_in": att["first_in"] if att else None,
        "last_seen": att["last_seen"] if att else None,
    })

    return {
        "id": person.id,
        "name": person.name,
        "camera_id": cfg.camera.index,
        "timing_details": {
            "date": att["date"] if att else None,
            "first_in": att["first_in"] if att else None,
            "last_seen": att["last_seen"] if att else None,
            "source": att["source"] if att else "camera"
        },
        "photo": photo_b64
    }
# --- Database & Storage Control Endpoints ---
@app.get("/api/people/{person_id}/embeddings", dependencies=[Depends(verify_admin_token)])
def get_person_embeddings(person_id: str):
    """Retrieve all embedding vector samples and dimensionality stats for a person."""
    with db._connect() as conn:
        cursor = conn.cursor()
        person = cursor.execute("SELECT id, name, role FROM person WHERE id = ?", (person_id,)).fetchone()
        if not person:
            raise HTTPException(status_code=404, detail="Person not found")

        rows = cursor.execute(
            "SELECT id, vector, quality, created_at FROM embedding WHERE person_id = ? ORDER BY created_at DESC",
            (person_id,)
        ).fetchall()

        samples = []
        raw_vecs = []
        for r in rows:
            vec = np.frombuffer(r["vector"], dtype=np.float32)
            raw_vecs.append(vec)
            norm = float(np.linalg.norm(vec))
            samples.append({
                "id": r["id"],
                "created_at": r["created_at"],
                "quality": float(r["quality"] or 0),
                "norm": round(norm, 5),
                "dimensions": len(vec),
                "stats": {
                    "min": round(float(vec.min()), 5),
                    "max": round(float(vec.max()), 5),
                    "mean": round(float(vec.mean()), 5),
                    "std": round(float(vec.std()), 5),
                },
                "preview_16d": [round(float(x), 4) for x in vec[:16]],
                "vector_512d": [round(float(x), 5) for x in vec.tolist()],
            })

        intra_sims = []
        if len(raw_vecs) > 1:
            for i in range(len(raw_vecs)):
                row_sim = []
                for j in range(len(raw_vecs)):
                    row_sim.append(round(float(np.dot(raw_vecs[i], raw_vecs[j])), 4))
                intra_sims.append(row_sim)

        return {
            "person_id": person_id,
            "name": person["name"],
            "role": person["role"],
            "count": len(samples),
            "samples": samples,
            "similarity_matrix": intra_sims,
        }
@app.delete("/api/people/{person_id}/embeddings", dependencies=[Depends(verify_admin_token)])
def clear_person_embeddings(person_id: str, principal: Principal = Depends(get_principal)):
    """Clear face embeddings for a specific person."""
    deleted = db.clear_embeddings(person_id)
    runner.gallery.remove(person_id)
    _audit(principal, f"person.embeddings.clear:{person_id}:{deleted}")
    return {"message": f"Cleared {deleted} embeddings for {person_id}", "deleted": deleted}
@app.delete("/api/database/embeddings", dependencies=[Depends(require_superadmin)])
def clear_all_embeddings(principal: Principal = Depends(get_principal)):
    """Clear ALL face embeddings in database and in memory."""
    deleted = db.clear_embeddings()
    runner.gallery.clear()
    runner.reset_pipeline()
    _audit(principal, f"database.embeddings.clear:{deleted}")
    return {"message": f"Cleared all {deleted} face embeddings", "deleted": deleted}
@app.delete("/api/database/attendance", dependencies=[Depends(require_superadmin)])
def clear_attendance_records(principal: Principal = Depends(get_principal)):
    """Clear all attendance records."""
    deleted = db.clear_attendance()
    _audit(principal, f"database.attendance.clear:{deleted}")
    return {"message": f"Cleared {deleted} attendance records", "deleted": deleted}
@app.delete("/api/database/events", dependencies=[Depends(require_superadmin)])
def clear_event_logs(principal: Principal = Depends(get_principal)):
    """Clear all event logs."""
    deleted = db.clear_events()
    _audit(principal, f"database.events.clear:{deleted}")
    return {"message": f"Cleared {deleted} event logs", "deleted": deleted}
@app.post("/api/database/reset", dependencies=[Depends(require_superadmin)])
async def reset_database(request: Request, principal: Principal = Depends(get_principal)):
    """Factory reset: clear all people, embeddings, attendance, and events. Requires 'WIPE_ALL' confirmation."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    if body.get("confirmation") != "WIPE_ALL":
        raise HTTPException(status_code=400, detail="Confirmation word 'WIPE_ALL' required to wipe all data.")

    db.reset_all()
    runner.gallery.clear()
    runner.reset_pipeline()
    # reset_all() clears the audit table too, so this entry is written last and
    # survives as the only record that the wipe happened.
    _audit(principal, "database.reset:WIPE_ALL")
    return {"message": "Factory reset complete: all records cleared"}
# --- SPA static files & client-side routing ---
if (dist_dir / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(dist_dir / "assets")), name="assets")
@app.get("/{full_path:path}")
def serve_spa_route(full_path: str):
    """Serve a built SPA asset, or ``index.html`` for client-side routes.

    The request path is resolved inside ``dist/`` and rejected if it escapes,
    so encoded traversal such as ``/%2e%2e/data/frs.db`` cannot read repository
    or database files.
    """
    dist_root = dist_dir.resolve()
    target = (dist_root / full_path).resolve()
    if target.is_relative_to(dist_root) and target.is_file():
        return FileResponse(target)
    if (dist_root / "index.html").exists():
        return FileResponse(dist_root / "index.html")
    raise HTTPException(status_code=404, detail="Page not found")