"""Evidence images and other stored media, served only to monitoring staff.

Media used to be a public ``/static`` mount, which exposed every evidence snapshot to
anyone who could guess a filename. Files are now served through this route, which
requires a signed-in admin or security officer. Browsers send the session cookie with
``<img>`` requests, so the web app can still embed images directly.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse

from app.api.deps import MONITORING, require_roles
from app.models import User

router = APIRouter(prefix="/api/v1/media", tags=["Media"])

MonitoringUser = Annotated[User, Depends(require_roles(*MONITORING))]

ALLOWED_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp"})


def resolve_media_path(media_dir: Path, file_path: str) -> Path | None:
    """The file inside ``media_dir`` named by ``file_path``, or None if it escapes it."""
    root = media_dir.resolve()
    try:
        candidate = (root / file_path).resolve()
    except (OSError, ValueError):
        return None
    if not candidate.is_relative_to(root) or candidate == root:
        return None
    return candidate


@router.get(
    "/{file_path:path}",
    summary="Download an evidence image",
    response_class=FileResponse,
    responses={404: {"description": "No such file"}},
)
def get_media(file_path: str, request: Request, _: MonitoringUser) -> FileResponse:
    media_dir: Path = request.app.state.settings.media_dir
    path = resolve_media_path(media_dir, file_path)
    if path is None or path.suffix.lower() not in ALLOWED_SUFFIXES or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})
