from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_404_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["detail"] == "Not Found"
    assert body["code"] == "not_found"
    assert body["request_id"] == response.headers["x-request-id"]


def test_validation_error_envelope(client: TestClient) -> None:
    response = client.post("/api/v1/users", json={"role": "student"})  # name missing
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert any(err["loc"][-1] == "name" for err in body["detail"])


def test_unhandled_exception_returns_500_with_request_id(app: FastAPI) -> None:
    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("kaboom")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom", headers={"X-Request-ID": "trace-123"})
    assert response.status_code == 500
    assert response.json() == {
        "detail": "Internal server error",
        "code": "internal_error",
        "request_id": "trace-123",
    }
    assert response.headers["x-request-id"] == "trace-123"


def test_incoming_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health/live", headers={"X-Request-ID": "abc-DEF_1.2"})
    assert response.headers["x-request-id"] == "abc-DEF_1.2"


def test_unsafe_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/health/live", headers={"X-Request-ID": "bad id<script>"})
    request_id = response.headers["x-request-id"]
    assert request_id != "bad id<script>"
    assert len(request_id) == 32


def test_cors_allows_configured_frontend_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/violations",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    response = client.get("/health/live", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers
