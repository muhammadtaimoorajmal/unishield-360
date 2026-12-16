"""Scenario evaluation: run the full pipeline over recorded clips and check outcomes.

Each clip is a scenario with expected outcomes, written in a TOML manifest::

    [clips."gate/couple-walking.mp4"]
    mixing = true              # a man and a woman together: a gender-mixing event
    uniform_violation = true   # the man is not in uniform
    note = "man in a jacket, woman in a coat"

    [clips."gate/man-in-uniform.mp4"]
    mixing = false
    uniform_violation = false

A key left out is not scored. The tool plays every clip through the same pipeline
the cameras use (detector, tracker, recogniser, policy rules) at a fixed frame rate,
in video time, and reports for each clip who was seen and which events were raised,
then whether that matches the manifest. Results are deterministic: recognition runs
in step with the frames rather than on a background thread.

Clips of real people stay on the machine: nothing is uploaded, and snapshots are
written only when ``--snapshots`` names a folder.
"""

from __future__ import annotations

import json
import time
import tomllib
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import cv2

from app import __version__
from app.core.config import Settings
from app.cv.pipeline import VIDEO_FILE_SUFFIXES

#: Tracks seen in fewer processed frames than this are left out of the summary.
MIN_TRACK_FRAMES = 3


def plain_caption(caption: str) -> str:
    """``Man · no uniform`` → ``man (no uniform)`` (ASCII, for any console)."""
    name, _, detail = caption.lower().partition(" · ")
    return f"{name} ({detail})" if detail else name


@dataclass
class Expectation:
    mixing: bool | None = None
    uniform_violation: bool | None = None
    note: str = ""


@dataclass
class ClipResult:
    clip: str
    frames: int
    seconds: float
    people: list[str]
    mixing_events: int
    uniform_events: int
    details: list[str]
    ms_per_frame: float
    expected: Expectation = field(default_factory=Expectation)

    @property
    def mixing(self) -> bool:
        return self.mixing_events > 0

    @property
    def uniform_violation(self) -> bool:
        return self.uniform_events > 0

    def checks(self) -> dict[str, bool]:
        """Scored outcomes: name -> whether the clip met the expectation."""
        result: dict[str, bool] = {}
        if self.expected.mixing is not None:
            result["mixing"] = self.mixing == self.expected.mixing
        if self.expected.uniform_violation is not None:
            result["uniform_violation"] = self.uniform_violation == self.expected.uniform_violation
        return result

    @property
    def passed(self) -> bool | None:
        checks = self.checks()
        return all(checks.values()) if checks else None


def find_clips(folder: Path) -> list[Path]:
    return sorted(
        p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_FILE_SUFFIXES
    )


def clip_key(folder: Path, clip: Path) -> str:
    return clip.relative_to(folder).as_posix()


def load_manifest(path: Path) -> dict[str, Expectation]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    clips = data.get("clips", {})
    if not isinstance(clips, dict):
        raise ValueError("the manifest needs a [clips] table")
    manifest: dict[str, Expectation] = {}
    for key, values in clips.items():
        unknown = set(values) - {"mixing", "uniform_violation", "note"}
        if unknown:
            raise ValueError(f"{key}: unknown field(s) {', '.join(sorted(unknown))}")
        for name in ("mixing", "uniform_violation"):
            if name in values and not isinstance(values[name], bool):
                raise ValueError(f"{key}: {name} must be true or false")
        manifest[key] = Expectation(
            mixing=values.get("mixing"),
            uniform_violation=values.get("uniform_violation"),
            note=str(values.get("note", "")),
        )
    return manifest


def manifest_template(folder: Path) -> str:
    lines = [
        "# UniShield 360 scenario manifest. For each clip, set what should happen:",
        "#   mixing = true             a man and a woman within the mixing distance",
        "#   uniform_violation = true  a man not in uniform",
        "# Leave a key out (or commented) to not score it.",
        "",
    ]
    for clip in find_clips(folder):
        lines += [
            f'[clips."{clip_key(folder, clip)}"]',
            "# mixing = false",
            "# uniform_violation = false",
            'note = ""',
            "",
        ]
    return "\n".join(lines)


def run_clip(
    path: Path,
    settings: Settings,
    detector: Any,
    recognizer: Any,
    *,
    fps: float = 10.0,
    snapshots: Path | None = None,
    key: str = "",
) -> ClipResult:
    from app.cv.factory import build_pipeline

    pipeline = build_pipeline(
        settings, None, detector=detector, recognizer=recognizer, source=str(path), mirror=False
    )
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise OSError(f"cannot open {path}")
    native_fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, round(native_fps / fps))

    index = processed = 0
    seen: Counter[int] = Counter()
    captions: dict[int, str] = {}
    events: Counter[str] = Counter()
    details: list[str] = []
    busy = 0.0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            index += 1
            if (index - 1) % step:
                continue
            started = time.perf_counter()
            _, raised = pipeline.process_frame(frame, now=(index - 1) / native_fps)
            busy += time.perf_counter() - started
            processed += 1
            for track in pipeline.tracker.tracks:
                if track.confirmed and track.lost_frames == 0:
                    seen[track.track_id] += 1
                    captions[track.track_id] = pipeline._describe(track.track_id)[0]
            for event in raised:
                events[event.type.value] += 1
                details.append(event.details)
                if snapshots is not None:
                    snapshots.mkdir(parents=True, exist_ok=True)
                    name = f"{Path(key or path.name).stem}_{event.type.value}_{processed:04d}.jpg"
                    cv2.imwrite(str(snapshots / name), event.frame)
    finally:
        capture.release()

    people = [
        plain_caption(captions[t])
        for t, count in sorted(seen.items())
        if count >= MIN_TRACK_FRAMES and t in captions
    ]
    return ClipResult(
        clip=key or path.name,
        frames=processed,
        seconds=round(index / native_fps, 1),
        people=people,
        mixing_events=events["proximity"],
        uniform_events=events["uniform"],
        details=details,
        ms_per_frame=round(busy / max(processed, 1) * 1000, 1),
    )


def _mark(value: bool, expected: bool | None) -> str:
    text = "yes" if value else "no"
    if expected is None:
        return text
    return f"{text} ok" if value == expected else f"{text} WRONG"


def format_table(results: list[ClipResult]) -> str:
    rows = [("clip", "people", "mixing", "uniform viol.", "result")]
    for r in results:
        passed = r.passed
        rows.append(
            (
                r.clip if len(r.clip) <= 36 else "..." + r.clip[-33:],
                ", ".join(r.people) or "-",
                _mark(r.mixing, r.expected.mixing),
                _mark(r.uniform_violation, r.expected.uniform_violation),
                "-" if passed is None else ("PASS" if passed else "FAIL"),
            )
        )
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return "\n".join(
        "  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)) for row in rows
    )


def summary(results: list[ClipResult]) -> dict[str, Any]:
    scored = [r for r in results if r.passed is not None]
    checks = [ok for r in results for ok in r.checks().values()]
    return {
        "clips": len(results),
        "scored_clips": len(scored),
        "passed_clips": sum(1 for r in scored if r.passed),
        "checks": len(checks),
        "passed_checks": sum(checks),
    }


def write_report(path: Path, results: list[ClipResult], settings: Settings, engines: dict) -> None:
    report = {
        "version": __version__,
        "configuration": {
            "detector": settings.detector,
            "person_model": settings.person_model,
            "uniform": {"top": settings.uniform_top, "bottoms": settings.uniform_bottoms},
            "uniform_threshold": settings.uniform_threshold,
            "mixing_distance_m": settings.mixing_distance_m,
            "mixing_min_seconds": settings.mixing_min_seconds,
            "camera_hfov_deg": settings.camera_hfov_deg,
            **engines,
        },
        "summary": summary(results),
        "clips": [
            {
                **asdict(r),
                "mixing": r.mixing,
                "uniform_violation": r.uniform_violation,
                "passed": r.passed,
            }
            for r in results
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
