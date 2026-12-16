"""Camera sources: what kind a source is, and keeping stream passwords out of sight.

Shared by the video pipeline (log lines and error messages) and the camera API
(responses and the audit log), so a stream password is never shown or logged.
"""

from __future__ import annotations

import re
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

SourceKind = Literal["webcam", "stream", "file"]

STREAM_SCHEMES = frozenset({"rtsp", "rtsps", "rtmp", "http", "https", "udp", "tcp", "srt"})
MASK = "***"


def source_kind(source: str) -> SourceKind:
    """``webcam`` for a device index, ``stream`` for a network URL, else ``file``."""
    text = source.strip()
    if text.isdigit():
        return "webcam"
    scheme = urlsplit(text).scheme.lower()
    if scheme in STREAM_SCHEMES:
        return "stream"
    return "file"


def mask_source(source: str) -> str:
    """The source with any password in it replaced by ``***``.

    ``rtsp://admin:secret@10.0.0.5/stream1`` becomes ``rtsp://admin:***@10.0.0.5/stream1``.
    A password passed as a query parameter (``?password=…``) is masked too.
    """
    if source_kind(source) != "stream":
        return source
    parts = urlsplit(source.strip())
    netloc = parts.netloc
    if "@" in netloc:
        credentials, host = netloc.rsplit("@", 1)
        if ":" in credentials:
            user = credentials.split(":", 1)[0]
            netloc = f"{user}:{MASK}@{host}"
    query = re.sub(
        r"(?i)((?:^|&)(?:password|passwd|pwd|pass|token|key)=)[^&]*", rf"\g<1>{MASK}", parts.query
    )
    return urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment))


def has_masked_password(source: str) -> bool:
    """Whether ``source`` still contains the mask, i.e. was copied from an API response."""
    return MASK in source


def unmask_source(new: str, current: str) -> str:
    """Accept an edited source that kept the masked password: put the real one back.

    Editing a camera in the web app shows the masked source; saving it unchanged (or
    with a new path but the same credentials) must not store ``***`` as the password.
    """
    if not has_masked_password(new) or source_kind(current) != "stream":
        return new
    old, fresh = urlsplit(current.strip()), urlsplit(new.strip())
    if "@" in old.netloc and "@" in fresh.netloc:
        old_credentials, _ = old.netloc.rsplit("@", 1)
        fresh_credentials, fresh_host = fresh.netloc.rsplit("@", 1)
        if (
            fresh_credentials.endswith(f":{MASK}")
            and old_credentials.split(":", 1)[0] == (fresh_credentials.split(":", 1)[0])
        ):
            fresh = fresh._replace(netloc=f"{old_credentials}@{fresh_host}")
    query = fresh.query
    if MASK in query:
        old_values = dict(pair.split("=", 1) for pair in old.query.split("&") if "=" in pair)
        query = "&".join(
            f"{k}={old_values.get(k, v)}" if v == MASK else f"{k}={v}"
            for k, v in (pair.split("=", 1) for pair in query.split("&") if "=" in pair)
        )
    return urlunsplit((fresh.scheme, fresh.netloc, fresh.path, query, fresh.fragment))
