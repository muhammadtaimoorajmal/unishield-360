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
