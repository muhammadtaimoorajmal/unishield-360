"""English and Urdu: language negotiation, translated errors and the user's preference."""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import i18n
from app.core.security import hash_password
from app.db.migrate import downgrade_database, upgrade_database
from app.db.session import build_engine
from app.models import Role, User
from app.models.enums import Locale

APP_DIR = Path(__file__).resolve().parents[1] / "app"
URDU = {"Accept-Language": "ur-PK,ur;q=0.9,en;q=0.5"}


# --------------------------------------------------------------------------- negotiation
@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, Locale.EN),
        ("", Locale.EN),
        ("ur", Locale.UR),
        ("ur-PK", Locale.UR),
        ("en-GB,en;q=0.9", Locale.EN),
        ("fr-FR,ur;q=0.8,en;q=0.5", Locale.UR),
        ("en;q=0.4,ur;q=0.9", Locale.UR),
        ("de,fr", Locale.EN),
        ("ur;q=abc", Locale.UR),
    ],
)
def test_negotiate(header: str | None, expected: Locale) -> None:
    assert i18n.negotiate(header) is expected


# --------------------------------------------------------------------------- translation
def test_english_is_returned_unchanged() -> None:
    assert i18n.translate("Incorrect email or password", Locale.EN) == "Incorrect email or password"


def test_exact_and_patterned_messages_are_translated() -> None:
    assert (
        i18n.translate("Incorrect email or password", Locale.UR) == "ای میل یا پاس ورڈ درست نہیں۔"
    )
    assert i18n.translate("Course not found", Locale.UR) == "کورس نہیں ملا۔"
    assert i18n.translate("File not found", Locale.UR) == "فائل نہیں ملی۔"
    assert "نام" in i18n.translate("name cannot be null", Locale.UR)
    password = i18n.translate(
        "Password must be at least 10 characters; must not contain your name or email address",
        Locale.UR,
    )
    assert password.startswith("پاس ورڈ ایسا ہونا چاہیے جو")
    assert "10" in password
    assert "نام یا ای میل" in password
    assert i18n.translate("New password must be at most 128 characters", Locale.UR).startswith(
        "نیا پاس ورڈ"
    )


def test_unknown_messages_pass_through() -> None:
    assert i18n.translate("Something nobody wrote down", Locale.UR) == "Something nobody wrote down"
    assert i18n.translate("Widget not found", Locale.UR) == "Widget not found"
    assert i18n.translate("Password must sparkle", Locale.UR) == "Password must sparkle"
    assert i18n.translate_detail([{"msg": "x"}], Locale.UR) == [{"msg": "x"}]


def test_validation_messages() -> None:
    errors = [
        {"type": "missing", "loc": ["body", "email"], "msg": "Field required"},
        {"type": "string_too_short", "loc": ["body", "name"], "msg": "x", "ctx": {"min_length": 1}},
        {"type": "string_too_long", "loc": ["body", "name"], "msg": "x", "ctx": {"max_length": 9}},
        {"type": "greater_than_equal", "loc": ["body", "n"], "msg": "x", "ctx": {"ge": 1}},
        {"type": "less_than_equal", "loc": ["body", "n"], "msg": "x", "ctx": {"le": 52}},
        {"type": "int_parsing", "loc": ["body", "n"], "msg": "x"},
        {"type": "enum", "loc": ["body", "role"], "msg": "x"},
        {"type": "time_parsing", "loc": ["body", "t"], "msg": "x"},
        {"type": "date_parsing", "loc": ["body", "d"], "msg": "x"},
        {"type": "value_error", "loc": ["body", "email"], "msg": "value is not a valid email"},
        {
            "type": "value_error",
            "loc": ["body"],
            "msg": "Value error, end_time must be later than start_time",
        },
        {"type": "value_error", "loc": ["body"], "msg": "Value error, something new"},
        {"type": "url_parsing", "loc": ["body", "u"], "msg": "x"},
    ]
    translated = i18n.translate_validation(errors, Locale.UR)
    assert [e["loc"] for e in translated] == [e["loc"] for e in errors]
    messages = [e["msg"] for e in translated]
    assert messages[0] == "یہ خانہ ضروری ہے۔"
    assert "9" in messages[2] and "1" in messages[3] and "52" in messages[4]
    assert messages[9] == "ای میل پتہ درست نہیں۔"
    assert messages[10] == "اختتام کا وقت آغاز کے وقت کے بعد ہونا چاہیے۔"
    assert messages[11] == messages[12] == "قدر درست نہیں۔"
    assert all(not any(c.isascii() and c.isalpha() for c in m) for m in messages)
    assert i18n.translate_validation(errors, Locale.EN) is errors


def _string_details_in_code() -> set[str]:
    """Literal ``detail=`` strings and ``AuthError``/``AccessViolation`` messages."""
    found: set[str] = set()
    for path in APP_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.keyword)
                and node.arg == "detail"
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                found.add(node.value.value)
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) in {
                "AuthError",
                "_unauthorized",
                "AccessViolation",
            }:
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        found.add(arg.value)
    return found


def test_every_error_message_in_the_code_has_an_urdu_translation() -> None:
    # Health-check component details are for operators and stay in English.
    operator_only = {
        "model not loaded",
        "model file missing",
        "present (not loaded: camera disabled)",
    }
    missing = {
        message
        for message in _string_details_in_code() - operator_only
        if i18n.translate(message, Locale.UR) == message
    }
    assert not missing, f"Add Urdu translations for: {sorted(missing)}"


def test_catalogue_has_no_stale_entries() -> None:
    source = "\n".join(p.read_text(encoding="utf-8") for p in APP_DIR.rglob("*.py"))
    stale = [message for message in i18n.URDU if source.count(message) < 2]
    assert not stale, f"Translations for messages no longer in the code: {stale}"


# --------------------------------------------------------------------------- API
def test_api_errors_follow_accept_language(anon: TestClient, db: Session) -> None:
    db.add(
        User(
            name="Asma",
            role=Role.FACULTY,
            email="asma@test.example.edu",
            password_hash=hash_password("Tulip-Garden-2026"),
        )
    )
    db.commit()
    body = {"email": "asma@test.example.edu", "password": "Wrong-Password-99"}
    english = anon.post("/api/v1/auth/login", json=body)
    urdu = anon.post("/api/v1/auth/login", json=body, headers=URDU)
    assert english.status_code == urdu.status_code == 401
    assert english.json()["detail"] == "Incorrect email or password"
    assert urdu.json()["detail"] == "ای میل یا پاس ورڈ درست نہیں۔"
    assert urdu.json()["code"] == english.json()["code"]


def test_validation_errors_follow_accept_language(anon: TestClient) -> None:
    response = anon.post("/api/v1/auth/login", json={"password": "x"}, headers=URDU)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"] == ["body", "email"]
    assert detail[0]["msg"] == "یہ خانہ ضروری ہے۔"


def test_not_found_and_permission_errors_in_urdu(client_as: Callable[[Role], TestClient]) -> None:
    admin = client_as(Role.ADMIN)
    response = admin.get("/api/v1/users/999999", headers=URDU)
    assert response.status_code == 404
    assert response.json()["detail"] == "صارف نہیں ملا۔"
    student = client_as(Role.STUDENT)
    response = student.get("/api/v1/users", headers=URDU)
    assert response.status_code == 403
    assert response.json()["detail"] == "آپ کو یہ کام کرنے کی اجازت نہیں۔"


def test_internal_errors_are_translated(app: FastAPI) -> None:
    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("kaboom")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom", headers=URDU)
    assert response.status_code == 500
    assert response.json()["detail"] == i18n.URDU["Internal server error"]


# --------------------------------------------------------------------------- preference
def test_users_default_to_english(client_as: Callable[[Role], TestClient]) -> None:
    assert client_as(Role.FACULTY).get("/api/v1/auth/me").json()["locale"] == "en"


@pytest.mark.parametrize("role", list(Role))
def test_everyone_can_choose_their_language(
    client_as: Callable[[Role], TestClient], role: Role
) -> None:
    client = client_as(role)
    response = client.patch("/api/v1/auth/me", json={"locale": "ur"})
    assert response.status_code == 200, response.text
    assert response.json()["locale"] == "ur"
    assert client.get("/api/v1/auth/me").json()["locale"] == "ur"
    back = client.patch("/api/v1/auth/me", json={"locale": "en"})
    assert back.json()["locale"] == "en"


def test_students_still_cannot_rename_themselves(
    client_as: Callable[[Role], TestClient],
) -> None:
    student = client_as(Role.STUDENT)
    me = student.get("/api/v1/auth/me").json()
    assert student.patch("/api/v1/auth/me", json={"name": "New Name"}).status_code == 403
    # Sending the unchanged name together with a language is fine.
    response = student.patch("/api/v1/auth/me", json={"name": me["name"], "locale": "ur"})
    assert response.status_code == 200
    assert response.json()["name"] == me["name"]


def test_unsupported_languages_are_rejected(client_as: Callable[[Role], TestClient]) -> None:
    response = client_as(Role.FACULTY).patch("/api/v1/auth/me", json={"locale": "fr"})
    assert response.status_code == 422


def test_language_changes_are_not_audited(client_as: Callable[[Role], TestClient]) -> None:
    faculty = client_as(Role.FACULTY)
    faculty.patch("/api/v1/auth/me", json={"locale": "ur"})
    actions = [e["action"] for e in faculty.get("/api/v1/auth/activity").json()]
    assert "profile_updated" not in actions


def test_empty_profile_update_changes_nothing(client_as: Callable[[Role], TestClient]) -> None:
    faculty = client_as(Role.FACULTY)
    before = faculty.get("/api/v1/auth/me").json()
    after = faculty.patch("/api/v1/auth/me", json={})
    assert after.status_code == 200
    assert after.json() == before


# --------------------------------------------------------------------------- migration
def test_migration_0005_adds_locale_with_english_default(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    upgrade_database(engine)
    downgrade_database(engine, "0004")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (name, role, is_active, created_at) "
                "VALUES ('Existing', 'student', 1, '2026-12-15 00:00:00')"
            )
        )
    upgrade_database(engine)
    with engine.begin() as connection:
        assert connection.execute(text("SELECT locale FROM users")).scalar() == "en"
        with pytest.raises(Exception, match=r"(?i)check|constraint"):
            connection.execute(text("UPDATE users SET locale = 'fr'"))
    engine.dispose()
