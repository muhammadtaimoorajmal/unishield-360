"""Role-based access control, user administration, evidence media and the alerts socket."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.api.routes.media import resolve_media_path
from app.core.security import hash_password, verify_password
from app.models import RefreshToken, Role, User, Violation
from app.schemas.violation import media_url
from tests.conftest import bearer

ALL = frozenset(Role)
ADMIN = frozenset({Role.OWNER, Role.ADMIN})
STAFF = frozenset({Role.OWNER, Role.ADMIN, Role.FACULTY})
MONITORING = frozenset({Role.OWNER, Role.ADMIN, Role.SECURITY})

ATT = "/api/v1/attendance_module"

# (method, path, json body, roles allowed). Allowed callers may still get 404/422/503:
# the matrix only checks that authorisation lets them through (or stops them).
MATRIX: list[tuple[str, str, dict | None, frozenset[Role]]] = [
    ("GET", "/api/v1/auth/me", None, ALL),
    ("PATCH", "/api/v1/auth/me", {}, ALL),
    ("GET", "/api/v1/auth/sessions", None, ALL),
    ("POST", "/api/v1/auth/sessions/revoke-others", None, ALL),
    ("DELETE", "/api/v1/auth/sessions/missing", None, ALL),
    ("GET", "/api/v1/auth/activity", None, ALL),
    ("GET", "/api/v1/audit", None, ADMIN),
    ("GET", "/api/v1/users", None, ADMIN),
    ("GET", "/api/v1/users/999", None, ADMIN),
    ("POST", "/api/v1/users", {}, ADMIN),
    ("PATCH", "/api/v1/users/999", {}, ADMIN),
    ("GET", f"{ATT}/courses", None, ALL),
    ("POST", f"{ATT}/courses", {}, ADMIN),
    ("PUT", f"{ATT}/courses/999", {}, ADMIN),
    ("DELETE", f"{ATT}/courses/999", None, ADMIN),
    ("GET", f"{ATT}/users", None, STAFF),
    ("POST", f"{ATT}/enrollments", {}, STAFF),
    ("POST", f"{ATT}/enrollments/auto", {}, STAFF),
    ("GET", f"{ATT}/courses/999/students", None, STAFF),
    ("DELETE", f"{ATT}/enrollments/999/999", None, STAFF),
    ("POST", f"{ATT}/sessions", {}, STAFF),
    ("GET", f"{ATT}/courses/999/sessions", None, STAFF),
    ("PUT", f"{ATT}/sessions/999/status?status=completed", None, STAFF),
    ("GET", f"{ATT}/sessions/999/attendance", None, STAFF),
    ("PUT", f"{ATT}/attendance/999?status=present", None, STAFF),
    ("GET", "/api/v1/violations", None, MONITORING),
    ("GET", "/api/v1/violations/summary?since=2026-01-01T00:00:00Z", None, MONITORING),
    ("POST", "/api/v1/violations/999/review?status=confirmed", None, MONITORING),
    ("GET", "/api/v1/video_feed", None, MONITORING),
    ("GET", "/api/v1/video_feed/status", None, MONITORING),
    ("GET", "/api/v1/media/violations/missing.jpg", None, MONITORING),
]


def _call(client: TestClient, method: str, path: str, body: dict | None):
    return client.request(method, path, json=body)


@pytest.mark.parametrize(("method", "path", "body", "allowed"), MATRIX)
def test_anonymous_callers_are_rejected(
    anon: TestClient, method: str, path: str, body: dict | None, allowed: frozenset[Role]
) -> None:
    assert _call(anon, method, path, body).status_code == 401


@pytest.mark.parametrize(("method", "path", "body", "allowed"), MATRIX)
def test_role_matrix(
    client_as: Callable[[Role], TestClient],
    method: str,
    path: str,
    body: dict | None,
    allowed: frozenset[Role],
) -> None:
    for role in Role:
        status = _call(client_as(role), method, path, body).status_code
        if role in allowed:
            assert status not in (401, 403), (role, method, path, status)
        else:
            assert status == 403, (role, method, path, status)


def test_public_endpoints_need_no_sign_in(anon: TestClient) -> None:
    for path in ("/", "/health/live", "/health/ready", "/openapi.json"):
        assert anon.get(path).status_code == 200, path


def test_security_headers(anon: TestClient) -> None:
    headers = anon.get("/health/live").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in headers["Permissions-Policy"]
    # Errors carry them too.
    assert anon.get("/api/v1/users").headers["X-Frame-Options"] == "DENY"


# --------------------------------------------------------------------------- students' own records
def test_students_see_only_their_own_attendance(
    client_as: Callable[[Role], TestClient], accounts: dict[Role, User], db: Session
) -> None:
    other = User(name="Someone Else", role=Role.STUDENT, student_roll_no="TEST-002")
    db.add(other)
    db.commit()
    student = client_as(Role.STUDENT)
    own = accounts[Role.STUDENT].id
    for path in (f"{ATT}/students/{{id}}/summary", "/api/v1/attendance/{id}"):
        assert student.get(path.format(id=own)).status_code == 200
        assert student.get(path.format(id=other.id)).status_code == 403
        assert client_as(Role.FACULTY).get(path.format(id=other.id)).status_code == 200
        assert client_as(Role.SECURITY).get(path.format(id=other.id)).status_code == 403
    assert client_as(Role.ADMIN).get(f"{ATT}/students/99999/summary").status_code == 404


# --------------------------------------------------------------------------- user administration
def test_admin_creates_a_user_who_can_sign_in(client: TestClient, anon: TestClient) -> None:
    created = client.post(
        "/api/v1/users",
        json={
            "name": "Dr. New Faculty",
            "role": "faculty",
            "email": "New.Faculty@Uni.example.edu",
            "password": "Faculty-Pass-2026",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["email"] == "new.faculty@uni.example.edu"
    assert body["can_sign_in"] is True
    assert "password" not in body and "password_hash" not in body
    login = anon.post(
        "/api/v1/auth/login",
        json={"email": "new.faculty@uni.example.edu", "password": "Faculty-Pass-2026"},
    )
    assert login.status_code == 200


def test_user_creation_validation(client: TestClient) -> None:
    no_email = client.post("/api/v1/users", json={"name": "X", "password": "Strong-Pass-123"})
    assert no_email.status_code == 422
    assert "email" in no_email.json()["detail"]
    weak = client.post(
        "/api/v1/users", json={"name": "X", "email": "x@uni.example.edu", "password": "weak"}
    )
    assert weak.status_code == 422
    assert client.post("/api/v1/users", json={"name": "X", "email": "nope"}).status_code == 422
    duplicate = client.post("/api/v1/users", json={"name": "Y", "email": "admin@test.example.edu"})
    assert duplicate.status_code == 409


def test_list_users_filters(client: TestClient) -> None:
    by_role = client.get("/api/v1/users", params={"role": "security"}).json()
    assert [u["name"] for u in by_role] == ["Test Security"]
    by_text = client.get("/api/v1/users", params={"search": "test-001"}).json()
    assert [u["student_roll_no"] for u in by_text] == ["TEST-001"]
    by_email = client.get("/api/v1/users", params={"search": "FACULTY@test"}).json()
    assert [u["name"] for u in by_email] == ["Test Faculty"]
    assert client.get("/api/v1/users/999").status_code == 404


def test_admin_updates_a_user(client: TestClient, accounts: dict[Role, User], db: Session) -> None:
    faculty = accounts[Role.FACULTY]
    response = client.patch(
        f"/api/v1/users/{faculty.id}", json={"department": "Physics", "role": "security"}
    )
    assert response.status_code == 200
    assert response.json()["department"] == "Physics"
    assert response.json()["role"] == "security"

    assert client.patch(f"/api/v1/users/{faculty.id}", json={"name": None}).status_code == 422
    assert client.patch(f"/api/v1/users/{faculty.id}", json={"role": "boss"}).status_code == 422
    assert client.patch("/api/v1/users/999", json={"name": "X"}).status_code == 404


def test_role_change_takes_effect_immediately(
    client_as: Callable[[Role], TestClient], accounts: dict[Role, User]
) -> None:
    faculty_client = client_as(Role.FACULTY)
    assert faculty_client.get(f"{ATT}/users").status_code == 200
    admin = client_as(Role.ADMIN)
    admin.patch(f"/api/v1/users/{accounts[Role.FACULTY].id}", json={"role": "student"})
    assert faculty_client.get(f"{ATT}/users").status_code == 403


def test_admin_cannot_lock_themselves_out(client: TestClient, accounts: dict[Role, User]) -> None:
    me = accounts[Role.ADMIN].id
    assert client.patch(f"/api/v1/users/{me}", json={"role": "faculty"}).status_code == 409
    assert client.patch(f"/api/v1/users/{me}", json={"is_active": False}).status_code == 409
    assert client.patch(f"/api/v1/users/{me}", json={"role": "admin"}).status_code == 200


def test_password_reset_and_deactivation_end_sessions(
    client: TestClient, anon: TestClient, db: Session
) -> None:
    user = User(
        name="Guard Example",
        email="guard@uni.example.edu",
        role=Role.SECURITY,
        password_hash=hash_password("Guard-Pass-2026"),
    )
    db.add(user)
    db.commit()
    login = anon.post(
        "/api/v1/auth/login", json={"email": "guard@uni.example.edu", "password": "Guard-Pass-2026"}
    )
    assert login.status_code == 200

    reset = client.patch(f"/api/v1/users/{user.id}", json={"password": "Reset-Pass-2026"})
    assert reset.status_code == 200
    db.expire_all()
    assert verify_password(db.get(User, user.id).password_hash, "Reset-Pass-2026")
    tokens = db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)).all()
    assert tokens and all(t.revoked_at is not None for t in tokens)
    assert anon.post("/api/v1/auth/refresh").status_code == 401

    weak = client.patch(f"/api/v1/users/{user.id}", json={"password": "guard"})
    assert weak.status_code == 422

    anon.post(
        "/api/v1/auth/login", json={"email": "guard@uni.example.edu", "password": "Reset-Pass-2026"}
    )
    assert client.patch(f"/api/v1/users/{user.id}", json={"is_active": False}).status_code == 200
    assert anon.get("/api/v1/auth/me").status_code == 401
    assert anon.post("/api/v1/auth/refresh").status_code == 401


# --------------------------------------------------------------------------- violations review
def test_review_records_the_reviewer(
    client_as: Callable[[Role], TestClient], accounts: dict[Role, User], db: Session
) -> None:
    violation = Violation(
        type="proximity", camera_id="cam-1", snapshot_path="violations/a.jpg", details="x"
    )
    db.add(violation)
    db.commit()
    security = client_as(Role.SECURITY)

    confirmed = security.post(f"/api/v1/violations/{violation.id}/review?status=confirmed")
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["reviewed_by_id"] == accounts[Role.SECURITY].id
    assert body["reviewed_at"].endswith("Z")
    assert body["snapshot_url"] == "/api/v1/media/violations/a.jpg"

    reopened = security.post(f"/api/v1/violations/{violation.id}/review?status=pending").json()
    assert reopened["reviewed_by_id"] is None and reopened["reviewed_at"] is None


@pytest.mark.parametrize(
    ("stored", "url"),
    [
        (None, None),
        ("", None),
        ("violations/a.jpg", "/api/v1/media/violations/a.jpg"),
        ("/static/violations/a.jpg", "/api/v1/media/violations/a.jpg"),
    ],
)
def test_media_url(stored: str | None, url: str | None) -> None:
    assert media_url(stored) == url


# --------------------------------------------------------------------------- media
@pytest.fixture
def snapshot(app: FastAPI) -> Path:
    path = app.state.settings.media_dir / "violations" / "evidence.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xff\xd8\xff\xe0 fake jpeg")
    (app.state.settings.media_dir / "notes.txt").write_text("not an image")
    return path


def test_media_is_served_to_monitoring_staff(
    client_as: Callable[[Role], TestClient], anon: TestClient, snapshot: Path
) -> None:
    url = "/api/v1/media/violations/evidence.jpg"
    response = client_as(Role.SECURITY).get(url)
    assert response.status_code == 200
    assert response.content == snapshot.read_bytes()
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == "private, max-age=3600"
    assert client_as(Role.STUDENT).get(url).status_code == 403
    assert client_as(Role.FACULTY).get(url).status_code == 403
    assert anon.get(url).status_code == 401
    # The old public mount is gone.
    assert anon.get("/static/violations/evidence.jpg").status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "notes.txt",
        "violations",
        "violations/missing.jpg",
        "..%2Ftest.db",
        "%2e%2e/%2e%2e/secret.jpg",
        "violations/..%2F..%2Fsecret.jpg",
    ],
)
def test_media_refuses_anything_else(
    client_as: Callable[[Role], TestClient], snapshot: Path, path: str
) -> None:
    assert client_as(Role.ADMIN).get(f"/api/v1/media/{path}").status_code == 404


def test_resolve_media_path_blocks_traversal(tmp_path: Path) -> None:
    root = tmp_path / "media"
    root.mkdir()
    (tmp_path / "secret.jpg").write_bytes(b"x")
    assert resolve_media_path(root, "violations/a.jpg") == (root / "violations/a.jpg").resolve()
    assert resolve_media_path(root, "../secret.jpg") is None
    assert resolve_media_path(root, "a/../../secret.jpg") is None
    assert resolve_media_path(root, str(tmp_path / "secret.jpg")) is None
    assert resolve_media_path(root, "") is None
    assert resolve_media_path(root, ".") is None


# --------------------------------------------------------------------------- WebSocket
def _closed_with(client: TestClient, **kwargs: object) -> int:
    with (
        pytest.raises(WebSocketDisconnect) as info,
        client.websocket_connect("/ws/live-alerts", **kwargs) as socket,
    ):
        socket.receive_text()
    return info.value.code


def test_websocket_requires_a_monitoring_role(
    app: FastAPI, anon: TestClient, accounts: dict[Role, User]
) -> None:
    assert _closed_with(anon) == 4401
    assert _closed_with(anon, headers=bearer(app, accounts[Role.STUDENT])) == 4401
    assert _closed_with(anon, headers={"Authorization": "Bearer nonsense"}) == 4401

    with anon.websocket_connect(
        "/ws/live-alerts", headers=bearer(app, accounts[Role.SECURITY])
    ) as socket:
        socket.send_text("ping")
        assert socket.receive_text() == "Message text was: ping"


def test_websocket_cookie_needs_an_allowed_origin(anon: TestClient, db: Session) -> None:
    db.add(
        User(
            name="Cookie Guard",
            email="cookie.guard@uni.example.edu",
            role=Role.SECURITY,
            password_hash=hash_password("Guard-Pass-2026"),
        )
    )
    db.commit()
    login = anon.post(
        "/api/v1/auth/login",
        json={"email": "cookie.guard@uni.example.edu", "password": "Guard-Pass-2026"},
    )
    assert login.status_code == 200

    assert _closed_with(anon, headers={"Origin": "https://evil.example"}) == 4401
    with anon.websocket_connect(
        "/ws/live-alerts", headers={"Origin": "http://localhost:3000"}
    ) as socket:
        socket.send_text("hello")
        assert socket.receive_text() == "Message text was: hello"
