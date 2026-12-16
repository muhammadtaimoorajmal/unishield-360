"""Camera registry rules: keys and the first-start camera.

Source kinds and password masking live in :mod:`app.cv.sources` and are re-exported here.
"""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.cv.sources import (
    MASK,
    STREAM_SCHEMES,
    SourceKind,
    has_masked_password,
    mask_source,
    source_kind,
    unmask_source,
)
from app.models.camera import Camera

__all__ = [
    "KEY_PATTERN",
    "MASK",
    "STREAM_SCHEMES",
    "SourceKind",
    "bootstrap_camera",
    "has_masked_password",
    "list_cameras",
    "mask_source",
    "slugify",
    "source_kind",
    "unmask_source",
]

KEY_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")


def slugify(text: str) -> str:
    """A camera key from its name: ``Main gate (north)`` becomes ``main-gate-north``."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:64].strip("-") or "camera"


def list_cameras(db: Session) -> list[Camera]:
    return list(db.scalars(select(Camera).order_by(Camera.id)))


def default_mixing_distance(settings: Settings) -> float:
    """The mixing distance of a new camera: ``UNISHIELD_MIXING_DISTANCE_M``, within the
    range a camera accepts (0.5–50 m)."""
    return min(50.0, max(0.5, settings.mixing_distance_m))


def bootstrap_camera(db: Session, settings: Settings) -> Camera | None:
    """Register the camera from ``UNISHIELD_CAMERA_*`` when none is registered yet.

    Keeps a fresh install working out of the box (the laptop webcam by default) and
    carries the old single-camera settings over. An empty source registers nothing
    (containers, where cameras are added on the monitoring page). Returns the new
    camera, if any.
    """
    if not settings.camera_source.strip() or db.scalar(select(Camera.id).limit(1)) is not None:
        return None
    key = slugify(settings.camera_id)
    camera = Camera(
        key=key,
        name=settings.camera_id.replace("-", " ").replace("_", " ").strip().title() or "Camera",
        source=settings.camera_source,
        mirror=settings.camera_mirror,
        hfov_deg=settings.camera_hfov_deg,
        mixing_distance_m=default_mixing_distance(settings),
        enabled=True,
    )
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return camera
