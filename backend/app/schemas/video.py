from __future__ import annotations

from pydantic import BaseModel, Field


class LiveVideoStatus(BaseModel):
    """Live performance of the camera pipeline, for the monitoring page."""

    enabled: bool = Field(description="Whether the camera pipeline is configured to run")
    running: bool = False
    camera_id: str | None = None
    camera_connected: bool = False
    model_loaded: bool = False
    engine: str | None = Field(
        default=None, description="Inference engine and device, e.g. 'onnxruntime · CPU'"
    )
    fps: float = Field(default=0.0, description="Annotated frames published per second")
    capture_fps: float = Field(default=0.0, description="Frames delivered by the camera")
    inference_ms: float = Field(default=0.0, description="Detector time per frame")
    latency_ms: float = Field(
        default=0.0, description="Camera frame to annotated frame on the stream"
    )
    frames_processed: int = 0
    frames_dropped: int = Field(
        default=0, description="Camera frames skipped because a newer one was ready"
    )
    error: str | None = None
