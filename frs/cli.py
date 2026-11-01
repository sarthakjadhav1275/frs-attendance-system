"""CLI for enrollment and live identification."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from frs.config import load_config
from frs.core.detect import Detector, Face
from frs.core.embed import Embedder
from frs.core.match import Gallery, MatchResult

# Gallery storage path
GALLERY_PATH = Path("data/gallery.npz")
GALLERY_PATH.parent.mkdir(parents=True, exist_ok=True)


def _load_gallery() -> Gallery:
    return Gallery.load(GALLERY_PATH)


def _save_gallery(gal: Gallery) -> None:
    gal.save(GALLERY_PATH)


def cmd_enroll(args: argparse.Namespace) -> int:
    """Enroll a person from webcam or folder of images."""
    cfg = load_config()
    name = args.name.strip()
    if not name:
        print("Error: --name is required")
        return 1

    gal = _load_gallery()
    if name in gal:
        print(f"Person '{name}' already exists. Use a different name or remove first.")
        return 1

    det = Detector()
    emb = Embedder()
    captures = 0
    needed = cfg.operation.enroll_images_needed

    if args.folder:
        # Enroll from folder
        folder = Path(args.folder)
        if not folder.exists():
            print(f"Folder not found: {folder}")
            return 1
        imgs = list(folder.glob("*.jpg")) + list(folder.glob("*.png"))
        if not imgs:
            print(f"No images in {folder}")
            return 1
        print(f"Enrolling {name} from {len(imgs)} images in {folder}")
        for img_path in imgs:
            frame = cv2.imread(str(img_path))
            if frame is None:
                continue
            faces = det.detect(frame)
            if not faces:
                print(f"  No face in {img_path.name}")
                continue
            # Use the highest-scoring face
            face = faces[0]
            try:
                e = emb.embed(frame, face)
                gal.add(name, e)
                captures += 1
                print(f"  [{captures}/{needed}] {img_path.name}  score={face.det_score:.3f}")
            except Exception as ex:
                print(f"  Failed on {img_path.name}: {ex}")
            if captures >= needed:
                break
    else:
        # Enroll from webcam
        cap = cv2.VideoCapture(cfg.camera.index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.camera.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera.height)

        print(f"Enrolling '{name}' — need {needed} good captures.")
        print("Look at the camera. Press 'q' to quit early.")
        last_capture = 0.0

        while captures < needed:
            ok, frame = cap.read()
            if not ok:
                break

            faces = det.detect(frame)
            vis = frame.copy()

            if faces:
                f = faces[0]
                x1, y1, x2, y2 = f.bbox.astype(int).tolist()
                cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(vis, f"{f.det_score:.2f}", (x1, max(0, y1 - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

            cv2.putText(vis, f"Enrolling: {name}  {captures}/{needed}",
                        (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.imshow("FRS Enroll", vis)
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break

            # Auto-capture every N seconds if a good face is present
            now = time.time()
            if faces and (now - last_capture) >= cfg.operation.enroll_prompt_interval_s:
                f = faces[0]
                if f.det_score >= cfg.model.det_score:
                    try:
                        e = emb.embed(frame, f)
                        gal.add(name, e)
                        captures += 1
                        last_capture = now
                        print(f"  Captured {captures}/{needed}  score={f.det_score:.3f}")
                    except Exception as ex:
                        print(f"  Embedding failed: {ex}")

        cap.release()
        cv2.destroyAllWindows()

    if captures == 0:
        print("No captures saved.")
        return 1

    _save_gallery(gal)
    print(f"Enrolled '{name}' with {captures} embedding(s). Saved to {GALLERY_PATH}")
    return 0


def cmd_identify(args: argparse.Namespace) -> int:
    """Live identification from webcam."""
    cfg = load_config()
    gal = _load_gallery()
    if not gal:
        print("Gallery is empty. Enroll someone first.")
        return 1

    det = Detector()
    emb = Embedder()

    cap = cv2.VideoCapture(cfg.camera.index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.camera.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera.height)

    print("Live identification — press 'q' to quit")
    tau = cfg.thresholds.tau_attendance if cfg.storage.mode == "attendance" else cfg.thresholds.tau_entry
    print(f"Mode: {cfg.storage.mode}  tau={tau:.2f}")

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        faces = det.detect(frame)
        vis = frame.copy()

        for f in faces:
            x1, y1, x2, y2 = f.bbox.astype(int).tolist()
            cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 255, 0), 2)

            try:
                e = emb.embed(frame, f)
                res: MatchResult = gal.search(e)
                label = "unknown"
                color = (0, 0, 255)
                if res.person_id and res.score >= tau:
                    label = f"{res.person_id} ({res.score:.2f})"
                    color = (0, 255, 0)
                elif res.person_id:
                    label = f"{res.person_id}? ({res.score:.2f})"
                    color = (0, 255, 255)
                cv2.putText(vis, label, (x1, max(0, y1 - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            except Exception as ex:
                cv2.putText(vis, f"err: {ex}", (x1, max(0, y1 - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)

        cv2.putText(vis, f"Mode: {cfg.storage.mode}  tau={tau:.2f}",
                    (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.imshow("FRS Identify", vis)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List enrolled people."""
    gal = _load_gallery()
    people = gal.people()
    if not people:
        print("No one enrolled yet.")
        return 0
    for p in people:
        count = len(gal.get(p))
        print(f"  {p}: {count} embedding(s)")
    return 0


def cmd_set_password(args: argparse.Namespace) -> int:
    """Set or reset the admin password directly."""
    from frs.service.auth import hash_password, PasswordPolicyError
    from frs.service.db import Database

    password = args.password.strip()
    try:
        h = hash_password(password)
        db = Database()
        db.set_admin_password_hash(h)
        print(f"Admin password successfully updated.")
        return 0
    except PasswordPolicyError as e:
        print(f"Error: {e}")
        return 1


def cmd_remove(args: argparse.Namespace) -> int:
    """Remove a person from the gallery."""
    gal = _load_gallery()
    if gal.remove(args.name):
        _save_gallery(gal)
        print(f"Removed '{args.name}'")
    else:
        print(f"Person '{args.name}' not found")
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Face Recognition Attendance/Entry CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_enroll = sub.add_parser("enroll", help="Enroll a new person")
    p_enroll.add_argument("--name", required=True, help="Person's name")
    p_enroll.add_argument("--folder", help="Folder of images (instead of webcam)")
    p_enroll.set_defaults(func=cmd_enroll)

    p_identify = sub.add_parser("identify", help="Live identification from webcam")
    p_identify.set_defaults(func=cmd_identify)

    p_list = sub.add_parser("list", help="List enrolled people")
    p_list.set_defaults(func=cmd_list)

    p_remove = sub.add_parser("remove", help="Remove a person")
    p_remove.add_argument("--name", required=True, help="Person's name")
    p_remove.set_defaults(func=cmd_remove)

    p_set_pw = sub.add_parser("set-password", help="Set or reset admin password")
    p_set_pw.add_argument("--password", required=True, help="New admin password (at least 8 chars, not 'admin')")
    p_set_pw.set_defaults(func=cmd_set_password)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())