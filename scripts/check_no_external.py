"""Scan index.html, src/, and dist/ to ensure zero external network calls.

Fails if any http:// or https:// URL is detected that is not localhost or 127.0.0.1,
unless explicitly justified in scripts/external_allowlist.txt.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys
from typing import Dict, List, Set, Tuple


URL_PATTERN = re.compile(r"https?://[^\s\"'<>`{}|\^]+", re.IGNORECASE)


def load_allowlist(allowlist_path: pathlib.Path) -> Dict[str, str]:
    """Load allowed URLs and their one-line justifications."""
    allowlist: Dict[str, str] = {}
    if not allowlist_path.exists():
        return allowlist

    with open(allowlist_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("#", 1)
            url = parts[0].strip()
            reason = parts[1].strip() if len(parts) > 1 else "Allowed"
            allowlist[url] = reason
    return allowlist


def scan_files(root_dir: pathlib.Path, allowlist: Dict[str, str]) -> List[Tuple[str, int, str]]:
    """Scan index.html, src, and dist for non-localhost URLs."""
    targets: List[pathlib.Path] = []
    index_html = root_dir / "index.html"
    if index_html.exists():
        targets.append(index_html)

    for sub in ["src", "dist"]:
        d = root_dir / sub
        if d.exists():
            for p in d.rglob("*"):
                if p.is_file() and not p.name.endswith(".map") and not p.name.endswith(".woff2"):
                    targets.append(p)

    violations: List[Tuple[str, int, str]] = []

    for file_path in targets:
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                for line_idx, line in enumerate(f, start=1):
                    for match in URL_PATTERN.finditer(line):
                        url = match.group(0).rstrip(".,;)")
                        # Ignore localhost and 127.0.0.1
                        if "localhost" in url or "127.0.0.1" in url:
                            continue
                        # Check against allowlist prefixes
                        is_allowed = any(url.startswith(allowed_url) for allowed_url in allowlist)
                        if not is_allowed:
                            rel_path = file_path.relative_to(root_dir)
                            violations.append((str(rel_path), line_idx, url))
        except Exception as e:
            print(f"[check_no_external] Warning: Error reading {file_path}: {e}", file=sys.stderr)

    return violations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Root project directory")
    parser.add_argument("--allowlist", default="scripts/external_allowlist.txt", help="Allowlist file")
    args = parser.parse_args()

    root = pathlib.Path(args.root).resolve()
    allowlist_file = root / args.allowlist
    allowlist = load_allowlist(allowlist_file)

    violations = scan_files(root, allowlist)

    if violations:
        print(f"[check_no_external] FAILED: Found {len(violations)} non-local URL(s) not in allowlist:\n", file=sys.stderr)
        for rel_path, line, url in violations:
            print(f"  {rel_path}:{line} -> {url}", file=sys.stderr)
        return 1

    print("[check_no_external] PASSED: No unauthorized external URLs found in index.html, src/, or dist/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

