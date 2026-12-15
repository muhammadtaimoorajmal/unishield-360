"""Build minimal ONNX files: a ModelProto with only metadata_props (and padding)."""

from __future__ import annotations


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _field(number: int, payload: bytes) -> bytes:
    return _varint(number << 3 | 2) + _varint(len(payload)) + payload


def fake_onnx(metadata: dict[str, str]) -> bytes:
    body = _varint(1 << 3) + _varint(9)  # ir_version
    for key, value in metadata.items():
        body += _field(14, _field(1, key.encode()) + _field(2, value.encode()))
    return body
