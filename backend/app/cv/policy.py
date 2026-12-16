"""The site's detection policy: the rules every camera applies, edited in the web app.

Administrators describe the men's uniform in words, choose how strictly it is judged
and switch each rule on or off for the whole site. Each camera can still switch a rule
off for itself (see :class:`app.cv.manager.CameraConfig`); a rule switched off here is
off everywhere.

The policy also says how evidence is kept: whether events get a short clip, within how
many minutes an event about the same people counts as a repeat, and how many days the
evidence of each event is kept (see :mod:`app.services.evidence`).

The ``UNISHIELD_UNIFORM_*``, ``UNISHIELD_MIXING_*`` and evidence settings only seed the
policy on first start. From then on it lives in the database and changes take effect on
every running camera within a frame, without a restart.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.core.config import Settings
from app.cv.catalog import DOWNLOAD_HINT
from app.cv.recognition import (
    DEFAULT_UNIFORM_BOTTOMS,
    DEFAULT_UNIFORM_TOP,
    PromptBank,
    UniformPolicy,
    canonical_prompt,
)


class Strictness(StrEnum):
    """Named uniform thresholds, so administrators never deal with raw margins."""

    RELAXED = "relaxed"
    BALANCED = "balanced"
    STRICT = "strict"
    CUSTOM = "custom"


#: Threshold of each named strictness. ``balanced`` is the calibrated default (fewest
#: errors on labelled campus and street footage); ``strict`` flags more men whose
#: clothing is only close to the uniform, ``relaxed`` fewer.
STRICTNESS_THRESHOLDS: dict[Strictness, float] = {
    Strictness.RELAXED: -0.01,
    Strictness.BALANCED: 0.01,
    Strictness.STRICT: 0.03,
}
#: Most trouser descriptions a uniform may list.
MAX_BOTTOMS = 6
MIN_WORDING = 2
MAX_WORDING = 80


def strictness_of(threshold: float) -> Strictness:
    for name, value in STRICTNESS_THRESHOLDS.items():
        if abs(value - threshold) < 1e-6:
            return name
    return Strictness.CUSTOM


def clean_wording(text: str) -> str:
    """``  White   Shirt `` → ``white shirt``: one spacing, lower case, as prompts use it."""
    return " ".join(text.split()).lower()


@dataclass(frozen=True)
class PolicyConfig:
    """The site-wide rules a running camera applies."""

    uniform_enabled: bool = True
    uniform_top: str = DEFAULT_UNIFORM_TOP
    uniform_bottoms: tuple[str, ...] = DEFAULT_UNIFORM_BOTTOMS
    uniform_threshold: float = STRICTNESS_THRESHOLDS[Strictness.BALANCED]
    mixing_enabled: bool = True
    mixing_min_seconds: float = 1.0
    clips_enabled: bool = True
    merge_minutes: int = 5
    retention_days: int = 90
    dismissed_retention_days: int = 7

    @classmethod
    def from_settings(cls, settings: Settings) -> PolicyConfig:
        return cls(
            uniform_enabled=settings.uniform_enabled,
            uniform_top=clean_wording(settings.uniform_top),
            uniform_bottoms=tuple(clean_wording(b) for b in settings.uniform_bottoms if b.strip())
            or DEFAULT_UNIFORM_BOTTOMS,
            uniform_threshold=settings.uniform_threshold,
            mixing_enabled=settings.mixing_enabled,
            mixing_min_seconds=settings.mixing_min_seconds,
            clips_enabled=settings.evidence_clips,
            merge_minutes=settings.event_merge_minutes,
            retention_days=settings.evidence_retention_days,
            dismissed_retention_days=settings.dismissed_retention_days,
        )

    @classmethod
    def of(cls, row: Any) -> PolicyConfig:
        """From a :class:`app.models.SitePolicy` row (or anything with its attributes)."""
        return cls(
            uniform_enabled=row.uniform_enabled,
            uniform_top=row.uniform_top,
            uniform_bottoms=tuple(row.uniform_bottoms or ()) or DEFAULT_UNIFORM_BOTTOMS,
            uniform_threshold=row.uniform_threshold,
            mixing_enabled=row.mixing_enabled,
            mixing_min_seconds=row.mixing_min_seconds,
            clips_enabled=row.clips_enabled,
            merge_minutes=row.merge_minutes,
            retention_days=row.retention_days,
            dismissed_retention_days=row.dismissed_retention_days,
        )

    @property
    def uniform_policy(self) -> UniformPolicy:
        return UniformPolicy(
            top=self.uniform_top, bottoms=self.uniform_bottoms, threshold=self.uniform_threshold
        )

    @property
    def strictness(self) -> Strictness:
        return strictness_of(self.uniform_threshold)

    def same_wording(self, other: PolicyConfig) -> bool:
        """Whether both describe the uniform in the same words (same prompts)."""
        return (self.uniform_top, self.uniform_bottoms) == (
            other.uniform_top,
            other.uniform_bottoms,
        )


def missing_prompts(policy: UniformPolicy, bank: PromptBank) -> list[str]:
    """Prompts of ``policy`` that ``bank`` has no embedding for (without encoding any)."""
    return [p for p in dict.fromkeys(policy.all_prompts()) if not bank.has(canonical_prompt(p))]


def wording_problem(policy: UniformPolicy, bank: PromptBank, *, can_encode: bool) -> str | None:
    """Why the uniform cannot be described this way here, or ``None`` if it can.

    The shipped prompt bank covers the built-in wording; anything else needs the
    optional SigLIP text encoder.
    """
    if can_encode:
        return None
    missing = missing_prompts(policy, bank)
    if not missing:
        return None
    return (
        "This wording needs the SigLIP text encoder, which is not installed on the server "
        f"(run: {DOWNLOAD_HINT} text). The built-in wording works without it."
    )


def describe_changes(old: PolicyConfig, new: PolicyConfig) -> dict[str, list[Any]]:
    """``{"field": [before, after]}`` for every changed rule (for the access log)."""
    changes: dict[str, list[Any]] = {}
    for name in PolicyConfig.__dataclass_fields__:
        before, after = getattr(old, name), getattr(new, name)
        if before != after:
            changes[name] = [_plain(before), _plain(after)]
    return changes


def _plain(value: Any) -> Any:
    return list(value) if isinstance(value, Sequence) and not isinstance(value, str) else value
