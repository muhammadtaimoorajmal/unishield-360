"""Sign-in, tokens, cookies, CSRF, rate limiting and password changes."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER, REFRESH_COOKIE
from app.core.config import Settings
from app.core.ratelimit import FailureLimiter
from app.core.security import (
    AuthError,
    TokenService,
    hash_password,
    password_needs_rehash,
    strength_issues,
    verify_password,
)
from app.db.__main__ import main
from app.db.migrate import downgrade_database, upgrade_database
from app.db.seed import DEMO_PASSWORD, seed_demo_data
from app.db.session import build_engine, build_session_factory
from app.models import RefreshToken, Role, User, Violation

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"
CHANGE_PASSWORD = "/api/v1/auth/change-password"

PASSWORD = "Correct-Horse-42"
EMAIL = "officer@campus.example.edu"


@pytest.fixture
def officer(db: Session) -> User:
    user = User(
        name="Officer Example",
        email=EMAIL,
        role=Role.SECURITY,
        password_hash=hash_password(PASSWORD),
    )
    db.add(user)
    db.commit()
    return user


def login(client: TestClient, email: str = EMAIL, password: str = PASSWORD):
    return client.post(LOGIN, json={"email": email, "password": password})


def set_cookie_headers(response) -> list[str]:
    return response.headers.get_list("set-cookie")


# --------------------------------------------------------------------------- passwords
def test_password_hashing_round_trip() -> None:
    hashed = hash_password(PASSWORD)
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, PASSWORD)
    assert not verify_password(hashed, "wrong-password")
    assert not verify_password(None, PASSWORD)
    assert not verify_password("not-a-hash", PASSWORD)
    assert not password_needs_rehash(hashed)


@pytest.mark.parametrize(
    ("password", "fragment"),
    [
        ("short", "at least 10"),
        ("x" * 129, "at most 128"),
        ("aaaaaaaaaaaa", "same few characters"),
        ("officer-is-me-123", "email"),
        ("Example-Officer-1", "name"),
    ],
)
def test_password_policy(password: str, fragment: str) -> None:
    problems = strength_issues(password, email=EMAIL, name="Officer Example")
    assert any(fragment in problem for problem in problems), problems


def test_good_password_has_no_problems() -> None:
    assert strength_issues(PASSWORD, email=EMAIL, name="Officer Example") == []


# --------------------------------------------------------------------------- tokens
def test_access_token_round_trip_and_rejections() -> None:
    tokens = TokenService("s" * 40, access_minutes=15, refresh_days=7)
    issued = tokens.create_access_token(7)
    assert issued.expires_in == 15 * 60
    assert tokens.decode_access_token(issued.token) == 7

    other = TokenService("t" * 40, access_minutes=15, refresh_days=7)
    with pytest.raises(AuthError):
        other.decode_access_token(issued.token)  # wrong signature

    expired = tokens.create_access_token(7, now=datetime.now(UTC) - timedelta(hours=1))
    with pytest.raises(AuthError):
        tokens.decode_access_token(expired.token)

    wrong_type = jwt.encode(
        {"sub": "7", "type": "refresh", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        "s" * 40,
        algorithm="HS256",
    )
    with pytest.raises(AuthError):
        tokens.decode_access_token(wrong_type)

    unsigned = jwt.encode({"sub": "7", "type": "access"}, None, algorithm="none")
    with pytest.raises(AuthError):
        tokens.decode_access_token(unsigned)

    with pytest.raises(AuthError):
        tokens.decode_access_token("garbage")


def test_production_requires_a_strong_secret_key() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, environment="production")
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, environment="production", secret_key="too-short")
    settings = Settings(_env_file=None, environment="production", secret_key="k" * 32)
    assert settings.secure_cookies
    assert not Settings(_env_file=None, environment="development").secure_cookies
    assert Settings(_env_file=None, environment="development", cookie_secure=True).secure_cookies


def test_rate_limiter_window() -> None:
    limiter = FailureLimiter(max_failures=2, window_seconds=60)
    limiter.record_failure("a", now=100)
    assert limiter.retry_after("a", now=101) == 0
    limiter.record_failure("a", now=101)
    assert limiter.retry_after("a", now=102) == 59
    assert limiter.retry_after("b", now=102) == 0
    assert limiter.retry_after("a", now=162) == 0  # window has passed
    limiter.record_failure("a", now=200)
    limiter.reset("a")
    assert limiter.retry_after("a", now=200) == 0


# --------------------------------------------------------------------------- login
def test_login_sets_cookies_and_returns_tokens(anon: TestClient, officer: User) -> None:
    response = login(anon, email="  Officer@Campus.Example.EDU ")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["user"]["email"] == EMAIL
    assert body["user"]["role"] == "security"
    assert "password_hash" not in body["user"]

    cookies = " ".join(set_cookie_headers(response))
    assert f"{ACCESS_COOKIE}=" in cookies and f"{REFRESH_COOKIE}=" in cookies
    assert f"{CSRF_COOKIE}=" in cookies
    assert "Path=/api/v1/auth" in cookies
    assert "HttpOnly" in cookies and "SameSite=strict" in cookies.replace("Strict", "strict")

    # The bearer token and the cookie both authenticate.
    bearer = {"Authorization": f"Bearer {body['access_token']}"}
    assert TestClient(anon.app).get(ME, headers=bearer).json()["id"] == officer.id
    me = anon.get(ME)
    assert me.status_code == 200
    assert me.json()["last_login_at"] is not None


@pytest.mark.parametrize(
    ("email", "password"),
    [(EMAIL, "Wrong-Password-1"), ("nobody@campus.example.edu", PASSWORD)],
)
def test_login_rejects_bad_credentials(
    anon: TestClient, officer: User, email: str, password: str
) -> None:
    response = login(anon, email, password)
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"
    assert not set_cookie_headers(response)


def test_inactive_or_passwordless_users_cannot_sign_in(
    anon: TestClient, db: Session, officer: User
) -> None:
    officer.is_active = False
    db.add(User(name="No Password", email="nopass@campus.example.edu", role=Role.STUDENT))
    db.commit()
    assert login(anon).status_code == 401
    assert login(anon, "nopass@campus.example.edu", PASSWORD).status_code == 401


def test_login_validation(anon: TestClient) -> None:
    assert anon.post(LOGIN, json={"email": "not-an-email", "password": "x"}).status_code == 422
    assert anon.post(LOGIN, json={"email": EMAIL, "password": ""}).status_code == 422


def test_login_is_rate_limited(anon: TestClient, officer: User) -> None:
    for _ in range(5):
        assert login(anon, password="Wrong-Password-1").status_code == 401
    blocked = login(anon)  # even the right password is refused while blocked
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_successful_login_resets_the_account_counter(anon: TestClient, officer: User) -> None:
    for _ in range(4):
        login(anon, password="Wrong-Password-1")
    assert login(anon).status_code == 200
    limiter: FailureLimiter = anon.app.state.login_limiter
    assert limiter.retry_after(f"account:{EMAIL}") == 0


def test_outdated_hash_is_upgraded_on_login(
    anon: TestClient, db: Session, officer: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.auth.password_needs_rehash", lambda _hash: True)
    old_hash = officer.password_hash
    assert login(anon).status_code == 200
    db.expire_all()
    assert db.get(User, officer.id).password_hash != old_hash
    assert verify_password(db.get(User, officer.id).password_hash, PASSWORD)


# --------------------------------------------------------------------------- tokens on requests
def test_missing_bad_and_expired_tokens(anon: TestClient, officer: User) -> None:
    assert anon.get(ME).status_code == 401
    assert anon.get(ME).headers["WWW-Authenticate"] == "Bearer"
    assert anon.get(ME, headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert anon.get(ME, headers={"Authorization": "Basic abc"}).status_code == 401
    tokens: TokenService = anon.app.state.tokens
    expired = tokens.create_access_token(officer.id, now=datetime.now(UTC) - timedelta(hours=1))
    assert anon.get(ME, headers={"Authorization": f"Bearer {expired.token}"}).status_code == 401


def test_deactivated_or_deleted_user_loses_access_immediately(
    app: FastAPI, anon: TestClient, db: Session, officer: User
) -> None:
    headers = {"Authorization": f"Bearer {app.state.tokens.create_access_token(officer.id).token}"}
    assert anon.get(ME, headers=headers).status_code == 200
    officer.is_active = False
    db.commit()
    assert anon.get(ME, headers=headers).status_code == 401
    db.delete(officer)
    db.commit()
    assert anon.get(ME, headers=headers).status_code == 401


# --------------------------------------------------------------------------- CSRF
def test_cookie_requests_that_change_state_need_the_csrf_header(
    anon: TestClient, db: Session, officer: User
) -> None:
    assert login(anon).status_code == 200
    db.add(Violation(type="proximity", camera_id="cam", details="x"))
    db.commit()
    url = "/api/v1/violations/1/review?status=confirmed"

    # Safe methods work with the cookie alone.
    assert anon.get("/api/v1/violations").status_code == 200
    # An unsafe method without the header, or with a wrong one, is refused.
    assert anon.post(url).status_code == 403
    assert anon.post(url, headers={CSRF_HEADER: "forged"}).status_code == 403
    # With the token from the readable cookie it succeeds.
    csrf = anon.cookies.get(CSRF_COOKIE)
    assert csrf
    assert anon.post(url, headers={CSRF_HEADER: csrf}).status_code == 200


def test_bearer_requests_need_no_csrf_header(client: TestClient, db: Session) -> None:
    db.add(Violation(type="proximity", camera_id="cam", details="x"))
    db.commit()
    assert client.post("/api/v1/violations/1/review?status=dismissed").status_code == 200


# --------------------------------------------------------------------------- refresh
def test_refresh_rotates_the_token(anon: TestClient, db: Session, officer: User) -> None:
    first = login(anon)
    old_refresh = first.cookies[REFRESH_COOKIE]

    refreshed = anon.post(REFRESH)
    assert refreshed.status_code == 200, refreshed.text
    new_refresh = refreshed.cookies[REFRESH_COOKIE]
    assert new_refresh != old_refresh
    assert refreshed.json()["access_token"] != first.json()["access_token"]
    assert refreshed.json()["user"]["id"] == officer.id

    tokens = db.scalars(select(RefreshToken).where(RefreshToken.user_id == officer.id)).all()
    assert len(tokens) == 2
    assert len({t.family_id for t in tokens}) == 1
    assert sum(t.revoked_at is None for t in tokens) == 1


def test_reusing_a_refresh_token_revokes_the_whole_family(
    anon: TestClient, db: Session, officer: User
) -> None:
    old_refresh = login(anon).cookies[REFRESH_COOKIE]
    current_refresh = anon.post(REFRESH).cookies[REFRESH_COOKIE]

    anon.cookies.clear()
    reused = anon.post(REFRESH, headers={"Cookie": f"{REFRESH_COOKIE}={old_refresh}"})
    assert reused.status_code == 401
    assert reused.json()["detail"] == "Refresh token has already been used"
    # Every session cookie is cleared, not just one.
    cleared = set_cookie_headers(reused)
    assert len(cleared) == 3
    assert all("Max-Age=0" in header or "expires=" in header.lower() for header in cleared)

    # The legitimate (newer) token of the same family is now dead too.
    anon.cookies.clear()
    stolen = anon.post(REFRESH, headers={"Cookie": f"{REFRESH_COOKIE}={current_refresh}"})
    assert stolen.status_code == 401
    db.expire_all()
    assert all(t.revoked_at is not None for t in db.scalars(select(RefreshToken)))


def test_refresh_without_cookie_or_with_unknown_token(anon: TestClient) -> None:
    assert anon.post(REFRESH).status_code == 401
    unknown = anon.post(REFRESH, headers={"Cookie": f"{REFRESH_COOKIE}=unknown"})
    assert unknown.status_code == 401


def test_expired_refresh_token_is_rejected(anon: TestClient, db: Session, officer: User) -> None:
    login(anon)
    token = db.scalars(select(RefreshToken)).one()
    token.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert anon.post(REFRESH).status_code == 401


def test_refresh_for_deactivated_user_fails(anon: TestClient, db: Session, officer: User) -> None:
    login(anon)
    officer.is_active = False
    db.commit()
    assert anon.post(REFRESH).status_code == 401


# --------------------------------------------------------------------------- logout
def test_logout_revokes_the_refresh_token(anon: TestClient, db: Session, officer: User) -> None:
    refresh_token = login(anon).cookies[REFRESH_COOKIE]
    response = anon.post(LOGOUT)
    assert response.status_code == 204
    assert len(set_cookie_headers(response)) == 3
    assert anon.get(ME).status_code == 401

    anon.cookies.clear()
    replay = anon.post(REFRESH, headers={"Cookie": f"{REFRESH_COOKIE}={refresh_token}"})
    assert replay.status_code == 401


def test_logout_without_a_session_is_harmless(anon: TestClient) -> None:
    assert anon.post(LOGOUT).status_code == 204


# --------------------------------------------------------------------------- change password
def test_change_password(anon: TestClient, db: Session, officer: User) -> None:
    access = login(anon).json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}
    other_device = TestClient(anon.app)
    other_refresh = login(other_device).cookies[REFRESH_COOKIE]

    wrong = anon.post(
        CHANGE_PASSWORD,
        json={"current_password": "Nope-nope-1", "new_password": "Another-Pass-77"},
        headers=headers,
    )
    assert wrong.status_code == 400
    weak = anon.post(
        CHANGE_PASSWORD,
        json={"current_password": PASSWORD, "new_password": "short"},
        headers=headers,
    )
    assert weak.status_code == 422

    done = anon.post(
        CHANGE_PASSWORD,
        json={"current_password": PASSWORD, "new_password": "Another-Pass-77"},
        headers=headers,
    )
    assert done.status_code == 204
    # Every refresh token, on every device, is revoked.
    other_device.cookies.clear()
    replay = other_device.post(REFRESH, headers={"Cookie": f"{REFRESH_COOKIE}={other_refresh}"})
    assert replay.status_code == 401
    assert login(anon).status_code == 401
    assert login(anon, password="Another-Pass-77").status_code == 200


# --------------------------------------------------------------------------- demo data + CLI
def test_seeded_demo_accounts_can_sign_in(anon: TestClient, db: Session) -> None:
    summary = seed_demo_data(db, students=5)
    assert {role for role, _ in summary.accounts} == {
        "owner",
        "admin",
        "faculty",
        "security",
        "student",
    }
    for role, email in summary.accounts:
        response = login(anon, email, DEMO_PASSWORD)
        assert response.status_code == 200, (email, response.text)
        assert response.json()["user"]["role"] == role


def test_seed_without_accounts(db: Session) -> None:
    summary = seed_demo_data(db, students=3, demo_accounts=False)
    assert summary.accounts == ()
    assert all(u.password_hash is None for u in db.scalars(select(User)))


def test_cli_create_admin(tmp_path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"
    args = ["--database-url", url, "create-admin", "--email", "IT@Uni.example.edu"]

    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    assert main([*args, "--password-stdin"]) == 1
    assert "at least 10" in capsys.readouterr().err

    monkeypatch.setattr("sys.stdin", io.StringIO("Admin-Password-99\n"))
    assert main([*args, "--name", "IT Office", "--password-stdin"]) == 0
    assert "created  : administrator it@uni.example.edu" in capsys.readouterr().out

    engine = build_engine(url)
    with build_session_factory(engine)() as db:
        user = db.scalars(select(User)).one()
        assert user.role == Role.ADMIN and user.name == "IT Office"
        assert verify_password(user.password_hash, "Admin-Password-99")
        user.role = Role.FACULTY
        user.is_active = False
        db.commit()

    # Running it again restores the account as an active administrator.
    monkeypatch.setattr("sys.stdin", io.StringIO("Admin-Password-100\n"))
    assert main([*args, "--password-stdin"]) == 0
    assert "updated" in capsys.readouterr().out
    with build_session_factory(engine)() as db:
        user = db.scalars(select(User)).one()
        assert user.role == Role.ADMIN and user.is_active
        assert verify_password(user.password_hash, "Admin-Password-100")
    engine.dispose()


def test_cli_create_admin_interactive_mismatch(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    answers = iter(["Admin-Password-99", "Different-Password-1"])
    monkeypatch.setattr("getpass.getpass", lambda _prompt: next(answers))
    url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"
    assert main(["--database-url", url, "create-admin", "--email", "a@uni.example.edu"]) == 1
    assert "do not match" in capsys.readouterr().err


@pytest.mark.parametrize("email", ["nope", "it@campus.test", "it@campus.local"])
def test_cli_create_admin_rejects_bad_email(tmp_path, monkeypatch, capsys, email: str) -> None:
    """Addresses the sign-in form refuses (reserved domains too) are refused here."""
    monkeypatch.setattr("sys.stdin", io.StringIO("Admin-Password-99\n"))
    url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"
    assert main(["--database-url", url, "create-admin", "--email", email, "--password-stdin"]) == 1
    assert "email" in capsys.readouterr().err


# --------------------------------------------------------------------------- migration 0003
def test_migration_0003_moves_snapshot_paths_and_security_role(tmp_path) -> None:
    engine: Engine = build_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    upgrade_database(engine)
    downgrade_database(engine, "0002")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO violations (type, camera_id, snapshot_path, status, timestamp) "
                "VALUES ('uniform', 'cam', '/static/violations/a.jpg', 'pending', "
                "'2026-01-01 10:00:00'), ('uniform', 'cam', NULL, 'pending', "
                "'2026-01-01 10:00:00')"
            )
        )
    upgrade_database(engine)
    with engine.connect() as connection:
        paths = connection.execute(text("SELECT snapshot_path FROM violations ORDER BY id")).all()
        assert [p[0] for p in paths] == ["violations/a.jpg", None]
        connection.execute(
            text(
                "INSERT INTO users (name, role, created_at) "
                "VALUES ('Guard', 'security', '2026-01-01 10:00:00')"
            )
        )
        connection.commit()

    # Downgrading turns security officers back into students (the old role set).
    downgrade_database(engine, "0002")
    with engine.connect() as connection:
        role = connection.execute(text("SELECT role FROM users WHERE name = 'Guard'")).scalar()
        assert role == "student"
        paths = connection.execute(text("SELECT snapshot_path FROM violations ORDER BY id")).all()
        assert paths[0][0] == "/static/violations/a.jpg"
    engine.dispose()
