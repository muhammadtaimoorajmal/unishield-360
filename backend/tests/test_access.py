"""Platform owner, access governance, the audit trail, signed-in sessions and profiles."""

from __future__ import annotations

import io
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import CSRF_COOKIE, CSRF_HEADER
from app.core.security import hash_password
from app.db.__main__ import main
from app.db.migrate import downgrade_database, upgrade_database
from app.db.session import build_engine, build_session_factory
from app.models import AuditAction, AuditEvent, Role, User
from app.services import access

PASSWORD = "Correct-Horse-2026"


# --------------------------------------------------------------------------- helpers
def _account(db: Session, role: Role, email: str, name: str | None = None) -> User:
    user = User(
        name=name or email.split("@")[0].title(),
        role=role,
        email=email,
        password_hash=hash_password(PASSWORD),
    )
    db.add(user)
    db.commit()
    return user


def _sign_in(app: FastAPI, email: str, user_agent: str = "pytest") -> TestClient:
    """A cookie-authenticated browser-like client, with its CSRF header set."""
    client = TestClient(app, headers={"User-Agent": user_agent})
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    client.headers[CSRF_HEADER] = client.cookies[CSRF_COOKIE]
    return client


def _events(db: Session, action: AuditAction | None = None) -> list[AuditEvent]:
    db.expire_all()
    query = select(AuditEvent).order_by(AuditEvent.id)
    if action is not None:
        query = query.where(AuditEvent.action == action)
    return list(db.scalars(query))


# --------------------------------------------------------------------------- rules (unit)
@pytest.mark.parametrize(
    ("actor", "target", "allowed"),
    [
        (Role.OWNER, Role.OWNER, True),
        (Role.OWNER, Role.ADMIN, True),
        (Role.OWNER, Role.STUDENT, True),
        (Role.ADMIN, Role.OWNER, False),
        (Role.ADMIN, Role.ADMIN, False),
        (Role.ADMIN, Role.FACULTY, True),
        (Role.ADMIN, Role.SECURITY, True),
        (Role.ADMIN, Role.STUDENT, True),
        (Role.FACULTY, Role.STUDENT, False),
        (Role.SECURITY, Role.STUDENT, False),
        (Role.STUDENT, Role.STUDENT, False),
    ],
)
def test_can_manage(actor: Role, target: Role, allowed: bool) -> None:
    assert access.can_manage(User(id=1, name="A", role=actor), target) is allowed


def test_assignable_roles() -> None:
    assert access.assignable_roles(User(name="O", role=Role.OWNER)) == list(Role)
    assert access.assignable_roles(User(name="A", role=Role.ADMIN)) == [
        Role.STUDENT,
        Role.FACULTY,
        Role.SECURITY,
    ]
    assert Role.OWNER.is_privileged and Role.ADMIN.is_privileged
    assert not Role.FACULTY.is_privileged


def test_self_rules() -> None:
    admin = User(id=1, name="A", role=Role.ADMIN)
    access.check_update(admin, admin, new_role=Role.ADMIN, deactivate=False)
    with pytest.raises(access.AccessViolation) as role_change:
        access.check_update(admin, admin, new_role=Role.FACULTY, deactivate=False)
    assert role_change.value.status_code == 409
    with pytest.raises(access.AccessViolation) as deactivate:
        access.check_update(admin, admin, new_role=None, deactivate=True)
    assert deactivate.value.status_code == 409


# --------------------------------------------------------------------------- governance (API)
def test_only_owners_create_privileged_accounts(
    client_as: Callable[[Role], TestClient],
) -> None:
    admin, owner = client_as(Role.ADMIN), client_as(Role.OWNER)
    for role in ("admin", "owner"):
        denied = admin.post("/api/v1/users", json={"name": "X", "role": role})
        assert denied.status_code == 403
        assert "platform owner" in denied.json()["detail"]
        assert (
            owner.post("/api/v1/users", json={"name": f"New {role}", "role": role}).status_code
            == 201
        )
    assert (
        admin.post("/api/v1/users", json={"name": "Guard", "role": "security"}).status_code == 201
    )


def test_admins_cannot_change_privileged_accounts(
    client_as: Callable[[Role], TestClient], accounts: dict[Role, User], db: Session
) -> None:
    admin = client_as(Role.ADMIN)
    other_admin = User(name="Second Admin", role=Role.ADMIN)
    db.add(other_admin)
    db.commit()
    for target in (accounts[Role.OWNER].id, other_admin.id):
        assert admin.patch(f"/api/v1/users/{target}", json={"department": "X"}).status_code == 403
        assert admin.patch(f"/api/v1/users/{target}", json={"is_active": False}).status_code == 403
    # Nor can they hand out administrator access.
    faculty = accounts[Role.FACULTY].id
    assert admin.patch(f"/api/v1/users/{faculty}", json={"role": "admin"}).status_code == 403
    # But they keep their own details current.
    me = accounts[Role.ADMIN].id
    assert admin.patch(f"/api/v1/users/{me}", json={"department": "IT"}).status_code == 200


def test_owner_grants_and_revokes_admin_access(
    client_as: Callable[[Role], TestClient], accounts: dict[Role, User], db: Session
) -> None:
    owner = client_as(Role.OWNER)
    faculty = accounts[Role.FACULTY]
    assert (
        owner.patch(f"/api/v1/users/{faculty.id}", json={"role": "admin"}).json()["role"] == "admin"
    )
    # The new administrator can now manage users.
    assert client_as(Role.ADMIN).get("/api/v1/users").status_code == 200
    assert owner.patch(f"/api/v1/users/{faculty.id}", json={"role": "faculty"}).status_code == 200
    admin = accounts[Role.ADMIN]
    assert owner.patch(f"/api/v1/users/{admin.id}", json={"is_active": False}).status_code == 200

    changes = _events(db, AuditAction.ROLE_CHANGED)
    assert [event.details for event in changes] == [
        {"role": ["faculty", "admin"]},
        {"role": ["admin", "faculty"]},
    ]
    assert all(event.actor_name == "Test Owner" for event in changes)
    assert [e.target_id for e in _events(db, AuditAction.USER_DEACTIVATED)] == [admin.id]


def test_owner_cannot_lock_themselves_out(
    client_as: Callable[[Role], TestClient], accounts: dict[Role, User]
) -> None:
    owner = client_as(Role.OWNER)
    me = accounts[Role.OWNER].id
    assert owner.patch(f"/api/v1/users/{me}", json={"role": "admin"}).status_code == 409
    assert owner.patch(f"/api/v1/users/{me}", json={"is_active": False}).status_code == 409
    assert owner.patch(f"/api/v1/users/{me}", json={"name": "Renamed Owner"}).status_code == 200


# --------------------------------------------------------------------------- audit trail
def test_user_changes_are_audited_without_secrets(
    client: TestClient, accounts: dict[Role, User], db: Session
) -> None:
    created = client.post(
        "/api/v1/users",
        json={
            "name": "Audited Person",
            "role": "student",
            "email": "audited@uni.example.edu",
            "password": "Tulip-Garden-2026",
        },
    ).json()
    client.patch(
        f"/api/v1/users/{created['id']}",
        json={"department": "Physics", "password": "Another-Pass-2026"},
    )
    client.patch(f"/api/v1/users/{created['id']}", json={"is_active": False})
    client.patch(f"/api/v1/users/{created['id']}", json={"is_active": True})

    actions = [event.action for event in _events(db)]
    assert actions == [
        AuditAction.USER_CREATED,
        AuditAction.PASSWORD_RESET,
        AuditAction.USER_UPDATED,
        AuditAction.USER_DEACTIVATED,
        AuditAction.USER_REACTIVATED,
    ]
    updated = _events(db, AuditAction.USER_UPDATED)[0]
    assert updated.details == {"department": [None, "Physics"]}
    for event in _events(db):
        assert "password" not in str(event.details).lower()
        assert event.actor_id == accounts[Role.ADMIN].id


def test_audit_endpoint_filters(
    client: TestClient, client_as: Callable[[Role], TestClient], accounts: dict[Role, User]
) -> None:
    student = accounts[Role.STUDENT].id
    client.patch(f"/api/v1/users/{student}", json={"section": "B"})
    client.post("/api/v1/users", json={"name": "Someone", "role": "faculty"})

    everything = client.get("/api/v1/audit").json()
    assert [e["action"] for e in everything] == ["user_created", "user_updated"]  # newest first
    only_updates = client.get("/api/v1/audit", params={"action": "user_updated"}).json()
    assert [e["target_id"] for e in only_updates] == [student]
    about_student = client.get("/api/v1/audit", params={"user_id": student}).json()
    assert len(about_student) == 1
    assert client.get("/api/v1/audit", params={"action": "nope"}).status_code == 422
    assert client_as(Role.OWNER).get("/api/v1/audit").status_code == 200
    for role in (Role.FACULTY, Role.SECURITY, Role.STUDENT):
        assert client_as(role).get("/api/v1/audit").status_code == 403


def test_sign_in_sign_out_and_password_change_are_audited(
    app: FastAPI, anon: TestClient, db: Session
) -> None:
    user = _account(db, Role.FACULTY, "lecturer@uni.example.edu")
    browser = _sign_in(app, user.email)
    assert browser.post("/api/v1/auth/logout").status_code == 204
    browser = _sign_in(app, user.email)
    changed = browser.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "Brand-New-Pass-2026"},
    )
    assert changed.status_code == 204
    actions = [event.action for event in _events(db)]
    assert actions == [
        AuditAction.SIGNED_IN,
        AuditAction.SIGNED_OUT,
        AuditAction.SIGNED_IN,
        AuditAction.PASSWORD_CHANGED,
    ]
    assert all(event.target_id == user.id and event.ip_address for event in _events(db))


# --------------------------------------------------------------------------- sessions
def test_signed_in_devices_can_be_listed_and_signed_out(
    app: FastAPI, anon: TestClient, db: Session
) -> None:
    user = _account(db, Role.SECURITY, "guard@uni.example.edu")
    laptop = _sign_in(app, user.email, "Laptop browser")
    phone = _sign_in(app, user.email, "Phone browser")
    tablet = _sign_in(app, user.email, "Tablet browser")

    sessions = laptop.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 3
    assert [s["user_agent"] for s in sessions if s["current"]] == ["Laptop browser"]
    phone_id = next(s["id"] for s in sessions if s["user_agent"] == "Phone browser")
    current_id = next(s["id"] for s in sessions if s["current"])

    assert laptop.delete(f"/api/v1/auth/sessions/{current_id}").status_code == 409
    assert laptop.delete("/api/v1/auth/sessions/unknown").status_code == 404
    assert laptop.delete(f"/api/v1/auth/sessions/{phone_id}").status_code == 204
    assert phone.post("/api/v1/auth/refresh").status_code == 401

    assert laptop.post("/api/v1/auth/sessions/revoke-others").json() == {"revoked": 1}
    assert tablet.post("/api/v1/auth/refresh").status_code == 401
    assert laptop.post("/api/v1/auth/refresh").status_code == 200
    laptop.headers[CSRF_HEADER] = laptop.cookies[CSRF_COOKIE]  # rotated by the refresh
    assert [s["user_agent"] for s in laptop.get("/api/v1/auth/sessions").json()] == [
        "Laptop browser"
    ]
    assert laptop.post("/api/v1/auth/sessions/revoke-others").json() == {"revoked": 0}
    revoked = _events(db, AuditAction.SESSION_REVOKED)
    assert [event.details for event in revoked] == [{"sessions": 1}, {"sessions": 1}]


def test_sessions_of_other_users_cannot_be_revoked(
    app: FastAPI, anon: TestClient, db: Session
) -> None:
    alice = _account(db, Role.FACULTY, "alice@uni.example.edu")
    bob = _account(db, Role.FACULTY, "bob@uni.example.edu")
    alice_browser = _sign_in(app, alice.email)
    bob_browser = _sign_in(app, bob.email)
    bob_session = bob_browser.get("/api/v1/auth/sessions").json()[0]["id"]
    assert alice_browser.delete(f"/api/v1/auth/sessions/{bob_session}").status_code == 404
    assert bob_browser.post("/api/v1/auth/refresh").status_code == 200


# --------------------------------------------------------------------------- profile + activity
def test_staff_edit_their_own_name(
    client_as: Callable[[Role], TestClient], accounts: dict[Role, User], db: Session
) -> None:
    faculty = client_as(Role.FACULTY)
    response = faculty.patch("/api/v1/auth/me", json={"name": "Dr. Renamed"})
    assert response.status_code == 200 and response.json()["name"] == "Dr. Renamed"
    assert faculty.patch("/api/v1/auth/me", json={"name": "Dr. Renamed"}).status_code == 200
    assert faculty.patch("/api/v1/auth/me", json={"name": ""}).status_code == 422
    event = _events(db, AuditAction.PROFILE_UPDATED)
    assert len(event) == 1  # the unchanged second request records nothing
    assert event[0].details == {"name": ["Test Faculty", "Dr. Renamed"]}

    student = client_as(Role.STUDENT).patch("/api/v1/auth/me", json={"name": "Other"})
    assert student.status_code == 403


def test_activity_lists_events_about_me(
    client: TestClient, client_as: Callable[[Role], TestClient], accounts: dict[Role, User]
) -> None:
    client.patch(f"/api/v1/users/{accounts[Role.STUDENT].id}", json={"section": "C"})
    client.patch(f"/api/v1/users/{accounts[Role.FACULTY].id}", json={"department": "Maths"})
    mine = client_as(Role.STUDENT).get("/api/v1/auth/activity").json()
    assert [(e["action"], e["actor_name"]) for e in mine] == [("user_updated", "Test Admin")]
    assert client_as(Role.STUDENT).get("/api/v1/auth/activity?limit=0").status_code == 422


# --------------------------------------------------------------------------- CLI + migration
def test_cli_create_owner(tmp_path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"
    monkeypatch.setattr("sys.stdin", io.StringIO("Admin-Password-99\n"))
    assert (
        main(
            [
                "--database-url",
                url,
                "create-admin",
                "--email",
                "boss@uni.example.edu",
                "--password-stdin",
            ]
        )
        == 0
    )
    monkeypatch.setattr("sys.stdin", io.StringIO("Owner-Password-99\n"))
    args = ["--database-url", url, "create-owner", "--email", "boss@uni.example.edu"]
    assert main([*args, "--password-stdin"]) == 0
    assert "updated  : owner boss@uni.example.edu" in capsys.readouterr().out

    engine = build_engine(url)
    with build_session_factory(engine)() as db:
        assert db.scalars(select(User.role)).one() == Role.OWNER
        events = list(db.scalars(select(AuditEvent).order_by(AuditEvent.id)))
        assert [e.action for e in events] == [AuditAction.USER_CREATED, AuditAction.ROLE_CHANGED]
        assert events[1].details == {"role": ["admin", "owner"], "source": "command line"}
        assert all(e.actor_id is None for e in events)
    engine.dispose()


def test_migration_0004_downgrade_turns_owners_into_admins(tmp_path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    upgrade_database(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (name, role, is_active, created_at) "
                "VALUES ('Owner', 'owner', 1, '2026-12-15 00:00:00')"
            )
        )
    downgrade_database(engine, "0003")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT role FROM users")).scalar() == "admin"
        tables = {
            row[0]
            for row in connection.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'table'")
            )
        }
        assert "audit_events" not in tables
    upgrade_database(engine)
    engine.dispose()
