"""Live video stream and the real-time alerts socket."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from app.cv.pipeline import MJPEG_BOUNDARY

router = APIRouter(tags=["Live video"])
logger = logging.getLogger(__name__)


@router.get(
    "/api/v1/video_feed",
    summary="Annotated live camera stream (MJPEG)",
    response_class=StreamingResponse,
    responses={503: {"description": "Camera pipeline disabled or not running"}},
)
def video_feed(request: Request) -> StreamingResponse:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None or not pipeline.running:
        raise HTTPException(status_code=503, detail="Camera pipeline is not running")
    return StreamingResponse(
        pipeline.mjpeg_stream(),
        media_type=f"multipart/x-mixed-replace; boundary={MJPEG_BOUNDARY}",
        headers={"Cache-Control": "no-cache, no-store"},
    )


@router.websocket("/ws/live-alerts")
async def live_alerts(websocket: WebSocket) -> None:
    """Placeholder socket (echo). Real-time event push is implemented in Module 21."""
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            await websocket.send_text(f"Message text was: {data}")
    except WebSocketDisconnect:
        logger.debug("Live-alerts client disconnected")
