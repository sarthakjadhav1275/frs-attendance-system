"""E2 data collection: capture evaluation sessions for consenting volunteers.

Captures frames from the webcam under controlled conditions and writes them
to ``data/eval/<person>/<session>/<condition>/*.jpg`` plus a
``data/eval/metadata.csv`` manifest.

Conditions follow docs/EVALUATION_PROTOCOL.md §2:
  lighting: normal | dim | backlit
  distance: 0.5m | 1m | 2m | 3m
  yaw: frontal | 20deg | 40deg
  accessory: none | glasses | cap | mask
  expression: neutral | smile

Usage:
    python -m frs.eval.collect --person P01 --session 1 --condition normal_1m_frontal_none_neutral
    python -m frs.eval.collect --list
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2

from frs.config import load_config

DATA_DIR = Path("data/eval")
MANIFEST = DATA_DIR / "metadata.csv"


def _ensure_dirs(person: str, session: str, condition: str) -> Path:
    d = DATA_DIR / person / f"session{session}" / condition
    d.mkdir(parents=True, exist_ok=True)
    return d


def _append_manifest(row: dict) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    write_header = not MANIFEST.exists()
    with open(MANIFEST, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(row.keys()))
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def _capture_session(person: str, session: int, condition: str, frames: int, hold_s: float) -> int:
    """Capture ``frames`` frames from the webcam for one condition."""
    cfg = load_config()
    cap = cv2.VideoCapture(cfg.camera.index)
    if not cap.isOpened():
        print(f"[collect] ERROR: webcam not available")
        return 1
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.camera.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera.height)

    out_dir = _ensure_dirs(person, session, condition)
    print(f"[collect] {person} session{session} {condition} -> {out_dir}")
    print(f"[collect] Hold still for {hold_s:.0f}s, then {frames} frames will be captured.")
    print(f"[collect] Press 'q' to quit early.")

    # Warmup: let auto-exposure settle
    time.sleep(0.5)

    saved = 0
    start = time.time()
    while saved < frames:
        ok, frame = cap.read()
        if not ok:
            break

        vis = frame.copy()
        cv2.putText(vis, f"{person} s{session} {condition}  [{saved}/{frames}]",
                    (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.putText(vis, "Press 'q' to quit",
                    (10, 460), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        cv2.imshow("FRS collect", vis)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break

        # Capture after initial hold period, then every ~0.25s
        elapsed = time.time() - start
        if elapsed >= hold_s and (saved == 0 or elapsed - start - saved * 0.25 >= 0.25):
            fname = out_dir / f"frame_{saved:03d}.jpg"
            cv2.imwrite(str(fname), frame)
            _append_manifest({
                "person": person,
                "session": session,
                "light": condition.split("_")[0],
                "distance": condition.split("_")[1],
                "yaw": condition.split("_")[2],
                "accessory": condition.split("_")[3],
                "expression": condition.split("_")[4],
                "file": str(fname.relative_to(Path.cwd())),
                "ts_utc": datetime.now(timezone.utc).isoformat(),
            })
            saved += 1

    cap.release()
    cv2.destroyAllWindows()
    print(f"[collect] saved {saved} frame(s)")
    return 0 if saved == frames else 1


CONDITIONS = [
    "normal_1m_frontal_none_neutral",
    "normal_1m_frontal_none_smile",
    "normal_1m_20deg_none_neutral",
    "normal_1m_40deg_none_neutral",
    "normal_2m_frontal_none_neutral",
    "dim_1m_frontal_none_neutral",
    "backlit_1m_frontal_none_neutral",
    "normal_1m_frontal_glasses_neutral",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--person", help="Person id, e.g. P01")
    parser.add_argument("--session", type=int, default=1, help="Session number (1 or 2)")
    parser.add_argument("--condition", help="Condition name, e.g. normal_1m_frontal_none_neutral")
    parser.add_argument("--frames", type=int, default=10, help="Frames to capture per condition")
    parser.add_argument("--hold-s", type=float, default=2.0, help="Seconds to hold before first capture")
    parser.add_argument("--all", action="store_true", help="Capture all standard conditions")
    parser.add_argument("--list", action="store_true", help="List standard conditions and exit")
    args = parser.parse_args()

    if args.list:
        print("Standard conditions:")
        for c in CONDITIONS:
            print(f"  {c}")
        return 0

    if not args.person:
        parser.error("--person is required unless --list is given")

    if args.all:
        for cond in CONDITIONS:
            rc = _capture_session(args.person, args.session, cond, args.frames, args.hold_s)
            if rc != 0:
                print(f"[collect] stopped early on {cond}")
                return rc
        return 0

    if not args.condition:
        parser.error("--condition is required unless --all is given")

    return _capture_session(args.person, args.session, args.condition, args.frames, args.hold_s)


if __name__ == "__main__":
    sys.exit(main())