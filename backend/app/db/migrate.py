"""Programmatic database migrations.

``upgrade_database`` brings any database to the latest schema:

* a new, empty database is created from scratch by running every revision;
* a *legacy* database made by the prototype (tables present, no ``alembic_version``)
  is stamped at the baseline revision ``0001`` and then upgraded;
* a SQLite database file is backed up next to itself before any existing data is
  migrated (``unishield.db.bak-<UTC timestamp>``).
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect
from sqlalchemy.engine import make_url

logger = logging.getLogger("unishield.db")

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
LEGACY_BASELINE = "0001"
LEGACY_MARKER_TABLE = "users"


@dataclass(frozen=True)
class MigrationResult:
    previous_revision: str | None
    current_revision: str | None
    legacy_database: bool = False
    backup_path: Path | None = None

    @property
    def changed(self) -> bool:
        return self.previous_revision != self.current_revision


def alembic_config() -> Config:
    """Alembic configuration that does not depend on ``alembic.ini`` or the CWD."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["configure_logger"] = False
    return config


@cache
def head_revision() -> str:
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    if head is None:  # pragma: no cover - the repository always ships revisions
        raise RuntimeError("No migration revisions found")
    return head


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def is_legacy_database(engine: Engine) -> bool:
    """Tables from the prototype exist, but migrations have never been applied."""
    tables = set(inspect(engine).get_table_names())
    return LEGACY_MARKER_TABLE in tables and "alembic_version" not in tables


def sqlite_file(engine: Engine) -> Path | None:
    url = make_url(str(engine.url))
    if url.get_backend_name() != "sqlite" or url.database in (None, "", ":memory:"):
        return None
    return Path(url.database)


def backup_sqlite(path: Path) -> Path:
    """Consistent online copy of a SQLite database (includes un-checkpointed WAL data)."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = path.with_name(f"{path.name}.bak-{stamp}")
    source = sqlite3.connect(path)
    target = sqlite3.connect(destination)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    return destination


def _run(engine: Engine, action: str, revision: str) -> None:
    config = alembic_config()
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        getattr(command, action)(config, revision)


def upgrade_database(engine: Engine, *, backup: bool = True) -> MigrationResult:
    """Upgrade the database behind ``engine`` to the latest revision."""
    head = head_revision()
    legacy = is_legacy_database(engine)
    previous = None if legacy else current_revision(engine)
    if previous == head:
        return MigrationResult(previous, head)

    backup_path = None
    db_file = sqlite_file(engine)
    has_data = legacy or previous is not None
    if backup and has_data and db_file is not None and db_file.exists():
        backup_path = backup_sqlite(db_file)
        logger.info("Backed up database to %s", backup_path)

    if legacy:
        logger.info("Legacy (pre-migration) database detected; stamping %s", LEGACY_BASELINE)
        _run(engine, "stamp", LEGACY_BASELINE)

    origin = LEGACY_BASELINE if legacy else (previous or "(empty)")
    logger.info("Upgrading database schema %s -> %s", origin, head)
    _run(engine, "upgrade", "head")
    return MigrationResult(previous, current_revision(engine), legacy, backup_path)


def downgrade_database(engine: Engine, revision: str) -> None:
    """Downgrade to ``revision`` (used by tests and for emergency rollbacks)."""
    _run(engine, "downgrade", revision)
