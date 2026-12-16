"""Database command line.

Run from ``backend/`` (or anywhere, with the package installed)::

    python -m app.db status            # schema revision of the configured database
    python -m app.db upgrade           # apply migrations (backs up SQLite files first)
    python -m app.db seed              # fill an EMPTY database with synthetic demo data
    python -m app.db seed --reset      # back up, wipe and re-seed (development only)
    python -m app.db create-admin --email it@uni.edu --name "IT Office"
                                       # create (or promote) an administrator account
    python -m app.db create-owner --email you@example.com --name "Your Name"
                                       # create (or promote) the platform owner, who alone
                                       # can grant and revoke administrator access

``--database-url`` overrides ``UNISHIELD_DATABASE_URL`` for any command.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.engine import Engine

from app import models as _models  # noqa: F401  (registers every table)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.security import hash_password, strength_issues
from app.db.migrate import (
    backup_sqlite,
    current_revision,
    head_revision,
    is_legacy_database,
    sqlite_file,
    upgrade_database,
)
from app.db.seed import (
    DEFAULT_SEED,
    DEFAULT_STUDENTS,
    SeedError,
    clear_all,
    seed_demo_data,
)
from app.db.session import build_engine, build_session_factory
from app.models import AuditAction, Role, User
from app.services import audit
from app.services.auth import normalize_email, revoke_all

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
    seed.add_argument(
        "--no-accounts", action="store_true", help="do not create the demo sign-in accounts"
    )

    for command, label, default_name in (
        ("create-admin", "an administrator", "Administrator"),
        ("create-owner", "the platform owner", "Platform Owner"),
    ):
        privileged = commands.add_parser(
            command, help=f"create {label}, or promote an existing account and reset its password"
        )
        privileged.add_argument("--email", required=True)
        privileged.add_argument("--name", default=default_name)
        privileged.add_argument(
            "--password-stdin",
            action="store_true",
            help="read the password from standard input instead of prompting",
        )
    return parser


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise ValueError("The passwords do not match.")
    return first


def _create_privileged(engine: Engine, email: str, name: str, password: str, role: Role) -> int:
    email = normalize_email(email)
    try:
        # The same check as the sign-in form: an address it refuses (such as a reserved
        # domain like example.test) would create an account nobody can sign in to.
        TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        print("error: --email must be an email address that can sign in", file=sys.stderr)
        return 1
    problems = strength_issues(password, email=email, name=name)
    if problems:
        print("error: password " + "; ".join(problems), file=sys.stderr)
        return 1
    with build_session_factory(engine)() as db:
        user = db.query(User).filter(User.email == email).one_or_none()
        previous_role = None if user is None else user.role
        if user is None:
            user = User(name=name, email=email, role=role)
            db.add(user)
        else:
            user.role = role
            user.is_active = True
        user.password_hash = hash_password(password)
        db.flush()
        revoke_all(db, user.id)
        if previous_role is None:
            audit.record(
                db,
                AuditAction.USER_CREATED,
                actor=None,
                target=user,
                details={"role": role.value, "source": "command line"},
            )
        elif previous_role != role:
            audit.record(
                db,
                AuditAction.ROLE_CHANGED,
                actor=None,
                target=user,
                details={"role": [previous_role.value, role.value], "source": "command line"},
            )
        db.commit()
        label = "owner" if role is Role.OWNER else "administrator"
        print(f"{'updated' if previous_role else 'created'}  : {label} {email} (id {user.id})")
    return 0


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

        if args.command in ("create-admin", "create-owner"):
            upgrade_database(engine)
            try:
                password = _read_password(args.password_stdin)
            except (ValueError, EOFError, KeyboardInterrupt) as exc:
                print(f"error: {exc or 'cancelled'}", file=sys.stderr)
                return 1
            role = Role.OWNER if args.command == "create-owner" else Role.ADMIN
            return _create_privileged(engine, args.email, args.name, password, role)

        # seed
        upgrade_database(engine)
        with build_session_factory(engine)() as db:
            if args.reset:
                db_file = sqlite_file(engine)
                if db_file is not None and db_file.exists():
                    print(f"backup   : {backup_sqlite(db_file)}")
                clear_all(db)
            try:
                summary = seed_demo_data(
                    db,
                    students=args.students,
                    seed=args.seed,
                    demo_accounts=not args.no_accounts,
                )
            except SeedError as exc:
                db.rollback()
                print(f"error: {exc} Use --reset to replace it.", file=sys.stderr)
                return 1
        print(
            f"seeded   : {summary.users} users, {summary.courses} courses, "
            f"{summary.enrollments} enrollments, {summary.sessions} sessions, "
            f"{summary.attendance_records} attendance records ({summary.marked_records} marked)"
        )
        if summary.accounts:
            print("sign in  : demo password is in the README (demo only, never in production)")
            for role, email in summary.accounts:
                print(f"           {role:<9} {email}")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
