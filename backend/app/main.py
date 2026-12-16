"""Application factory.

Run with::

    uvicorn app.main:app --reload
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app import models as _models  # noqa: F401  (registers every table on Base.metadata)
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from app.core.ratelimit import FailureLimiter
from app.core.security import TokenService
from app.db import build_engine, build_session_factory
from app.db.migrate import current_revision, head_revision, upgrade_database

logger = logging.getLogger("unishield")

DESCRIPTION = """
UniShield 360 API: smart campus compliance monitoring, attendance and exam eligibility.

* **Authentication**: email and password sign-in with short-lived access tokens,
  rotating refresh tokens and role-based access (owner, admin, faculty, security,
  student); your profile and signed-in devices.
* **Users** and **Audit**: account administration and the trail of access changes.
* **Attendance**: courses, timetable generation, enrollment, marking, eligibility.
* **Violations**: policy events from the computer-vision pipeline, with human review;
  repeats of the same people are merged into one event.
* **Cameras**: register campus cameras (webcams, RTSP/HTTP streams, video files).
* **Policy**: the men's uniform in words, its strictness, the site-wide rule switches
  and how evidence is kept (clips, merging repeats, retention), with a preview of the
  uniform on a live camera.
* **Live video**: annotated MJPEG stream and live performance of each camera.
* **Media**: evidence snapshots, close-ups and clips, served only to signed-in
  monitoring staff.
* **Health**: liveness and readiness probes.
"""

OPENAPI_TAGS = [
    {"name": "Health", "description": "Service information and health probes."},
    {
        "name": "Authentication",
        "description": "Sign-in, token refresh, sign-out, your profile and signed-in devices.",
    },
    {"name": "Attendance", "description": "Courses, enrollment, sessions and eligibility."},
    {"name": "Violations", "description": "Computer-vision policy events and their review."},
    {
        "name": "Users",
        "description": "Accounts and roles. Only owners can manage administrator accounts.",
    },
    {"name": "Audit", "description": "Who signed in and who changed which account, when."},
    {
        "name": "Cameras",
        "description": "Campus cameras: monitoring staff can view, administrators manage.",
    },
    {
        "name": "Policy",
        "description": "The site's detection rules: administrators edit, monitoring staff view.",
    },
    {"name": "Live video", "description": "Annotated camera stream and live alerts."},
    {"name": "Media", "description": "Evidence snapshots, close-ups and clips (authenticated)."},
]


def _start_cameras(application: FastAPI, settings: Settings) -> None:
    """Open every enabled camera; on a fresh install, register the configured one."""
    # Imported lazily so the API can start without the CV stack in tests.
    from app.cv.manager import CameraConfig, CameraManager
    from app.cv.policy import PolicyConfig
    from app.services.cameras import bootstrap_camera, list_cameras
    from app.services.policy import load_policy

    session_factory = application.state.session_factory
    manager = CameraManager(settings, session_factory, enabled=settings.camera_enabled)
    application.state.cameras = manager
    try:
        with session_factory() as db:
            manager.policy = PolicyConfig.of(load_policy(db, settings))
            if settings.camera_enabled and bootstrap_camera(db, settings) is not None:
                logger.info(
                    "Registered camera %r from UNISHIELD_CAMERA_* settings", settings.camera_id
                )
            configs = [CameraConfig.of(camera) for camera in list_cameras(db)]
    except SQLAlchemyError:
        logger.exception("Cameras not started: the camera registry is unavailable")
        return
    if not settings.camera_enabled:
        logger.info("Cameras disabled (UNISHIELD_CAMERA_ENABLED=false)")
        return
    manager.sync(configs)
    logger.info("%d of %d cameras enabled", sum(c.enabled for c in configs), len(configs))


def _start_retention(application: FastAPI, settings: Settings) -> None:
    """Delete evidence older than the retention policy allows, in the background."""
    from app.cv.policy import PolicyConfig
    from app.services.evidence import EvidenceJanitor
    from app.services.policy import load_policy

    janitor = EvidenceJanitor(
        settings,
        application.state.session_factory,
        lambda db: PolicyConfig.of(load_policy(db, settings)),
    )
    application.state.evidence = janitor
    janitor.start()


def _prepare_database(application: FastAPI, settings: Settings) -> None:
    engine = application.state.engine
    if settings.database_auto_migrate:
        result = upgrade_database(engine, backup=settings.database_backup_on_migrate)
        if result.changed:
            logger.info("Database schema upgraded to %s", result.current_revision)
        return
    current, head = current_revision(engine), head_revision()
    if current != head:
        logger.warning(
            "Database schema is at %s but the code expects %s; run: python -m app.db upgrade",
            current,
            head,
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        logger.info("Starting %s v%s (%s)", settings.app_name, __version__, settings.environment)
        _prepare_database(application, settings)
        settings.violations_dir.mkdir(parents=True, exist_ok=True)
        _start_cameras(application, settings)
        _start_retention(application, settings)
        try:
            yield
        finally:
            cameras = getattr(application.state, "cameras", None)
            if cameras is not None:
                cameras.stop_all()
            janitor = getattr(application.state, "evidence", None)
            if janitor is not None:
                janitor.stop()
            application.state.engine.dispose()
            logger.info("Shutdown complete")

    application = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        license_info={"name": "AGPL-3.0", "url": "https://www.gnu.org/licenses/agpl-3.0.html"},
        debug=settings.debug,
        lifespan=lifespan,
    )

    engine = build_engine(settings.database_url)
    application.state.settings = settings
    application.state.engine = engine
    application.state.session_factory = build_session_factory(engine)
    application.state.cameras = None
    application.state.tokens = TokenService.from_settings(settings)
    application.state.login_limiter = FailureLimiter(
        settings.login_max_attempts, settings.login_window_seconds
    )

    # Middleware added last runs first: CORS stays outermost so that every response,
    # including errors produced by the request-context middleware, carries CORS headers.
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    register_exception_handlers(application)

    application.include_router(api_router)
    return application


app = create_app()
