"""Measure detection speed on this machine.

Times every stage of :meth:`app.cv.detector.PersonDetector.detect` (letterbox,
network, decoding and NMS) over real frames from a video or image folder, or over
synthetic frames when none are given. Synthetic frames are fine for speed: the
network does the same work whatever the picture shows; only NMS varies slightly
with the number of people.

:func:`engine_options` lists every inference engine and device that works here, so
``benchmark --compare`` can measure them side by side.
"""

from __future__ import annotations

import os
import platform
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.cv.detector import PersonDetector
from app.cv.inference import ORT_PROVIDERS, openvino_devices, ort_available
from unishield_ml.dataset import IMAGE_SUFFIXES, list_images


@dataclass(slots=True)
class StageStats:
    mean: float
    p50: float
    p95: float

    @classmethod
    def of(cls, values: list[float]) -> StageStats:
        array = np.array(values)
        return cls(
            float(array.mean()), float(np.percentile(array, 50)), float(np.percentile(array, 95))
        )


@dataclass(slots=True)
class BenchmarkResult:
    model: str
    frame_size: tuple[int, int]
    runs: int
    source: str
    preprocess: StageStats
    inference: StageStats
    postprocess: StageStats
    total: StageStats
    wall_fps: float
    opencv: str
    threads: int
    machine: str
    cpu: str
    engine: str = ""

    @property
    def model_fps(self) -> float:
        return 1000.0 / self.total.mean if self.total.mean else 0.0

    def to_dict(self) -> dict:
        def stage(s: StageStats) -> dict:
            return {
                "mean_ms": round(s.mean, 2),
                "p50_ms": round(s.p50, 2),
                "p95_ms": round(s.p95, 2),
            }

        return {
            "model": self.model,
            "frame_size": list(self.frame_size),
            "runs": self.runs,
            "source": self.source,
            "stages": {
                "preprocess": stage(self.preprocess),
                "inference": stage(self.inference),
                "postprocess": stage(self.postprocess),
                "total": stage(self.total),
            },
            "detector_fps": round(self.model_fps, 1),
            "wall_fps": round(self.wall_fps, 1),
            "engine": self.engine,
            "opencv": self.opencv,
            "threads": self.threads,
            "machine": self.machine,
            "cpu": self.cpu,
        }


def _frames(source: Path | None, size: tuple[int, int], limit: int) -> tuple[list[np.ndarray], str]:
    if source is None:
        rng = np.random.default_rng(0)
        frames = []
        for _ in range(8):
            frame = rng.integers(0, 256, (size[1], size[0], 3), dtype=np.uint8)
            frame = cv2.GaussianBlur(frame, (0, 0), 3)  # camera-like, not pure noise
            frames.append(frame)
        return frames, "synthetic"
    if source.is_dir() or source.suffix.lower() in IMAGE_SUFFIXES:
        paths = list_images(source) if source.is_dir() else [source]
        frames = [f for f in (cv2.imread(str(p)) for p in paths[:limit]) if f is not None]
    else:
        capture = cv2.VideoCapture(str(source))
        frames = []
        while len(frames) < limit:
            ok, frame = capture.read()
            if not ok:
                break
            frames.append(frame)
        capture.release()
    if not frames:
        raise ValueError(f"no frames could be read from {source}")
    return [cv2.resize(f, size) for f in frames], str(source)


def cpu_name() -> str:
    """The processor's marketing name where the OS provides it, e.g. ``13th Gen Intel Core i5``."""
    try:
        if sys.platform == "win32":
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            )
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.exists():
            for line in cpuinfo.read_text(errors="replace").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", "") or platform.machine()


def engine_options() -> list[tuple[str, str]]:
    """Every (engine, device) pair that can run on this machine, CPU baselines first."""
    options = [("opencv", "cpu")]
    if ort_available():
        options.append(("onnxruntime", "cpu"))
        import onnxruntime as ort

        available = set(ort.get_available_providers())
        options.extend(
            ("onnxruntime", device)
            for device, provider in ORT_PROVIDERS.items()
            if device != "cpu" and provider in available
        )
    devices = {d.split(".")[0] for d in openvino_devices()}
    options.extend(("openvino", d.lower()) for d in ("CPU", "GPU", "NPU") if d in devices)
    return options


def run_benchmark(
    model_path: Path,
    source: Path | None = None,
    runs: int = 100,
    warmup: int = 10,
    frame_size: tuple[int, int] = (640, 480),
    conf_threshold: float = 0.4,
    *,
    engine: str = "auto",
    device: str = "auto",
    threads: int = 0,
    precision: str = "auto",
) -> BenchmarkResult:
    detector = PersonDetector(
        model_path,
        confidence_threshold=conf_threshold,
        engine=engine,
        device=device,
        threads=threads,
        precision=precision,
    )
    if not detector.loaded:
        raise RuntimeError(f"could not load the model {model_path}")
    frames, label = _frames(source, frame_size, runs)

    for i in range(warmup):
        detector.detect(frames[i % len(frames)])

    pre, inf, post, total = [], [], [], []
    started = time.perf_counter()
    for i in range(runs):
        detector.detect(frames[i % len(frames)])
        t = detector.timings
        pre.append(t.preprocess_ms)
        inf.append(t.inference_ms)
        post.append(t.postprocess_ms)
        total.append(t.total_ms)
    elapsed = time.perf_counter() - started

    return BenchmarkResult(
        model=model_path.name,
        frame_size=frame_size,
        runs=runs,
        source=label,
        preprocess=StageStats.of(pre),
        inference=StageStats.of(inf),
        postprocess=StageStats.of(post),
        total=StageStats.of(total),
        wall_fps=runs / elapsed if elapsed else 0.0,
        opencv=cv2.__version__,
        threads=cv2.getNumThreads(),
        machine=platform.platform(),
        cpu=cpu_name(),
        engine=detector.engine_label,
    )
