"""Test configuration: isolates the test suite from production data/frs.db.
"""

from pathlib import Path
import pytest
from frs.service.api import db


@pytest.fixture(autouse=True, scope="session")
def isolate_test_database(tmp_path_factory):
    """Ensure all tests run against a dedicated temporary SQLite database."""
    test_db = tmp_path_factory.mktemp("test_data") / "test_frs.db"
    orig_path = db.db_path
    db.db_path = test_db
    db._ensure_db_exists()
    yield
    db.db_path = orig_path

