"""Shared fixtures: an isolated app per test with an in-memory database."""

from __future__ import annotations

import os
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
from app.main import create_app

MODEL_PATH = REPO_ROOT / "ml" / "weights" / "unishield-yolov8n.onnx"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite://",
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
    """A session on the same in-memory database the client uses."""
    session = app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


requires_model = pytest.mark.skipif(
    not MODEL_PATH.exists(),
    reason="model weights not downloaded (python scripts/download_weights.py)",
)
