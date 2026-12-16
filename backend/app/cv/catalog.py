"""Files of the pretrained models, relative to the models folder.

``scripts/download_models.py`` downloads and verifies these files (the URLs and
checksums live there, so the download script needs nothing installed). A test keeps
the two lists in step.
"""

from __future__ import annotations

from dataclasses import dataclass

DOWNLOAD_HINT = "python scripts/download_models.py"


@dataclass(frozen=True, slots=True)
class PersonModel:
    #: File below the models folder.
    path: str
    #: Square network input size in pixels.
    input_size: int
    #: Name shown on the monitoring page and in logs.
    title: str


#: Person detectors (COCO-trained YOLOX, Apache-2.0). ``tiny`` is the default: as
#: accurate as ``s`` on walkway footage in our tests, at a third of the cost.
PERSON_MODELS: dict[str, PersonModel] = {
    "yolox-nano": PersonModel("yolox/yolox_nano.onnx", 416, "YOLOX-nano"),
    "yolox-tiny": PersonModel("yolox/yolox_tiny.onnx", 416, "YOLOX-tiny"),
    "yolox-s": PersonModel("yolox/yolox_s.onnx", 640, "YOLOX-S"),
}

SIGLIP_DIR = "siglip-base-patch16-224"
#: Image encoder for GPUs and NPUs (FP16 weights; identical results to FP32).
SIGLIP_VISION_FP16 = f"{SIGLIP_DIR}/vision_model_fp16.onnx"
#: Image encoder for CPUs (8-bit weights; twice as fast as FP32 on a CPU).
SIGLIP_VISION_INT8 = f"{SIGLIP_DIR}/vision_model_int8.onnx"
#: Optional text encoder, only needed for prompts missing from the built-in bank.
SIGLIP_TEXT = f"{SIGLIP_DIR}/text_model_fp16.onnx"
SIGLIP_TOKENIZER = f"{SIGLIP_DIR}/tokenizer.json"

#: Every file the backend may load from the models folder.
MODEL_FILES: tuple[str, ...] = (
    *(model.path for model in PERSON_MODELS.values()),
    SIGLIP_VISION_FP16,
    SIGLIP_VISION_INT8,
    SIGLIP_TEXT,
    SIGLIP_TOKENIZER,
)
