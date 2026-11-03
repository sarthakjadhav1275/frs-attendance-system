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
    # If GALLERY_PATH is monkeypatched in tests to a custom file, respect it
    if GALLERY_PATH != Path("data/gallery.npz") and GALLERY_PATH.exists():
        return Gallery.load(GALLERY_PATH)

    # Try loading from database
    gal = Gallery()
    try:
        from frs.service.db import Database
        db = Database()
        with db._connect() as conn:
            cur = conn.cursor()
            cur.execute("SELECT person_id, vector FROM embedding")
            rows = cur.fetchall()
            for r in rows:
                vec = np.frombuffer(r["vector"], dtype=np.float32)
                gal.add(r["person_id"], vec)
    except Exception:
        pass

    if len(gal.people()) > 0:
        return gal

    if GALLERY_PATH.exists():
        return Gallery.load(GALLERY_PATH)
    return gal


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
                cv2.rectangle(vis, (x1, y1), (x2, y2), color, 2)
                cv2.putText(vis, label, (x1, max(0, y1 - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            except Exception as ex:
                cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 0, 255), 2)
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


def cmd_check_embeddings(args: argparse.Namespace) -> int:
    """Audit and inspect embeddings in the database/gallery."""
    from frs.service.db import Database
    db = Database()

    with db._connect() as conn:
        cur = conn.cursor()
        people = cur.execute("SELECT id, name, role FROM person WHERE active = 1").fetchall()

        print("\n=======================================================")
        print("          BIOMETRIC EMBEDDINGS AUDIT REPORT            ")
        print("=======================================================")
        print(f"Total Enrolled Identities in Database: {len(people)}")

        if not people:
            print("No identities currently enrolled in data/frs.db.")
            return 0

        centroids: dict[str, np.ndarray] = {}
        person_info: dict[str, dict] = {}

        for p in people:
            pid = p["id"]
            pname = p["name"]
            role = p["role"] or "Staff"
            embs = cur.execute(
                "SELECT id, vector, quality, created_at FROM embedding WHERE person_id = ?",
                (pid,),
            ).fetchall()

            print(f"\n--- Identity: '{pname}' (ID: {pid}) | Role: {role} ---")
            print(f"  Total Reference Vectors: {len(embs)}")

            if not embs:
                print("  [WARNING] No embedding vectors captured yet!")
                continue

            vecs = []
            qualities = []
            for idx, e in enumerate(embs):
                v = np.frombuffer(e["vector"], dtype=np.float32)
                v_norm = float(np.linalg.norm(v))
                q = float(e["quality"] or 0)
                vecs.append(v)
                qualities.append(q)
                print(f"  Vector #{idx+1} [DB ID {e['id']}]: Dim={v.shape[0]} | L2-Norm={v_norm:.4f} | Sharpness Quality={q:.1f}")

            # Calculate intra-identity consistency
            if len(vecs) > 1:
                pairwise = []
                for i in range(len(vecs)):
                    for j in range(i + 1, len(vecs)):
                        pairwise.append(float(np.dot(vecs[i], vecs[j])))
                avg_intra = float(np.mean(pairwise))
                min_intra = float(np.min(pairwise))
                max_intra = float(np.max(pairwise))
                print(f"  --> Intra-Identity Consistency: {avg_intra*100:.1f}% avg (range: {min_intra*100:.1f}% - {max_intra*100:.1f}%)")
                if avg_intra >= 0.85:
                    print("  --> Assessment: EXCELLENT reference quality (consistent face captures).")
                elif avg_intra >= 0.70:
                    print("  --> Assessment: GOOD reference quality.")
                else:
                    print("  --> [ALERT] LOW consistency (< 70%). Re-enroll under consistent lighting.")

            # Mean centroid for cross-person comparison
            c = np.mean(vecs, axis=0)
            c = c / np.linalg.norm(c)
            centroids[pid] = c
            person_info[pid] = {"name": pname, "count": len(vecs)}

        # Cross-identity similarity matrix
        if len(centroids) > 1:
            print("\n=======================================================")
            print("         CROSS-IDENTITY SIMILARITY MATRIX              ")
            print("=======================================================")
            pids = list(centroids.keys())
            for i in range(len(pids)):
                for j in range(i + 1, len(pids)):
                    p1, p2 = pids[i], pids[j]
                    sim = float(np.dot(centroids[p1], centroids[p2]))
                    p1_label = f"{person_info[p1]['name']} ({p1})"
                    p2_label = f"{person_info[p2]['name']} ({p2})"
                    print(f"  Cosine Similarity between '{p1_label}' and '{p2_label}': {sim:.4f}")
                    if sim >= 0.55:
                        print("    [CRITICAL] Similarity >= 0.55! High risk of mutual false acceptance. Increase tau or re-enroll.")
                    elif sim >= 0.45:
                        print("    [WARNING] Similarity in gray zone (0.45-0.55). Ensure tau_attendance >= 0.55 and margin_delta >= 0.10.")
                    else:
                        print("    [SAFE] Clear biometric separation (< 0.45).")
        else:
            print("\n[NOTE] Only 1 identity is enrolled in the database.")
            print("When only 1 person is enrolled, any visitor face will only have this lone identity to compare against.")
            print("Ensure tau_attendance >= 0.55 in Settings to prevent false matches from unknown visitors.")

        print("=======================================================\n")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    """Compare two specific enrolled identities or query embedding."""
    from frs.service.db import Database
    db = Database()
    p1 = args.id1.strip()
    p2 = args.id2.strip()

    with db._connect() as conn:
        cur = conn.cursor()
        embs1 = cur.execute("SELECT vector FROM embedding WHERE person_id = ?", (p1,)).fetchall()
        embs2 = cur.execute("SELECT vector FROM embedding WHERE person_id = ?", (p2,)).fetchall()

    if not embs1:
        print(f"Person '{p1}' has no embeddings or was not found.")
        return 1
    if not embs2:
        print(f"Person '{p2}' has no embeddings or was not found.")
        return 1

    vecs1 = [np.frombuffer(e["vector"], dtype=np.float32) for e in embs1]
    vecs2 = [np.frombuffer(e["vector"], dtype=np.float32) for e in embs2]

    scores = []
    for v1 in vecs1:
        for v2 in vecs2:
            scores.append(float(np.dot(v1, v2)))

    avg_s = float(np.mean(scores))
    min_s = float(np.min(scores))
    max_s = float(np.max(scores))

    print(f"\n=======================================================")
    print(f"  BIOMETRIC COMPARISON: '{p1}' vs '{p2}'")
    print(f"=======================================================")
    print(f"  Vectors: {len(vecs1)} vs {len(vecs2)} ({len(scores)} pairwise pairs)")
    print(f"  Mean Cosine Similarity: {avg_s:.4f}")
    print(f"  Min Similarity:         {min_s:.4f}")
    print(f"  Max Similarity:         {max_s:.4f}")
    if avg_s >= 0.55:
        print("  Verdict: HIGH OVERLAP (>= 0.55) - likely to be confused without high tau.")
    elif avg_s >= 0.45:
        print("  Verdict: MODERATE SIMILARITY (0.45 - 0.55) - use margin_delta >= 0.10.")
    else:
        print("  Verdict: DISTINCT INDIVIDUALS (< 0.45) - cleanly separable.")
    print("=======================================================\n")
    return 0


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

    p_check = sub.add_parser("check-embeddings", aliases=["embeddings"], help="Audit biometric embeddings and consistency")
    p_check.set_defaults(func=cmd_check_embeddings)

    p_cmp = sub.add_parser("compare", help="Compare two enrolled identities")
    p_cmp.add_argument("id1", help="First person ID")
    p_cmp.add_argument("id2", help="Second person ID")
    p_cmp.set_defaults(func=cmd_compare)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())