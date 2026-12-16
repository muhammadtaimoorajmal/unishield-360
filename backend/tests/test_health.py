from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import __version__
from app.main import create_app


def test_root_reports_service_info(client: TestClient) -> None:
    body = client.get("/").json()
    assert body == {
        "name": "UniShield 360 API",
        "version": __version__,
        "environment": "test",
        "docs": "/docs",
    }


def test_liveness(client: TestClient) -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_readiness_reports_components(client: TestClient) -> None:
    response = client.get("/health/ready")
    assert response.status_code == 200
    components = response.json()["components"]
    assert components["database"]["status"] == "ok"
    assert components["camera"]["status"] == "disabled"


def test_readiness_degraded_when_model_missing(settings, tmp_path: Path) -> None:
    app = create_app(settings.model_copy(update={"model_path": tmp_path / "missing.onnx"}))
    with TestClient(app) as client:
        body = client.get("/health/ready").json()
    assert body["status"] == "degraded"
    assert body["components"]["model"]["status"] == "down"


def test_readiness_lists_missing_general_models(settings, tmp_path: Path) -> None:
    app = create_app(settings.model_copy(update={"detector": "general", "models_dir": tmp_path}))
    with TestClient(app) as client:
        model = client.get("/health/ready").json()["components"]["model"]
    assert model["status"] == "down"
    assert model["detail"] == ("model file missing: yolox_tiny.onnx, vision_model_fp16.onnx")


def test_readiness_503_when_database_unreachable(client: TestClient, app: FastAPI) -> None:
    class BrokenEngine:
        def connect(self):
            raise ConnectionError("database offline")

    real_engine = app.state.engine
    app.state.engine = BrokenEngine()
    try:
        response = client.get("/health/ready")
    finally:
        app.state.engine = real_engine
    assert response.status_code == 503
    assert response.json()["status"] == "down"
    assert response.json()["components"]["database"]["detail"] == "ConnectionError"


def test_openapi_schema_is_generated(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert schema["info"]["version"] == __version__
    assert "/api/v1/attendance_module/courses" in schema["paths"]
