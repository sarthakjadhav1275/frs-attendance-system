"""Script to create a clean, portable distribution zip of the FRS project."""

import os
from pathlib import Path
import zipfile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_ZIP = PROJECT_ROOT.parent / "FRS_Project_Setup.zip"
# Also make a copy in the workspace root for convenience
OUTPUT_ZIP_LOCAL = PROJECT_ROOT / "FRS_Project_Setup.zip"

EXCLUDE_DIRS = {
    ".venv",
    "venv",
    "env",
    "node_modules",
    ".git",
    ".playwright-mcp",
    ".pytest_cache",
    "__pycache__",
    ".gemini",
    ".claude",
    ".agents",
    "graphify-out",
}

EXCLUDE_FILES = {
    "CONVO PREV1.txt",
    "configyaml.txt",
    "test_connection.js",
    "FRS_Project_Setup.zip",
    "settings-database-controls.png",
    "skills-lock.json",
}

EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".log",
    ".tmp",
    ".zip",
    ".db-wal",
    ".db-shm",
}


def should_exclude(path: Path) -> bool:
    rel_parts = path.relative_to(PROJECT_ROOT).parts

    # Check directory exclusion
    for part in rel_parts:
        if part in EXCLUDE_DIRS:
            return True

    # Check file exclusion
    if path.name in EXCLUDE_FILES:
        return True

    # Check extension exclusion
    if path.suffix.lower() in EXCLUDE_EXTENSIONS:
        return True

    return False


def create_zip():
    print(f"Creating portable zip from {PROJECT_ROOT}...")
    file_count = 0
    total_bytes = 0

    with zipfile.ZipFile(OUTPUT_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, dirs, files in os.walk(PROJECT_ROOT):
            # Prune excluded directories in-place
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]

            for file in sorted(files):
                file_path = Path(root) / file
                if should_exclude(file_path):
                    continue

                rel_path = file_path.relative_to(PROJECT_ROOT)
                # Store under root directory 'FRS/' inside the zip for clean unzipping
                archive_name = Path("FRS") / rel_path

                file_size = file_path.stat().st_size
                total_bytes += file_size
                file_count += 1

                zf.write(file_path, str(archive_name))

    zip_size_mb = OUTPUT_ZIP.stat().st_size / (1024 * 1024)
    raw_size_mb = total_bytes / (1024 * 1024)

    # Also copy to local project directory
    import shutil
    shutil.copy2(OUTPUT_ZIP, OUTPUT_ZIP_LOCAL)

    print(f"SUCCESS: Created zip package:")
    print(f"  Files packaged: {file_count}")
    print(f"  Uncompressed:   {raw_size_mb:.2f} MB")
    print(f"  Compressed:     {zip_size_mb:.2f} MB")
    print(f"  Archive 1:      {OUTPUT_ZIP}")
    print(f"  Archive 2:      {OUTPUT_ZIP_LOCAL}")


if __name__ == "__main__":
    create_zip()

