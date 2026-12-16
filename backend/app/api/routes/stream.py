"""Live video stream and the real-time alerts socket."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from app.api.deps import MONITORING, authenticate_websocket, require_roles
from app.cv.pipeline import MJPEG_BOUNDARY
from app.models import User
from app.schemas import LiveVideoStatus

router = APIRouter(tags=["Live video"])
logger = logging.getLogger(__name__)

MonitoringUser = Annotated[User, Depends(require_roles(*MONITORING))]

#: WebSocket close code for a failed or missing authentication (4000-4999: app-defined).
WS_UNAUTHORIZED = 4401


@router.get(
    "/api/v1/video_feed",
    summary="Annotated live camera stream (MJPEG)",
    response_class=StreamingResponse,
    responses={503: {"description": "Camera pipeline disabled or not running"}},
)
def video_feed(request: Request, _: MonitoringUser) -> StreamingResponse:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None or not pipeline.running:
        raise HTTPException(status_code=503, detail="Camera pipeline is not running")
    return StreamingResponse(
        pipeline.mjpeg_stream(),
        media_type=f"multipart/x-mixed-replace; boundary={MJPEG_BOUNDARY}",
        headers={"Cache-Control": "no-cache, no-store"},
    )


@router.get(
    "/api/v1/video_feed/status",
    summary="Live video performance: frame rate, latency, inference time and engine",
    response_model=LiveVideoStatus,
)
def video_status(request: Request, _: MonitoringUser) -> LiveVideoStatus:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        return LiveVideoStatus(enabled=False)
    status = pipeline.status
    return LiveVideoStatus(
        enabled=True,
        running=pipeline.running,
        camera_id=pipeline.camera_id,
        camera_connected=status.camera_connected,
        model_loaded=status.model_loaded,
        engine=status.engine or None,
        fps=round(status.fps, 1),
        capture_fps=round(status.capture_fps, 1),
        inference_ms=round(status.inference_ms, 1),
        latency_ms=round(status.latency_ms, 1),
        frames_processed=status.frames_processed,
        frames_dropped=status.frames_dropped,
        detector=pipeline.detector_name,
        recognizer=status.recognizer or None,
        recognition=pipeline.recognition_mode,
        recognition_ms=round(status.recognition_ms, 1),
        people=status.people,
        error=status.last_error,
    )


@router.websocket("/ws/live-alerts")
async def live_alerts(websocket: WebSocket) -> None:
    """Placeholder socket (echo). Real-time event push is implemented in Module 16.

    Only admins and security officers may connect; others are closed with code 4401.
    """
    session_factory = websocket.app.state.session_factory
    with session_factory() as db:
        user = authenticate_websocket(websocket, db, MONITORING)
    # Accept first so that the client actually receives the 4401 close code.
    await websocket.accept()
    if user is None:
        await websocket.close(code=WS_UNAUTHORIZED, reason="Not authenticated")
        return
    try:
        while True:
            data = await websocket.receive_text()
            await websocket.send_text(f"Message text was: {data}")
    except WebSocketDisconnect:
        logger.debug("Live-alerts client disconnected")
