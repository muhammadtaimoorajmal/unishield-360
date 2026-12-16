"""Shared fixtures: an isolated app per test with its own migrated database.

``client`` is signed in as an administrator, which is what most API tests need.
``anon`` is not signed in, and ``client_as(role)`` returns a client for any role.
Signed-in clients use bearer tokens minted directly, so no slow password hashing runs.

By default each test gets a copy of a migrated SQLite file. Set
``UNISHIELD_TEST_DATABASE_URL`` to a PostgreSQL URL to run the API tests against
PostgreSQL instead: the database is reset and migrated once, and every table is
truncated after each test. Its contents are destroyed, so use a throwaway database.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

# Configure the environment before any application module is imported.
os.environ.setdefault("UNISHIELD_CAMERA_ENABLED", "false")
os.environ.setdefault("UNISHIELD_ENVIRONMENT", "test")

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings
from app.db.migrate import upgrade_database
from app.db.session import build_engine
from app.main import create_app
from app.models import Gender, Role, User

MODEL_PATH = REPO_ROOT / "ml" / "weights" / "unishield-yolov8n.onnx"
#: Downloaded general models (python scripts/download_models.py); tests that need
#: them are skipped when they are absent.
MODELS_DIR = REPO_ROOT / "models"
TEST_DATABASE_URL = os.environ.get("UNISHIELD_TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def server_database() -> Iterator[Engine | None]:
    """The shared PostgreSQL test database, reset and migrated once (or None)."""
    if not TEST_DATABASE_URL:
        yield None
        return
    engine = build_engine(TEST_DATABASE_URL)
    if engine.dialect.name != "postgresql":
        raise RuntimeError("UNISHIELD_TEST_DATABASE_URL must point at PostgreSQL")
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    upgrade_database(engine)
    yield engine
    engine.dispose()


def _truncate_all(engine: Engine) -> None:
    tables = [t for t in inspect(engine).get_table_names() if t != "alembic_version"]
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE TABLE {', '.join(tables)} RESTART IDENTITY CASCADE"))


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
def database_url(
    tmp_path: Path, request: pytest.FixtureRequest, server_database: Engine | None
) -> Iterator[str]:
    if server_database is not None:
        yield TEST_DATABASE_URL  # type: ignore[misc]
        _truncate_all(server_database)
        return
    template: Path = request.getfixturevalue("migrated_template")
    database = tmp_path / "test.db"
    shutil.copyfile(template, database)
    yield f"sqlite:///{database.as_posix()}"


@pytest.fixture
def settings(tmp_path: Path, database_url: str) -> Settings:
    return Settings(
        environment="test",
        database_url=database_url,
        media_dir=tmp_path / "media",
        camera_enabled=False,
        # The custom model's file is what CI downloads for the API tests; the general
        # detector has its own tests (tests/test_perception.py).
        detector="custom",
        model_path=MODEL_PATH,
        log_level="WARNING",
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def anon(app: FastAPI) -> Iterator[TestClient]:
    """A client that is not signed in. Entering it runs the application lifespan."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db(anon: TestClient, app: FastAPI) -> Iterator[Session]:
    """A session on the same database the clients use."""
    session = app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


ACCOUNT_SPECS: dict[Role, dict[str, object]] = {
    Role.OWNER: {"name": "Test Owner", "email": "owner@test.example.edu"},
    Role.ADMIN: {"name": "Test Admin", "email": "admin@test.example.edu"},
    Role.FACULTY: {"name": "Test Faculty", "email": "faculty@test.example.edu"},
    Role.SECURITY: {"name": "Test Security", "email": "security@test.example.edu"},
    Role.STUDENT: {
        "name": "Test Student",
        "email": "student@test.example.edu",
        "student_roll_no": "TEST-001",
        "gender": Gender.MALE,
    },
}


@pytest.fixture
def accounts(db: Session) -> dict[Role, User]:
    """One account per role (without passwords: clients use minted tokens)."""
    users = {role: User(role=role, **spec) for role, spec in ACCOUNT_SPECS.items()}
    db.add_all(users.values())
    db.commit()
    return users


def bearer(app: FastAPI, user: User) -> dict[str, str]:
    token = app.state.tokens.create_access_token(user.id).token
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client_as(
    app: FastAPI, anon: TestClient, accounts: dict[Role, User]
) -> Iterator[Callable[[Role], TestClient]]:
    """Factory: a client signed in with the test account of ``role``."""
    clients: list[TestClient] = []

    def make(role: Role) -> TestClient:
        # Not entered as a context manager: the lifespan already ran through ``anon``.
        test_client = TestClient(app, headers=bearer(app, accounts[role]))
        clients.append(test_client)
        return test_client

    yield make
    for test_client in clients:
        test_client.close()


@pytest.fixture
def client(client_as: Callable[[Role], TestClient]) -> TestClient:
    """A client signed in as an administrator."""
    return client_as(Role.ADMIN)


requires_model = pytest.mark.skipif(
    not MODEL_PATH.exists(),
    reason="custom model not downloaded (python scripts/download_models.py custom)",
)
