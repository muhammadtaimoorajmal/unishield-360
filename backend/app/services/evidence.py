"""Evidence retention: how long snapshots, close-ups and clips are kept.

Evidence shows people, so it is kept only as long as the institution decides, on the
Detection rules page (:class:`app.cv.policy.PolicyConfig`):

* the evidence of a **dismissed** event is deleted ``dismissed_retention_days`` after
  the decision (a false alarm needs no evidence);
* the evidence of every other event is deleted ``retention_days`` after the event was
  last seen.

The event itself stays, so counts, dashboards and the review history remain correct;
only its files are deleted, and it is marked with ``evidence_deleted_at``. Files that
UniShield wrote but no event refers to (an interrupted write, for example) are deleted
once they are a day old. Nothing outside the evidence folder, and nothing UniShield did
not name itself, is ever deleted.

:class:`EvidenceJanitor` runs the clean-up on a background thread, shortly after start-up
and then every ``UNISHIELD_EVIDENCE_SWEEP_MINUTES``.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.cv.policy import PolicyConfig
from app.db.base import utcnow
from app.models import Violation, ViolationStatus

logger = logging.getLogger(__name__)

#: Names UniShield gives evidence files: ``uniform_20261216_101500_123456_ab12cd.jpg``,
#: its close-ups (``…_man.jpg``), its clip (``….webm``) and an unfinished clip.
EVIDENCE_NAME = re.compile(
    r"^(?:uniform|proximity)_\d{8}_\d{6}_\d{6}_[0-9a-f]{6}"
    r"(?:_(?:man|woman))?(?:\.partial)?\.(?:jpg|webm)$"
)
#: Age after which an evidence file no event refers to is deleted.
ORPHAN_GRACE = timedelta(days=1)
#: Events cleaned per database transaction.
SWEEP_BATCH = 200
_LEGACY_PREFIX = "/static/"


def resolve_media_path(media_dir: Path, file_path: str) -> Path | None:
    """The file inside ``media_dir`` named by ``file_path``, or None if it escapes it."""
    root = media_dir.resolve()
    try:
        candidate = (root / file_path).resolve()
    except (OSError, ValueError):
        return None
    if not candidate.is_relative_to(root) or candidate == root:
        return None
    return candidate


def _stored(path: str | None) -> str | None:
    """A stored media path in one spelling (``violations/x.jpg``)."""
    if not path:
        return None
    if path.startswith(_LEGACY_PREFIX):
        path = path[len(_LEGACY_PREFIX) :]
    return path.lstrip("/")


def evidence_paths(snapshot: str | None, clip: str | None, facts: Any) -> list[str]:
    """Every media file an event refers to: snapshot, clip and close-ups."""
    paths = [snapshot, clip]
    if isinstance(facts, dict):
        paths += [p.get("crop") for p in facts.get("people") or () if isinstance(p, dict)]
    return [stored for p in paths if (stored := _stored(p))]


@dataclass(frozen=True)
class SweepResult:
    """What one clean-up did."""

    at: datetime
    #: Events whose evidence was deleted.
    events: int = 0
    #: Files deleted (evidence of those events and orphans).
    files: int = 0
    freed_bytes: int = 0


@dataclass(frozen=True)
class StorageUsage:
    """Disk space taken by evidence, and left on its disk."""

    files: int
    bytes: int
    free_bytes: int | None
    total_bytes: int | None


def storage_usage(folder: Path) -> StorageUsage:
    files = size = 0
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_file(follow_symlinks=False):
                    files += 1
                    size += entry.stat(follow_symlinks=False).st_size
    except FileNotFoundError:
        pass
    try:
        disk = shutil.disk_usage(folder if folder.exists() else folder.parent)
        free, total = disk.free, disk.total
    except OSError:
        free = total = None
    return StorageUsage(files=files, bytes=size, free_bytes=free, total_bytes=total)


def _delete(media_dir: Path, paths: Iterable[str]) -> tuple[int, int]:
    """Delete files inside ``media_dir``; returns (files deleted, bytes freed)."""
    count = freed = 0
    for stored in paths:
        path = resolve_media_path(media_dir, stored)
        if path is None:
            logger.warning("Not deleting %r: it is outside the media folder", stored)
            continue
        try:
            size = path.stat().st_size
            path.unlink()
        except FileNotFoundError:
            continue
        except OSError:
            logger.exception("Could not delete evidence file %s", stored)
            continue
        count += 1
        freed += size
    return count, freed


def _expired(policy: PolicyConfig, now: datetime) -> Any:
    keep_from = now - timedelta(days=policy.retention_days)
    dismissed_from = now - timedelta(days=policy.dismissed_retention_days)
    return and_(
        Violation.evidence_deleted_at.is_(None),
        or_(
            and_(
                Violation.status == ViolationStatus.DISMISSED.value,
                func.coalesce(Violation.reviewed_at, Violation.timestamp) <= dismissed_from,
            ),
            func.coalesce(Violation.last_seen_at, Violation.timestamp) <= keep_from,
        ),
    )


def _without_crops(facts: Any) -> Any:
    if not isinstance(facts, dict):
        return facts
    people = [
        {k: v for k, v in p.items() if k != "crop"} if isinstance(p, dict) else p
        for p in facts.get("people") or ()
    ]
    return {**facts, "people": people}


def sweep(
    db: Session,
    media_dir: Path,
    evidence_dir: Path,
    policy: PolicyConfig,
    now: datetime | None = None,
) -> SweepResult:
    """Delete the evidence the retention policy no longer allows, and orphaned files."""
    now = now or utcnow()
    events = files = freed = 0
    while True:
        batch = list(
            db.scalars(
                select(Violation)
                .where(_expired(policy, now))
                .order_by(Violation.id)
                .limit(SWEEP_BATCH)
            )
        )
        if not batch:
            break
        for violation in batch:
            deleted, size = _delete(
                media_dir,
                evidence_paths(violation.snapshot_path, violation.clip_path, violation.facts),
            )
            files += deleted
            freed += size
            violation.snapshot_path = None
            violation.clip_path = None
            violation.facts = _without_crops(violation.facts)
            violation.evidence_deleted_at = now
        db.commit()
        events += len(batch)

    orphans, orphan_bytes = _delete_orphans(db, media_dir, evidence_dir, now)
    result = SweepResult(
        at=now, events=events, files=files + orphans, freed_bytes=freed + orphan_bytes
    )
    if result.files or result.events:
        logger.info(
            "Retention: deleted the evidence of %d events and %d orphaned files (%.1f MB)",
            events,
            orphans,
            result.freed_bytes / 1024**2,
        )
    return result


def _delete_orphans(
    db: Session, media_dir: Path, evidence_dir: Path, now: datetime
) -> tuple[int, int]:
    """Delete evidence files no event refers to, once they are old enough."""
    try:
        folder = evidence_dir.resolve()
        prefix = folder.relative_to(media_dir.resolve()).as_posix()
    except (OSError, ValueError):
        logger.warning("Evidence folder %s is not inside the media folder", evidence_dir)
        return 0, 0
    referenced: set[str] = set()
    rows = db.execute(
        select(Violation.snapshot_path, Violation.clip_path, Violation.facts).where(
            Violation.evidence_deleted_at.is_(None)
        )
    )
    for snapshot, clip, facts in rows:
        referenced.update(evidence_paths(snapshot, clip, facts))
    cutoff = (now - ORPHAN_GRACE).timestamp()
    orphans: list[str] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                name = entry.name
                stored = f"{prefix}/{name}" if prefix != "." else name
                if (
                    EVIDENCE_NAME.match(name)
                    and stored not in referenced
                    and entry.is_file(follow_symlinks=False)
                    and entry.stat(follow_symlinks=False).st_mtime < cutoff
                ):
                    orphans.append(stored)
    except FileNotFoundError:
        return 0, 0
    return _delete(media_dir, orphans)


class EvidenceJanitor:
    """Runs :func:`sweep` in the background: soon after start-up, then periodically."""

    def __init__(
        self,
        settings: Settings,
        session_factory: Callable[[], Session],
        policy_loader: Callable[[Session], PolicyConfig],
        *,
        first_delay: float = 60.0,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.policy_loader = policy_loader
        self.first_delay = first_delay
        self.interval = settings.evidence_sweep_minutes * 60.0
        #: The most recent clean-up, for the Detection rules page.
        self.last: SweepResult | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="evidence-retention", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def wake(self) -> None:
        """Run a clean-up soon (the retention policy changed)."""
        self._wake.set()

    def run_once(self) -> SweepResult:
        with self._lock, self.session_factory() as db:
            policy = self.policy_loader(db)
            self.last = sweep(db, self.settings.media_dir, self.settings.violations_dir, policy)
            return self.last

    def _loop(self) -> None:
        self._wake.wait(self.first_delay)
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.run_once()
            except Exception:  # try again next time; never let the thread die
                logger.exception("Evidence clean-up failed")
            self._wake.wait(self.interval)
