"""The site's detection policy, stored in the database (see :mod:`app.cv.policy`)."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.cv.policy import PolicyConfig
from app.models import SITE_POLICY_ID, SitePolicy, User


def _row_from(policy: PolicyConfig) -> SitePolicy:
    return SitePolicy(
        id=SITE_POLICY_ID,
        uniform_enabled=policy.uniform_enabled,
        uniform_top=policy.uniform_top,
        uniform_bottoms=list(policy.uniform_bottoms),
        uniform_threshold=policy.uniform_threshold,
        mixing_enabled=policy.mixing_enabled,
        mixing_min_seconds=policy.mixing_min_seconds,
        clips_enabled=policy.clips_enabled,
        merge_minutes=policy.merge_minutes,
        retention_days=policy.retention_days,
        dismissed_retention_days=policy.dismissed_retention_days,
    )


def load_policy(db: Session, settings: Settings) -> SitePolicy:
    """The stored policy; on first start, created from the settings."""
    row = db.get(SitePolicy, SITE_POLICY_ID)
    if row is not None:
        return row
    row = _row_from(PolicyConfig.from_settings(settings))
    db.add(row)
    try:
        db.commit()
    except IntegrityError:  # created meanwhile by another worker process
        db.rollback()
        existing = db.get(SitePolicy, SITE_POLICY_ID)
        assert existing is not None
        return existing
    db.refresh(row)
    return row


def store_policy(db: Session, row: SitePolicy, policy: PolicyConfig, actor: User | None) -> None:
    """Write ``policy`` into ``row`` (the caller commits)."""
    row.uniform_enabled = policy.uniform_enabled
    row.uniform_top = policy.uniform_top
    row.uniform_bottoms = list(policy.uniform_bottoms)
    row.uniform_threshold = policy.uniform_threshold
    row.mixing_enabled = policy.mixing_enabled
    row.mixing_min_seconds = policy.mixing_min_seconds
    row.clips_enabled = policy.clips_enabled
    row.merge_minutes = policy.merge_minutes
    row.retention_days = policy.retention_days
    row.dismissed_retention_days = policy.dismissed_retention_days
    row.updated_by_id = actor.id if actor is not None else None
    row.updated_by_name = actor.name if actor is not None else None
