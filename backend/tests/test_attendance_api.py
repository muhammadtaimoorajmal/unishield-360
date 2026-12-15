from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.models import Role

BASE = "/api/v1/attendance_module"


def course_payload(**overrides: Any) -> dict[str, Any]:
    payload = {
        "course_code": "CS-401",
        "name": "Database Systems",
        "type": "combined",
        "gender_allocation": "mixed",
        "theory_credit_hours": 3,
        "lab_credit_hours": 1,
        "theory_weekly_hours": 3,
        "lab_weekly_hours": 1,
        "semester_weeks": 16,
        "semester_name": "Spring 2026",
        "start_date": "2026-01-05",  # a Monday
        "instructor": "Dr. Example",
        "theory_schedule": [
            {"day_of_week": "Monday", "start_time": "09:00:00", "end_time": "10:00:00"}
        ],
        "lab_schedule": [
            {"day_of_week": "Tuesday", "start_time": "14:00:00", "end_time": "15:00:00"}
        ],
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def course(client: TestClient) -> dict[str, Any]:
    response = client.post(f"{BASE}/courses", json=course_payload())
    assert response.status_code == 200, response.text
    return response.json()


def enroll(client: TestClient, course_id: int, roll: str, kind: str = "both") -> None:
    response = client.post(
        f"{BASE}/enrollments/auto",
        json={
            "course_id": course_id,
            "student_name": f"Student {roll}",
            "roll_no": roll,
            "enrollment_type": kind,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "success"


def students_by_roll(client: TestClient, course_id: int) -> dict[str, dict[str, Any]]:
    roster = client.get(f"{BASE}/courses/{course_id}/students").json()
    return {s["student_roll_no"]: s for s in roster}


def sessions(client: TestClient, course_id: int, kind: str | None = None) -> list[dict[str, Any]]:
    items = client.get(f"{BASE}/courses/{course_id}/sessions").json()
    return [s for s in items if kind is None or s["session_type"] == kind]


# --------------------------------------------------------------------------- courses
def test_create_course_generates_full_timetable(client: TestClient, course: dict) -> None:
    assert course["theory_schedule"][0]["start_time"] == "09:00:00"
    all_sessions = sessions(client, course["id"])
    assert len(all_sessions) == 32
    assert len(sessions(client, course["id"], "theory")) == 16
    assert {s["status"] for s in all_sessions} == {"pending"}
    dates = sorted(s["date"] for s in sessions(client, course["id"], "theory"))
    assert dates[0] == "2026-01-05"
    assert dates[-1] == "2026-04-20"


def test_mid_week_start_skips_earlier_days(client: TestClient) -> None:
    created = client.post(
        f"{BASE}/courses",
        json=course_payload(
            start_date="2026-01-07",  # Wednesday
            lab_schedule=[
                {"day_of_week": "Friday", "start_time": "14:00:00", "end_time": "15:00:00"}
            ],
        ),
    ).json()
    assert len(sessions(client, created["id"], "theory")) == 15  # Monday of week 1 skipped
    assert len(sessions(client, created["id"], "lab")) == 16


def test_duplicate_course_code_is_a_conflict(client: TestClient, course: dict) -> None:
    response = client.post(f"{BASE}/courses", json=course_payload())
    assert response.status_code == 409
    assert response.json()["code"] == "conflict"
    assert len(client.get(f"{BASE}/courses").json()) == 1


def test_course_validation(client: TestClient) -> None:
    response = client.post(f"{BASE}/courses", json=course_payload(semester_weeks=0))
    assert response.status_code == 422


def test_update_course_regenerates_sessions(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "R1")
    updated = client.put(
        f"{BASE}/courses/{course['id']}",
        json=course_payload(
            semester_weeks=8,
            lab_schedule=[
                {"day_of_week": "Thursday", "start_time": "11:00:00", "end_time": "12:00:00"}
            ],
        ),
    )
    assert updated.status_code == 200
    assert updated.json()["semester_weeks"] == 8
    labs = sessions(client, course["id"], "lab")
    assert len(labs) == 8
    assert all(s["start_time"] == "11:00:00" for s in labs)
    student_id = students_by_roll(client, course["id"])["R1"]["id"]
    assert len(client.get(f"/api/v1/attendance/{student_id}").json()) == 16


def test_delete_course_removes_everything(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "R1")
    assert client.delete(f"{BASE}/courses/{course['id']}").json() == {
        "message": "Course deleted successfully"
    }
    assert client.get(f"{BASE}/courses").json() == []
    assert sessions(client, course["id"]) == []
    assert client.delete(f"{BASE}/courses/{course['id']}").status_code == 404


# --------------------------------------------------------------------------- enrollment
def test_enrollment_types_create_matching_registers(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "BOTH", "both")
    enroll(client, course["id"], "THY", "theory")
    enroll(client, course["id"], "LAB", "lab")

    roster = students_by_roll(client, course["id"])
    assert {roll: s["enrollment_type"] for roll, s in roster.items()} == {
        "BOTH": "both",
        "THY": "theory",
        "LAB": "lab",
    }
    counts = {
        roll: len(client.get(f"/api/v1/attendance/{s['id']}").json()) for roll, s in roster.items()
    }
    assert counts == {"BOTH": 32, "THY": 16, "LAB": 16}


def test_duplicate_enrollment_is_rejected(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "R1")
    response = client.post(
        f"{BASE}/enrollments/auto",
        json={"course_id": course["id"], "student_name": "Again", "roll_no": "R1"},
    )
    assert response.status_code == 400


def test_auto_enroll_unknown_course_is_404(client: TestClient) -> None:
    response = client.post(
        f"{BASE}/enrollments/auto",
        json={"course_id": 999, "student_name": "Nobody", "roll_no": "R0"},
    )
    assert response.status_code == 404


def test_enroll_existing_student(client: TestClient, course: dict) -> None:
    student = client.post("/api/v1/users", json={"name": "Existing"}).json()
    response = client.post(
        f"{BASE}/enrollments",
        json={"student_id": student["id"], "course_id": course["id"], "enrollment_type": "lab"},
    )
    assert response.status_code == 200
    assert response.json()["student"]["name"] == "Existing"
    missing = client.post(
        f"{BASE}/enrollments", json={"student_id": 999, "course_id": course["id"]}
    )
    assert missing.status_code == 404


def test_remove_enrollment_deletes_registers(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "R1")
    student_id = students_by_roll(client, course["id"])["R1"]["id"]
    response = client.delete(f"{BASE}/enrollments/{course['id']}/{student_id}")
    assert response.status_code == 200
    assert client.get(f"/api/v1/attendance/{student_id}").json() == []
    assert client.delete(f"{BASE}/enrollments/{course['id']}/{student_id}").status_code == 404


def session_payload(course_id: int, **overrides: Any) -> dict[str, Any]:
    payload = {
        "course_id": course_id,
        "session_type": "lab",
        "date": "2026-05-01",
        "start_time": "10:00:00",
        "end_time": "11:00:00",
    }
    payload.update(overrides)
    return payload


def test_manual_session_respects_enrollment_type(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "THY", "theory")
    enroll(client, course["id"], "LAB", "lab")
    faculty = client.post("/api/v1/users", json={"name": "Dr. Lab", "role": "faculty"}).json()
    created = client.post(
        f"{BASE}/sessions", json=session_payload(course["id"], instructor_id=faculty["id"])
    )
    assert created.status_code == 200, created.text
    assert created.json()["instructor_id"] == faculty["id"]
    register = client.get(f"{BASE}/sessions/{created.json()['id']}/attendance").json()
    assert [r["student"]["student_roll_no"] for r in register] == ["LAB"]


def test_manual_session_without_instructor(client: TestClient, course: dict) -> None:
    created = client.post(f"{BASE}/sessions", json=session_payload(course["id"]))
    assert created.status_code == 200, created.text
    assert created.json()["instructor_id"] is None


def test_manual_session_rejects_student_instructor(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "S1")
    student_id = students_by_roll(client, course["id"])["S1"]["id"]
    response = client.post(
        f"{BASE}/sessions", json=session_payload(course["id"], instructor_id=student_id)
    )
    assert response.status_code == 422
    assert "faculty" in response.json()["detail"]
    missing = client.post(f"{BASE}/sessions", json=session_payload(course["id"], instructor_id=999))
    assert missing.status_code == 404


@pytest.mark.parametrize(
    "overrides",
    [
        {"session_type": "seminar"},
        {"status": "cancelled"},
        {"start_time": "11:00:00", "end_time": "10:00:00"},
    ],
)
def test_manual_session_validation(client: TestClient, course: dict, overrides: dict) -> None:
    response = client.post(f"{BASE}/sessions", json=session_payload(course["id"], **overrides))
    assert response.status_code == 422


# --------------------------------------------------------------------------- marking
def test_marking_completes_session_and_feeds_eligibility(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "A", "both")
    enroll(client, course["id"], "B", "theory")
    theory = sessions(client, course["id"], "theory")[0]

    register = client.get(f"{BASE}/sessions/{theory['id']}/attendance").json()
    by_roll = {r["student"]["student_roll_no"]: r for r in register}
    assert set(by_roll) == {"A", "B"}

    first = client.put(f"{BASE}/attendance/{by_roll['A']['id']}", params={"status": "present"})
    assert first.status_code == 200
    assert first.json()["status"] == "success"
    assert first.json()["record"]["status"] == "present"
    assert sessions(client, course["id"], "theory")[0]["status"] == "pending"

    second = client.put(f"{BASE}/attendance/{by_roll['B']['id']}", params={"status": "absent"})
    assert second.json()["record"]["absences_count"] == 1.0
    completed = {s["id"]: s["status"] for s in sessions(client, course["id"])}
    assert completed[theory["id"]] == "completed"

    summary_b = client.get(f"{BASE}/students/{by_roll['B']['student_id']}/summary").json()
    assert summary_b["student"]["roll_no"] == "B"
    (theory_b,) = summary_b["courses"]
    assert theory_b["course_code"] == "CS-401-T"
    # Structured fields let clients build the label in their own language.
    assert theory_b["course_name"] == course["name"]
    assert theory_b["component"] == "theory"
    assert theory_b["course"] == f"{course['name']} (Theory)"
    assert theory_b["total_conducted"] == 1
    assert theory_b["absent"] == 1
    assert theory_b["percentage"] == 0
    assert theory_b["eligibility"] == "Not Eligible"
    assert theory_b["pending_sessions"] == 15

    summary_a = client.get(f"{BASE}/students/{by_roll['A']['student_id']}/summary").json()
    codes = {c["course_code"]: c for c in summary_a["courses"]}
    assert codes["CS-401-T"]["percentage"] == 100
    assert codes["CS-401-L"]["total_conducted"] == 0
    assert codes["CS-401-L"]["eligibility"] == "Eligible"
    assert codes["CS-401-L"]["component"] == "lab"


def test_invalid_attendance_status_is_rejected(client: TestClient, course: dict) -> None:
    enroll(client, course["id"], "A")
    record = client.get(
        f"{BASE}/sessions/{sessions(client, course['id'])[0]['id']}/attendance"
    ).json()[0]
    response = client.put(f"{BASE}/attendance/{record['id']}", params={"status": "maybe"})
    assert response.status_code == 422
    assert client.put(f"{BASE}/attendance/9999", params={"status": "present"}).status_code == 404


def test_session_status_endpoint(client: TestClient, course: dict) -> None:
    session_id = sessions(client, course["id"])[0]["id"]
    ok = client.put(f"{BASE}/sessions/{session_id}/status", params={"status": "completed"})
    assert ok.json() == {"message": "Session status updated to completed"}
    bad = client.put(f"{BASE}/sessions/{session_id}/status", params={"status": "archived"})
    assert bad.status_code == 422
    assert client.put(f"{BASE}/sessions/0/status", params={"status": "pending"}).status_code == 404


def test_summary_for_unknown_student_is_404(client: TestClient) -> None:
    assert client.get(f"{BASE}/students/999/summary").status_code == 404


def test_users_filtered_by_role(client_as: Callable[[Role], TestClient]) -> None:
    owner = client_as(Role.OWNER)  # only owners can create administrators
    assert owner.post("/api/v1/users", json={"name": "Admin", "role": "admin"}).status_code == 201
    owner.post("/api/v1/users", json={"name": "Stu", "role": "student"})
    admins = owner.get(f"{BASE}/users", params={"role": "admin"}).json()
    assert [u["name"] for u in admins] == ["Test Admin", "Admin"]
