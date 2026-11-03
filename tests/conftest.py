"""Test configuration: isolates the test suite from production data/frs.db.
"""

from pathlib import Path
import pytest
from frs.config import load_config
from frs.service.api import db, runner
import frs.service.db as db_mod


@pytest.fixture(autouse=True, scope="session")
def isolate_test_database(tmp_path_factory):
    """Ensure all tests run against a dedicated temporary SQLite database."""
    test_db = tmp_path_factory.mktemp("test_data") / "test_frs.db"

    cfg = load_config()
    orig_cfg_path = cfg.storage.db_path
    cfg.storage.db_path = str(test_db)

    orig_api_db = db.db_path
    orig_runner_db = runner.db.db_path

    db.db_path = test_db
    runner.db.db_path = test_db
    db._ensure_db_exists()
    runner.db._ensure_db_exists()

    # Also monkeypatch Database.__init__ to ensure any new Database() uses test_db
    orig_init = db_mod.Database.__init__

    def patched_init(self, db_path=None):
        target_path = test_db if db_path is None else db_path
        orig_init(self, db_path=target_path)

    db_mod.Database.__init__ = patched_init

    yield

    db_mod.Database.__init__ = orig_init
    cfg.storage.db_path = orig_cfg_path
    db.db_path = orig_api_db
    runner.db.db_path = orig_runner_db
