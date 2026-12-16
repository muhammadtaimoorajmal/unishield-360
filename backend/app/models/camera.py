from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, CheckConstraint, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.db.types import UTCDateTime


class Camera(Base):
    """A video source watched by the platform: a webcam, an IP camera or a video file.

    ``key`` is the short, stable name stored on every event the camera raises
    (``violations.camera_id``), so renaming a camera never rewrites history and an
    event keeps naming its camera after the camera is deleted.
    """

    __tablename__ = "cameras"
    __table_args__ = (
        CheckConstraint("hfov_deg >= 10 AND hfov_deg <= 170", name="hfov_range"),
        CheckConstraint("length(key) >= 1", name="key_not_empty"),
        CheckConstraint(
            "mixing_distance_m >= 0.5 AND mixing_distance_m <= 50", name="mixing_distance_range"
        ),
        CheckConstraint("distance_scale >= 0.25 AND distance_scale <= 4", name="scale_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    location: Mapped[str | None] = mapped_column(String(120))
    #: Webcam index ("0"), stream URL (``rtsp://…``) or video file path. May contain
    #: stream credentials: the API only ever returns it with the password masked.
    source: Mapped[str] = mapped_column(String(1024))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    #: Flip the picture horizontally (a webcam facing the viewer).
    mirror: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Horizontal field of view of the lens, in degrees: the scale of distances.
    hfov_deg: Mapped[float] = mapped_column(Float, default=70.0)
    #: The camera's own rules (the server-wide switches still turn a rule off everywhere).
    mixing_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    uniform_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    #: A man and a woman closer than this, in metres, are a gender-mixing event.
    mixing_distance_m: Mapped[float] = mapped_column(Float, default=5.0)
    #: Site calibration: every distance this camera estimates is multiplied by it.
    distance_scale: Mapped[float] = mapped_column(Float, default=1.0)
    #: Watch and ignore zones (:mod:`app.cv.zones`): ``[{"name", "kind", "points"}]``.
    zones: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
