"""Database command line.

Run from ``backend/`` (or anywhere, with the package installed)::

    python -m app.db status            # schema revision of the configured database
    python -m app.db upgrade           # apply migrations (backs up SQLite files first)
    python -m app.db seed              # fill an EMPTY database with synthetic demo data
    python -m app.db seed --reset      # back up, wipe and re-seed (development only)

``--database-url`` overrides ``UNISHIELD_DATABASE_URL`` for any command.
"""

from __future__ import annotations

import argparse
import logging
import sys

from app import models as _models  # noqa: F401  (registers every table)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.migrate import (
    backup_sqlite,
    current_revision,
    head_revision,
    is_legacy_database,
    sqlite_file,
    upgrade_database,
)
from app.db.seed import DEFAULT_SEED, DEFAULT_STUDENTS, SeedError, clear_all, seed_demo_data
from app.db.session import build_engine, build_session_factory

logger = logging.getLogger("unishield.db")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.db", description=__doc__.split("\n")[0])
    parser.add_argument("--database-url", help="override UNISHIELD_DATABASE_URL")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("status", help="show the current and latest schema revision")

    upgrade = commands.add_parser("upgrade", help="apply all pending migrations")
    upgrade.add_argument("--no-backup", action="store_true", help="skip the SQLite backup")

    seed = commands.add_parser("seed", help="insert synthetic demo data")
    seed.add_argument("--students", type=int, default=DEFAULT_STUDENTS)
    seed.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed")
    seed.add_argument(
        "--reset",
        action="store_true",
        help="delete ALL existing data first (a SQLite file is backed up before)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    configure_logging("INFO")
    url = args.database_url or get_settings().database_url
    engine = build_engine(url)
    try:
        if args.command == "status":
            legacy = is_legacy_database(engine)
            current = "legacy (pre-migration)" if legacy else current_revision(engine)
            head = head_revision()
            print(f"database : {engine.url.render_as_string(hide_password=True)}")
            print(f"current  : {current or '(empty database)'}")
            print(f"latest   : {head}")
            print("status   : " + ("up to date" if current == head else "upgrade needed"))
            return 0

        if args.command == "upgrade":
            result = upgrade_database(engine, backup=not args.no_backup)
            if result.backup_path:
                print(f"backup   : {result.backup_path}")
            print(f"schema   : {result.previous_revision or '(none)'} -> {result.current_revision}")
            return 0

        # seed
        upgrade_database(engine)
        with build_session_factory(engine)() as db:
            if args.reset:
                db_file = sqlite_file(engine)
                if db_file is not None and db_file.exists():
                    print(f"backup   : {backup_sqlite(db_file)}")
                clear_all(db)
            try:
                summary = seed_demo_data(db, students=args.students, seed=args.seed)
            except SeedError as exc:
                db.rollback()
                print(f"error: {exc} Use --reset to replace it.", file=sys.stderr)
                return 1
        print(
            f"seeded   : {summary.users} users, {summary.courses} courses, "
            f"{summary.enrollments} enrollments, {summary.sessions} sessions, "
            f"{summary.attendance_records} attendance records ({summary.marked_records} marked)"
        )
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
