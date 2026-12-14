"""Shared fixtures: an isolated app per test with its own migrated database."""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterator
from pathlib import Path

# Configure the environment before any application module is imported.
os.environ.setdefault("UNISHIELD_CAMERA_ENABLED", "false")
os.environ.setdefault("UNISHIELD_ENVIRONMENT", "test")

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings
from app.db.migrate import upgrade_database
from app.db.session import build_engine
from app.main import create_app

MODEL_PATH = REPO_ROOT / "ml" / "weights" / "unishield-yolov8n.onnx"


@pytest.fixture(scope="session")
def migrated_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A database migrated once per test session; each test gets its own copy."""
    path = tmp_path_factory.mktemp("template") / "template.db"
    engine = build_engine(f"sqlite:///{path.as_posix()}")
    upgrade_database(engine)
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    engine.dispose()
    return path


@pytest.fixture
def settings(tmp_path: Path, migrated_template: Path) -> Settings:
    database = tmp_path / "test.db"
    shutil.copyfile(migrated_template, database)
    return Settings(
        environment="test",
        database_url=f"sqlite:///{database.as_posix()}",
        media_dir=tmp_path / "media",
        camera_enabled=False,
        model_path=MODEL_PATH,
        log_level="WARNING",
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db(client: TestClient, app: FastAPI) -> Iterator[Session]:
    """A session on the same database the client uses."""
    session = app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


requires_model = pytest.mark.skipif(
    not MODEL_PATH.exists(),
    reason="model weights not downloaded (python scripts/download_weights.py)",
)
