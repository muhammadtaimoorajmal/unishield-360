"""Alembic environment.

Used both by the ``alembic`` command line (from ``backend/``) and programmatically by
``app.db.migrate``, which passes an open connection in ``config.attributes``.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

from app import models as _models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base
from app.db.session import build_engine

config = context.config
target_metadata = Base.metadata

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _database_url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    from app.core.config import get_settings

    return get_settings().database_url


def _foreign_key_violations(connection: Connection) -> set[tuple[object, ...]]:
    return {tuple(row) for row in connection.exec_driver_sql("PRAGMA foreign_key_check")}


def _run(connection: Connection) -> None:
    sqlite = connection.dialect.name == "sqlite"
    if sqlite:
        # Rebuilding a table in SQLite batch mode drops the original; with foreign keys
        # enforced that DROP would cascade into child tables. Integrity is verified with
        # PRAGMA foreign_key_check before the transaction commits instead. The PRAGMA has
        # to run outside a transaction, so it goes straight to the driver connection.
        connection.connection.driver_connection.execute("PRAGMA foreign_keys=OFF")

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=sqlite,
        compare_type=True,
        # app.db.session emits an explicit BEGIN for SQLite, which makes DDL
        # transactional: a failed migration rolls back completely.
        transactional_ddl=True,
    )
    try:
        with context.begin_transaction():
            before = _foreign_key_violations(connection) if sqlite else set()
            context.run_migrations()
            if sqlite:
                # Legacy databases may already contain orphans (revision 0002 removes
                # them); a migration must never introduce new ones.
                introduced = _foreign_key_violations(connection) - before
                if introduced:
                    sample = sorted(introduced, key=repr)[:5]
                    raise RuntimeError(f"Migration introduced foreign-key violations: {sample}")
    finally:
        if sqlite:
            connection.connection.driver_connection.execute("PRAGMA foreign_keys=ON")


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = build_engine(_database_url())
    try:
        with engine.connect() as conn:
            _run(conn)
    finally:
        engine.dispose()


if context.is_offline_mode():
    raise SystemExit(
        "Offline (--sql) mode is not supported: SQLite batch migrations need a live database."
    )
run_migrations_online()
