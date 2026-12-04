from __future__ import annotations

import pytest

from triage.config import PROJECT_ROOT, Settings
from triage.logs_db import seed_database
from triage.tools import Toolbox


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    """Isolated settings: real runbooks, but index and DB built in a temp dir."""
    root = tmp_path_factory.mktemp("triage")
    s = Settings(
        runbook_dir=PROJECT_ROOT / "data" / "runbooks",
        db_path=root / "logs.db",
        index_dir=root / "index",
    )
    seed_database(s.db_path)
    return s


@pytest.fixture(scope="session")
def toolbox(settings: Settings) -> Toolbox:
    return Toolbox.from_settings(settings)
