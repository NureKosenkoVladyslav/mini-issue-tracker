from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_tracker.db"


@pytest.fixture()
def client(db_path: Path) -> Iterator[TestClient]:
    app = create_app(db_path=db_path)
    with TestClient(app) as test_client:
        yield test_client
