"""Build the detector, recogniser and pipeline from settings.

Shared by the API (live cameras) and the scenario tool (recorded clips), so both run
exactly the same configuration.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.cv.catalog import PERSON_MODELS, SIGLIP_VISION_FP16, SIGLIP_VISION_INT8
from app.cv.recognition import (
    AttributeRecognizer,
    RecognitionError,
    UniformPolicy,
    build_recognizer,
)

logger = logging.getLogger(__name__)


def uniform_policy(settings: Settings) -> UniformPolicy:
    return UniformPolicy(
        top=settings.uniform_top,
        bottoms=tuple(settings.uniform_bottoms),
        threshold=settings.uniform_threshold,
    )


def required_model_files(settings: Settings) -> list[list[Path]]:
    """Model files the configuration needs; each inner list needs one of its files."""
    if settings.detector == "custom":
        return [[settings.model_path]]
    needed = [[settings.models_dir / PERSON_MODELS[settings.person_model].path]]
    if settings.recognition_enabled:
        needed.append(
            [settings.models_dir / SIGLIP_VISION_FP16, settings.models_dir / SIGLIP_VISION_INT8]
        )
    return needed


def missing_model_files(settings: Settings) -> list[Path]:
    return [
        group[0] for group in required_model_files(settings) if not any(p.exists() for p in group)
    ]


def build_detector(settings: Settings) -> Any:
    """The configured detector (it may be unloaded if its model is missing)."""
    if settings.detector == "custom":
        from app.cv.detector import PersonDetector

        return PersonDetector(
            settings.model_path,
            confidence_threshold=settings.detection_confidence,
            nms_iou_threshold=settings.detection_nms_iou,
            engine=settings.inference_engine,
            device=settings.inference_device,
            threads=settings.inference_threads,
            precision=settings.inference_precision,
        )

    from app.cv.person_detector import YoloxPersonDetector

    spec = PERSON_MODELS[settings.person_model]
    return YoloxPersonDetector(
        settings.models_dir / spec.path,
        input_size=spec.input_size,
        title=spec.title,
        confidence=settings.person_confidence,
        engine=settings.inference_engine,
        device=settings.inference_device,
        threads=settings.inference_threads,
        precision=settings.inference_precision,
    )


def build_recognizer_or_none(
    settings: Settings, policy: UniformPolicy | None = None
) -> AttributeRecognizer | None:
    """The person recogniser, or ``None`` when disabled or unavailable (logged).

    ``policy`` is the uniform to judge (the site's saved policy); the settings' uniform
    otherwise. If the saved wording cannot be encoded here (the text encoder was removed
    since), the settings' uniform is used and the problem logged.
    """
    if settings.detector == "custom" or not settings.recognition_enabled:
        return None
    wanted = policy or uniform_policy(settings)
    try:
        return build_recognizer(
            settings.models_dir,
            device=settings.recognition_device,
            threads=settings.inference_threads,
            policy=wanted,
        )
    except RecognitionError as exc:
        fallback = uniform_policy(settings)
        if policy is not None and policy != fallback and "text embedding" in str(exc):
            logger.error("Uniform wording unavailable, using the built-in one: %s", exc)
            return build_recognizer_or_none(settings)
        logger.error("Person recognition is off: %s", exc)
        return None


def build_pipeline(
    settings: Settings,
    session_factory: Callable[[], Session] | None,
    *,
    detector: Any | None = None,
    recognizer: AttributeRecognizer | None = None,
    source: int | str | None = None,
    mirror: bool | None = None,
) -> Any:
    from app.cv.pipeline import VideoPipeline

    detector = detector if detector is not None else build_detector(settings)
    custom = settings.detector == "custom"
    return VideoPipeline(
        camera_id=settings.camera_id,
        source=settings.camera_source_value if source is None else source,
        detector=detector,
        session_factory=session_factory,
        snapshot_dir=settings.violations_dir,
        frame_size=(settings.frame_width, settings.frame_height),
        mirror=settings.camera_mirror if mirror is None else mirror,
        recognizer=recognizer,
        uniform_enabled=settings.uniform_enabled,
        mixing_enabled=settings.mixing_enabled,
        mixing_distance_m=settings.mixing_distance_m,
        mixing_min_seconds=settings.mixing_min_seconds,
        camera_hfov_deg=settings.camera_hfov_deg,
        person_height_m=settings.person_height_m,
        track_threshold=settings.detection_confidence if custom else settings.person_confidence,
        recognitions_per_frame=settings.recognitions_per_frame,
        cooldown_seconds=settings.violation_cooldown_seconds,
        reconnect_seconds=settings.camera_reconnect_seconds,
        head_expansion=settings.detection_head_expansion,
        jpeg_quality=settings.stream_jpeg_quality,
        clips_enabled=settings.evidence_clips,
        clip_pre_seconds=settings.clip_pre_seconds,
        clip_post_seconds=settings.clip_post_seconds,
        merge_seconds=settings.event_merge_minutes * 60.0,
        min_free_bytes=settings.evidence_min_free_mb * 1024**2,
    )
