"""Inference engines: the runtimes that execute the ONNX models.

The caller (a detector or the recogniser) prepares an input blob and decodes the raw
output; an engine only runs the network. Three engines are supported:

``onnxruntime`` (default)
    ONNX Runtime with full graph optimisation. Uses CUDA, DirectML or CoreML when
    the installed ONNX Runtime build provides them, and the CPU otherwise. About
    twice as fast as OpenCV on a laptop CPU.
``openvino`` (optional, ``pip install -e ".[openvino]"``)
    Intel OpenVINO. Runs the model on an Intel integrated or discrete GPU, or an NPU,
    which makes it the fastest option on Intel laptops and mini PCs (about 14 ms per
    frame on Iris Xe graphics, against 71 ms with OpenCV).
``opencv``
    OpenCV DNN on the CPU. Always available; the fallback of last resort.

:func:`create_engine` picks the best engine that works on this machine (``auto``),
or the one that is configured. A configured engine that cannot start falls back to
the automatic choice with a warning, so a misconfiguration never turns detection off.
"""

from __future__ import annotations

import importlib.util
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Literal

import cv2
import numpy as np

logger = logging.getLogger(__name__)

EngineName = Literal["auto", "onnxruntime", "openvino", "opencv"]
ENGINE_NAMES: tuple[str, ...] = ("auto", "onnxruntime", "openvino", "opencv")
#: Devices that may be requested. ``auto`` lets each engine choose its fastest device.
DEVICE_NAMES: tuple[str, ...] = ("auto", "cpu", "gpu", "npu", "cuda", "directml", "coreml")
PRECISIONS: tuple[str, ...] = ("auto", "f32", "f16")

# ONNX Runtime execution providers in order of preference, keyed by device name.
ORT_PROVIDERS: dict[str, str] = {
    "cuda": "CUDAExecutionProvider",
    "directml": "DmlExecutionProvider",
    "coreml": "CoreMLExecutionProvider",
    "cpu": "CPUExecutionProvider",
}
ORT_ACCELERATORS = ("cuda", "directml", "coreml")


class EngineError(RuntimeError):
    """An engine could not be created on this machine."""


class InferenceEngine(ABC):
    """Runs a model on an ``(N, 3, H, W)`` float32 blob and returns one output.

    The output is the model's first, unless the engine was created with ``output``
    naming another (SigLIP's image embedding, for example, is its second output).
    """

    #: Engine name, one of :data:`ENGINE_NAMES` (never ``auto``).
    name: str = ""
    #: Device the model runs on, e.g. ``CPU`` or ``GPU (Intel(R) Iris(R) Xe Graphics)``.
    device: str = "CPU"
    #: Whether the model runs on an accelerator rather than the CPU.
    accelerated: bool = False

    @abstractmethod
    def run(self, blob: np.ndarray) -> np.ndarray:
        """Execute the network on a float32 NCHW blob prepared for this model."""

    @property
    def label(self) -> str:
        """Short description for logs, health checks and the monitoring page."""
        return f"{self.name} · {self.device}"

    def close(self) -> None:  # noqa: B027 - optional hook; most engines free on GC
        """Release native resources."""


# --------------------------------------------------------------------------- OpenCV
class OpenCvEngine(InferenceEngine):
    name = "opencv"

    def __init__(self, model_path: Path, threads: int = 0, output: str | None = None) -> None:
        self._output = output
        try:
            self._net = cv2.dnn.readNetFromONNX(str(model_path))
        except cv2.error as exc:
            raise EngineError(f"OpenCV could not load the model: {exc}") from exc
        # The OpenCV backend on the CPU is the default; OpenCV 5 warns if it is set
        # explicitly ("targets are not supported by the new graph engine").
        if threads > 0:
            cv2.setNumThreads(threads)
        self.device = "CPU"

    def run(self, blob: np.ndarray) -> np.ndarray:
        self._net.setInput(blob)
        return self._net.forward(self._output) if self._output else self._net.forward()


# --------------------------------------------------------------------------- ONNX Runtime
def ort_available() -> bool:
    return importlib.util.find_spec("onnxruntime") is not None


class OnnxRuntimeEngine(InferenceEngine):
    name = "onnxruntime"

    def __init__(
        self,
        model_path: Path,
        device: str = "auto",
        threads: int = 0,
        output: str | None = None,
    ) -> None:
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover - a core dependency
            raise EngineError("ONNX Runtime is not installed") from exc

        available = set(ort.get_available_providers())
        provider = self._choose_provider(device, available)

        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.log_severity_level = 3  # errors only; ORT is chatty about fallbacks
        if threads > 0:
            options.intra_op_num_threads = threads
        if provider == ORT_PROVIDERS["directml"]:
            # DirectML requires these settings (ONNX Runtime documentation).
            options.enable_mem_pattern = False
            options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL

        providers = [provider]
        if provider != ORT_PROVIDERS["cpu"]:
            providers.append(ORT_PROVIDERS["cpu"])  # for any operator the GPU lacks
        try:
            self._session = ort.InferenceSession(
                str(model_path), sess_options=options, providers=providers
            )
        except Exception as exc:  # ORT raises its own exception types
            raise EngineError(f"ONNX Runtime could not load the model: {exc}") from exc

        active = self._session.get_providers()[0]
        if active != provider:
            raise EngineError(f"ONNX Runtime could not start {provider} (got {active})")
        model_input = self._session.get_inputs()[0]
        self._input_name = model_input.name
        self._input_dtype = np.float16 if model_input.type == "tensor(float16)" else np.float32
        names = [item.name for item in self._session.get_outputs()]
        if output is not None and output not in names:
            raise EngineError(f"the model has no output {output!r} (outputs: {names})")
        self._outputs = [output or names[0]]
        device_name = next(key for key, value in ORT_PROVIDERS.items() if value == provider)
        self.accelerated = device_name in ORT_ACCELERATORS
        self.device = {"cuda": "CUDA", "directml": "DirectML", "coreml": "CoreML"}.get(
            device_name, "CPU"
        )

    @staticmethod
    def _choose_provider(device: str, available: set[str]) -> str:
        if device == "auto":
            for name in (*ORT_ACCELERATORS, "cpu"):
                if ORT_PROVIDERS[name] in available:
                    return ORT_PROVIDERS[name]
            raise EngineError("ONNX Runtime has no usable execution provider")
        if device == "gpu":
            for name in ORT_ACCELERATORS:
                if ORT_PROVIDERS[name] in available:
                    return ORT_PROVIDERS[name]
            raise EngineError(
                "this ONNX Runtime build has no GPU provider; install onnxruntime-gpu "
                "(NVIDIA) or onnxruntime-directml (Windows)"
            )
        provider = ORT_PROVIDERS.get(device)
        if provider is None:
            raise EngineError(f"ONNX Runtime does not support the device {device!r}")
        if provider not in available:
            raise EngineError(f"{provider} is not available in this ONNX Runtime build")
        return provider

    def run(self, blob: np.ndarray) -> np.ndarray:
        if blob.dtype != self._input_dtype:
            blob = blob.astype(self._input_dtype)
        output = self._session.run(self._outputs, {self._input_name: blob})[0]
        return output if output.dtype == np.float32 else output.astype(np.float32)


# --------------------------------------------------------------------------- OpenVINO
def openvino_available() -> bool:
    return importlib.util.find_spec("openvino") is not None


def openvino_devices() -> list[str]:
    """Devices OpenVINO can use here, e.g. ``["CPU", "GPU"]``; empty without OpenVINO."""
    if not openvino_available():
        return []
    try:
        import openvino as ov

        return list(ov.Core().available_devices)
    except Exception:  # a broken driver must not break start-up
        logger.debug("OpenVINO could not list devices", exc_info=True)
        return []


class OpenVinoEngine(InferenceEngine):
    name = "openvino"

    def __init__(
        self,
        model_path: Path,
        device: str = "auto",
        threads: int = 0,
        precision: str = "auto",
        output: str | None = None,
    ) -> None:
        try:
            import openvino as ov
        except ImportError as exc:
            raise EngineError(
                'OpenVINO is not installed (pip install -e ".[openvino]" in backend/)'
            ) from exc

        core = ov.Core()
        available = list(core.available_devices)
        target = self._choose_device(device, available)
        config: dict[str, Any] = {"PERFORMANCE_HINT": "LATENCY"}
        if target != "CPU" and precision in ("auto", "f32"):
            # GPUs default to FP16, which moves boxes by a few pixels; FP32 matches the
            # trained model exactly and is still several times faster than the CPU.
            config["INFERENCE_PRECISION_HINT"] = "f32"
        elif precision == "f16":
            config["INFERENCE_PRECISION_HINT"] = "f16"
        if target == "CPU" and threads > 0:
            config["INFERENCE_NUM_THREADS"] = threads
        try:
            compiled = core.compile_model(str(model_path), target, config)
        except Exception as exc:
            raise EngineError(f"OpenVINO could not compile the model for {target}: {exc}") from exc

        self._request = compiled.create_infer_request()
        try:
            self._output = compiled.output(output) if output else compiled.outputs[0]
        except Exception as exc:
            raise EngineError(f"the model has no output {output!r}") from exc
        self.accelerated = target != "CPU"
        try:
            full_name = str(core.get_property(target, "FULL_DEVICE_NAME"))
        except Exception:
            full_name = ""
        for mark in ("(R)", "(TM)"):
            full_name = full_name.replace(mark, "")
        self.device = f"{target} ({full_name.strip()})" if full_name and target != "CPU" else target

    @staticmethod
    def _choose_device(device: str, available: list[str]) -> str:
        def first(prefix: str) -> str | None:
            return next((d for d in available if d.split(".")[0] == prefix), None)

        if device == "auto":
            return first("GPU") or first("NPU") or "CPU"
        if device in ("cpu", "gpu", "npu"):
            found = first(device.upper())
            if found is None:
                raise EngineError(f"OpenVINO found no {device.upper()} (devices: {available})")
            return found
        raise EngineError(f"OpenVINO does not support the device {device!r}")

    def run(self, blob: np.ndarray) -> np.ndarray:
        result = self._request.infer({0: blob})
        # The result shares memory with the request; copy before the next inference.
        return np.array(result[self._output], dtype=np.float32, copy=True)


# --------------------------------------------------------------------------- factory
def _build(
    name: str,
    model_path: Path,
    device: str,
    threads: int,
    precision: str,
    output: str | None = None,
) -> InferenceEngine:
    if name == "onnxruntime":
        return OnnxRuntimeEngine(model_path, device=device, threads=threads, output=output)
    if name == "openvino":
        return OpenVinoEngine(
            model_path, device=device, threads=threads, precision=precision, output=output
        )
    if name == "opencv":
        if device not in ("auto", "cpu"):
            raise EngineError("the OpenCV engine runs on the CPU only")
        return OpenCvEngine(model_path, threads=threads, output=output)
    raise EngineError(f"unknown inference engine {name!r}")


def _auto_candidates() -> list[tuple[str, str]]:
    """(engine, device) pairs to try, fastest first."""
    candidates: list[tuple[str, str]] = []
    accelerators = [d for d in openvino_devices() if d.split(".")[0] in ("GPU", "NPU")]
    if accelerators:
        candidates.append(("openvino", "auto"))
    if ort_available():
        candidates.append(("onnxruntime", "auto"))
    if openvino_available() and not accelerators:
        candidates.append(("openvino", "cpu"))
    candidates.append(("opencv", "auto"))
    return candidates


def create_engine(
    model_path: Path | str,
    engine: str = "auto",
    device: str = "auto",
    threads: int = 0,
    precision: str = "auto",
    output: str | None = None,
) -> InferenceEngine:
    """Create the configured engine, or the fastest one that works (``engine="auto"``).

    ``output`` names the model output to return (the first one by default).
    Raises :class:`EngineError` only when no engine at all can load the model.
    """
    model_path = Path(model_path)
    engine, device, precision = engine.lower(), device.lower(), precision.lower()
    if engine not in ENGINE_NAMES:
        raise EngineError(f"unknown inference engine {engine!r}; use one of {ENGINE_NAMES}")
    if device not in DEVICE_NAMES:
        raise EngineError(f"unknown inference device {device!r}; use one of {DEVICE_NAMES}")
    if precision not in PRECISIONS:
        raise EngineError(f"unknown inference precision {precision!r}; use one of {PRECISIONS}")

    automatic = _auto_candidates()
    preferred: list[tuple[str, str]] = []
    if engine != "auto":
        preferred.append((engine, device))
    elif device == "cpu":
        # On the CPU, ONNX Runtime is the fastest engine.
        preferred.extend((name, "cpu") for name in ("onnxruntime", "openvino", "opencv"))
    elif device != "auto":
        preferred.extend((name, device) for name, _ in automatic)
    # Whatever was asked for, the automatic choice is the fallback.
    candidates = preferred + [c for c in automatic if c not in preferred]

    errors: list[str] = []
    for name, dev in candidates:
        try:
            built = _build(name, model_path, dev, threads, precision, output)
        except EngineError as exc:
            errors.append(f"{name}: {exc}")
            continue
        if errors:
            logger.warning(
                "Inference engine fallback: %s. Using %s.", "; ".join(errors), built.label
            )
        return built
    raise EngineError("no inference engine could load the model: " + "; ".join(errors))
