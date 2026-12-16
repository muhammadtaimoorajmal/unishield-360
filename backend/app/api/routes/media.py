"""Evidence images, clips and other stored media, served only to monitoring staff.

Media used to be a public ``/static`` mount, which exposed every evidence snapshot to
anyone who could guess a filename. Files are now served through this route, which
requires a signed-in admin or security officer. Browsers send the session cookie with
``<img>`` and ``<video>`` requests, so the web app can still embed them directly. Clips
are served with HTTP range support, so the player can seek.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse

from app.api.deps import MONITORING, require_roles
from app.models import User
from app.services.evidence import resolve_media_path

router = APIRouter(prefix="/api/v1/media", tags=["Media"])

MonitoringUser = Annotated[User, Depends(require_roles(*MONITORING))]

#: What each servable file type is sent as; anything else is never served.
MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".webm": "video/webm",
}
ALLOWED_SUFFIXES = frozenset(MEDIA_TYPES)

__all__ = ["ALLOWED_SUFFIXES", "resolve_media_path", "router"]


@router.get(
    "/{file_path:path}",
    summary="Download an evidence image or clip",
    response_class=FileResponse,
    responses={404: {"description": "No such file"}},
)
def get_media(file_path: str, request: Request, _: MonitoringUser) -> FileResponse:
    media_dir: Path = request.app.state.settings.media_dir
    path = resolve_media_path(media_dir, file_path)
    if path is None or path.suffix.lower() not in ALLOWED_SUFFIXES or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES[path.suffix.lower()],
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )
