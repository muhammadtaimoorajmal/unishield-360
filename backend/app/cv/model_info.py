"""Read the metadata that Ultralytics embeds in an exported ONNX model.

An ONNX file is a ``ModelProto`` protocol-buffer message. Ultralytics stores its
export metadata (class names, input size, task, version, training data) as
``metadata_props`` entries, field 14 of that message. Reading them needs only a
small protobuf walker, so the backend does not depend on the ``onnx`` package.

The class names matter most: the policy engines resolve classes by *name* (see
:mod:`app.cv.taxonomy`), so a retrained model with a different class order or a
smaller class set works without code changes.
"""

from __future__ import annotations

import ast
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

_METADATA_PROPS_FIELD = 14
_ENTRY_KEY_FIELD = 1
_ENTRY_VALUE_FIELD = 2

# Wire types of the protobuf encoding.
_VARINT, _FIXED64, _LENGTH_DELIMITED, _FIXED32 = 0, 1, 2, 5


class ModelMetadataError(ValueError):
    """The file is not a readable ONNX protocol-buffer message."""


def _read_varint(data: bytes | memoryview, pos: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        if pos >= len(data):
            raise ModelMetadataError("truncated varint")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise ModelMetadataError("varint too long")


def _fields(data: bytes | memoryview):
    """Yield ``(field_number, wire_type, value)`` for each top-level field.

    Length-delimited values are returned as memoryviews (no copy); the large graph
    field of a model is skipped over without being parsed.
    """
    view = memoryview(data)
    pos, end = 0, len(view)
    while pos < end:
        tag, pos = _read_varint(view, pos)
        number, wire = tag >> 3, tag & 0x7
        if wire == _VARINT:
            value, pos = _read_varint(view, pos)
        elif wire == _FIXED64:
            value, pos = None, pos + 8
        elif wire == _FIXED32:
            value, pos = None, pos + 4
        elif wire == _LENGTH_DELIMITED:
            length, pos = _read_varint(view, pos)
            if pos + length > end:
                raise ModelMetadataError("field runs past the end of the message")
            value, pos = view[pos : pos + length], pos + length
        else:
            raise ModelMetadataError(f"unsupported wire type {wire}")
        if pos > end:
            raise ModelMetadataError("truncated field")
        yield number, wire, value


def read_onnx_metadata(path: Path | str) -> dict[str, str]:
    """Return the ``metadata_props`` key/value pairs of an ONNX model file."""
    data = Path(path).read_bytes()
    metadata: dict[str, str] = {}
    for number, wire, value in _fields(data):
        if number != _METADATA_PROPS_FIELD or wire != _LENGTH_DELIMITED:
            continue
        key = text = None
        for sub_number, sub_wire, sub_value in _fields(value):
            if sub_wire != _LENGTH_DELIMITED:
                continue
            if sub_number == _ENTRY_KEY_FIELD:
                key = bytes(sub_value).decode("utf-8", "replace")
            elif sub_number == _ENTRY_VALUE_FIELD:
                text = bytes(sub_value).decode("utf-8", "replace")
        if key is not None:
            metadata[key] = text or ""
    return metadata


def parse_class_names(value: str) -> tuple[str, ...]:
    """Parse the Ultralytics ``names`` value, e.g. ``{0: 'Female', 1: 'Male'}``.

    Uses :func:`ast.literal_eval`, which only accepts Python literals. A list of
    names is accepted too. Raises ``ValueError`` for anything else.
    """
    parsed = ast.literal_eval(value)
    if isinstance(parsed, dict):
        if sorted(parsed) != list(range(len(parsed))):
            raise ValueError("class ids must be 0..n-1")
        names = [parsed[i] for i in range(len(parsed))]
    elif isinstance(parsed, list | tuple):
        names = list(parsed)
    else:
        raise ValueError("class names must be a dict or a list")
    if not names or not all(isinstance(n, str) and n for n in names):
        raise ValueError("class names must be non-empty strings")
    return tuple(names)


def _parse_imgsz(value: str | None) -> tuple[int, int] | None:
    if not value:
        return None
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return None
    if isinstance(parsed, int):
        return parsed, parsed
    if (
        isinstance(parsed, list | tuple)
        and len(parsed) == 2
        and all(isinstance(v, int) for v in parsed)
    ):
        return int(parsed[0]), int(parsed[1])
    return None


@dataclass(frozen=True, slots=True)
class ModelInfo:
    """What the backend knows about the loaded detection model."""

    class_names: tuple[str, ...]
    input_size: tuple[int, int] | None = None  # (height, width)
    task: str | None = None
    framework_version: str | None = None
    exported_at: str | None = None
    description: str | None = None
    from_metadata: bool = False
    raw: dict[str, str] = field(default_factory=dict, repr=False, compare=False)


def load_model_info(path: Path | str, fallback_names: tuple[str, ...]) -> ModelInfo:
    """Read class names and export details from a model, falling back gracefully.

    Models without readable Ultralytics metadata get ``fallback_names``; the
    detector then checks that their count matches the model's output.
    """
    try:
        metadata = read_onnx_metadata(path)
    except (OSError, ModelMetadataError) as exc:
        logger.warning("Could not read model metadata from %s: %s", path, exc)
        return ModelInfo(class_names=fallback_names)

    names = fallback_names
    from_metadata = False
    if "names" in metadata:
        try:
            names = parse_class_names(metadata["names"])
            from_metadata = True
        except (ValueError, SyntaxError) as exc:
            logger.warning("Model metadata has unreadable class names (%s); using defaults", exc)
    else:
        logger.warning("Model has no class-name metadata; using the default class list")

    return ModelInfo(
        class_names=names,
        input_size=_parse_imgsz(metadata.get("imgsz")),
        task=metadata.get("task"),
        framework_version=metadata.get("version"),
        exported_at=metadata.get("date"),
        description=metadata.get("description"),
        from_metadata=from_metadata,
        raw=metadata,
    )
