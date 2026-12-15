from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Violation


def test_create_user_regression_a06(client: TestClient) -> None:
    """POST /users crashed in the prototype (audit A-06)."""
    response = client.post(
        "/api/v1/users",
        json={"name": "Test Student", "role": "student", "student_roll_no": "R-1"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["role"] == "student"
    # Timestamps are serialised as unambiguous UTC.
    assert body["created_at"].endswith("Z")


def test_create_user_rejects_unknown_role(client: TestClient) -> None:
    response = client.post("/api/v1/users", json={"name": "X", "role": "superuser"})
    assert response.status_code == 422


def test_list_users_paginates(client: TestClient) -> None:
    for i in range(3):
        client.post("/api/v1/users", json={"name": f"User {i}"})
    assert len(client.get("/api/v1/users", params={"limit": 2}).json()) == 2
    # Four test accounts (one per role) exist before the three created here.
    assert len(client.get("/api/v1/users", params={"skip": 6}).json()) == 1


def _violation(db: Session, minute: int, type_: str = "uniform") -> Violation:
    violation = Violation(
        type=type_,
        camera_id="cam-1",
        snapshot_path=f"/static/violations/{minute}.jpg",
        confidence_score=0.9,
        details="test",
        timestamp=datetime(2026, 1, 1, 12, minute),
    )
    db.add(violation)
    db.commit()
    return violation


def test_violations_are_listed_newest_first(client: TestClient, db: Session) -> None:
    _violation(db, 1)
    _violation(db, 30, "proximity")
    _violation(db, 15)
    minutes = [v["snapshot_path"] for v in client.get("/api/v1/violations").json()]
    assert minutes == [
        "/static/violations/30.jpg",
        "/static/violations/15.jpg",
        "/static/violations/1.jpg",
    ]


def test_review_violation_updates_status(client: TestClient, db: Session) -> None:
    violation = _violation(db, 5)
    response = client.post(
        f"/api/v1/violations/{violation.id}/review", params={"status": "confirmed"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"


def test_review_violation_validation_and_404(client: TestClient, db: Session) -> None:
    violation = _violation(db, 5)
    bad = client.post(f"/api/v1/violations/{violation.id}/review", params={"status": "maybe"})
    assert bad.status_code == 422
    missing = client.post("/api/v1/violations/9999/review", params={"status": "dismissed"})
    assert missing.status_code == 404


def test_video_feed_unavailable_without_pipeline(client: TestClient) -> None:
    response = client.get("/api/v1/video_feed")
    assert response.status_code == 503
    assert response.json()["code"] == "service_unavailable"


def test_live_alerts_socket_echoes(client: TestClient) -> None:
    with client.websocket_connect("/ws/live-alerts") as socket:
        socket.send_text("ping")
        assert socket.receive_text() == "Message text was: ping"


def test_violations_can_be_filtered_by_status_and_type(client: TestClient, db: Session) -> None:
    uniform = _violation(db, 1)
    _violation(db, 2, "proximity")
    reviewed = _violation(db, 3, "proximity")
    reviewed.status = "confirmed"
    db.commit()

    def ids(**params: str) -> list[int]:
        return [v["id"] for v in client.get("/api/v1/violations", params=params).json()]

    assert len(ids()) == 3
    assert ids(type="uniform") == [uniform.id]
    assert reviewed.id not in ids(status="pending")
    assert ids(status="confirmed", type="proximity") == [reviewed.id]
    assert client.get("/api/v1/violations", params={"status": "maybe"}).status_code == 422
    assert client.get("/api/v1/violations", params={"type": "other"}).status_code == 422


def test_violation_summary_counts_since_a_moment(client: TestClient, db: Session) -> None:
    _violation(db, 0)  # 12:00 UTC: before the period
    _violation(db, 30)
    _violation(db, 40, "proximity")
    old_pending = _violation(db, 50, "proximity")
    old_pending.timestamp = datetime(2025, 12, 31, 8, 0)
    confirmed = _violation(db, 45, "proximity")
    confirmed.status = "confirmed"
    db.commit()

    response = client.get("/api/v1/violations/summary", params={"since": "2026-01-01T12:10:00Z"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["by_type"] == {"uniform": 1, "proximity": 2}
    assert body["by_status"] == {"pending": 2, "confirmed": 1, "dismissed": 0}
    # Pending counts every event awaiting review, however old.
    assert body["pending"] == 4

    # An offset is honoured: 17:10+05:00 is 12:10 UTC.
    shifted = client.get(
        "/api/v1/violations/summary", params={"since": "2026-01-01T17:10:00+05:00"}
    ).json()
    assert shifted["total"] == 3
    assert client.get("/api/v1/violations/summary").status_code == 422


def test_violation_summary_with_no_events(client: TestClient) -> None:
    body = client.get("/api/v1/violations/summary", params={"since": "2026-01-01T00:00:00Z"}).json()
    assert body["pending"] == 0
    assert body["total"] == 0
    assert body["by_type"] == {"uniform": 0, "proximity": 0}
