"""Evidence about each tracked person, accumulated over time.

A single frame can mislead — a person turning, half hidden or blurred. Decisions
are therefore made per *track*, from several observations:

* **gender** is decided once at least ``gender_samples`` observations have been
  made, their average man-versus-woman margin is clear, and most of them
  (``gender_agreement``) point the same way. A person who keeps looking ambiguous,
  for example seen from behind in loose clothing, stays undecided and raises no
  event;
* **uniform** (men only) is decided from the average uniform margin of the latest
  observations, against the policy threshold.

The last ``window`` observations count, so a decision follows a real change (a man
taking off his jacket) but never flips on one bad frame. The book also decides
which people to look at next, so recognition time goes where it is needed: new
people first, then undecided ones, then a periodic re-check.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np

from app.cv.recognition import UNIFORM_VIEWS, Observation
from app.cv.taxonomy import Gender


@dataclass
class TrackEvidence:
    window: int = 8
    male: deque[float] = field(default_factory=deque)
    uniform: deque[float] = field(default_factory=deque)
    last_sample: float | None = None
    samples: int = 0
    #: Running average of the person's appearance embeddings (unit length).
    appearance: np.ndarray | None = None

    def add(self, observation: Observation, at: float) -> None:
        if observation.appearance is not None:
            look = observation.appearance
            mixed = look if self.appearance is None else 0.7 * self.appearance + 0.3 * look
            norm = float(np.linalg.norm(mixed))
            self.appearance = mixed / norm if norm > 0 else None
        self.male.append(observation.male_margin)
        while len(self.male) > self.window:
            self.male.popleft()
        if observation.uniform_margin is not None and observation.views >= UNIFORM_VIEWS:
            self.uniform.append(observation.uniform_margin)
            while len(self.uniform) > self.window:
                self.uniform.popleft()
        self.last_sample = at
        self.samples += 1

    @property
    def male_score(self) -> float:
        return float(np.mean(self.male)) if self.male else 0.0

    @property
    def uniform_score(self) -> float | None:
        return float(np.mean(self.uniform)) if self.uniform else None


@dataclass
class EvidenceBook:
    #: Observations needed before deciding the uniform.
    min_samples: int = 2
    #: Observations needed before deciding gender.
    gender_samples: int = 3
    #: Average man-versus-woman margin needed to decide gender.
    gender_margin: float = 0.015
    #: Share of observations that must agree with the average to decide gender.
    gender_agreement: float = 0.75
    #: Uniform threshold (see :class:`app.cv.recognition.UniformPolicy`).
    uniform_threshold: float = 0.01
    #: Seconds between re-checks of a person already decided.
    refresh_seconds: float = 2.0
    window: int = 8
    tracks: dict[int, TrackEvidence] = field(default_factory=dict)

    def get(self, track_id: int) -> TrackEvidence:
        evidence = self.tracks.get(track_id)
        if evidence is None:
            evidence = self.tracks[track_id] = TrackEvidence(window=self.window)
        return evidence

    def add(self, track_id: int, observation: Observation, at: float) -> None:
        self.get(track_id).add(observation, at)

    def gender(self, track_id: int) -> Gender | None:
        evidence = self.tracks.get(track_id)
        if evidence is None or len(evidence.male) < self.gender_samples:
            return None
        score = evidence.male_score
        if abs(score) < self.gender_margin:
            return None
        agreeing = sum(1 for m in evidence.male if (m > 0) == (score > 0))
        if agreeing < self.gender_agreement * len(evidence.male):
            return None
        return Gender.MALE if score > 0 else Gender.FEMALE

    def appearance(self, track_id: int) -> np.ndarray | None:
        """What the person looks like (unit-length embedding), once seen by the recogniser."""
        evidence = self.tracks.get(track_id)
        return evidence.appearance if evidence is not None else None

    def leans_male(self, track_id: int) -> bool:
        """Whether the first look suggests a man (worth looking at his clothing)."""
        evidence = self.tracks.get(track_id)
        return evidence is not None and evidence.samples > 0 and evidence.male_score > 0

    def uniform_ok(self, track_id: int) -> bool | None:
        """``True`` in uniform, ``False`` not in uniform, ``None`` not decided (or not a man)."""
        if self.gender(track_id) is not Gender.MALE:
            return None
        evidence = self.tracks[track_id]
        if len(evidence.uniform) < self.min_samples:
            return None
        score = evidence.uniform_score
        assert score is not None
        return score >= self.uniform_threshold

    def decided(self, track_id: int) -> bool:
        gender = self.gender(track_id)
        if gender is None:
            return False
        return gender is Gender.FEMALE or self.uniform_ok(track_id) is not None

    def priority(self, track_id: int, now: float) -> float | None:
        """How much a person needs another look (higher first); ``None`` for not now."""
        evidence = self.tracks.get(track_id)
        if evidence is None or evidence.samples == 0:
            return 3.0
        if not self.decided(track_id):
            return 2.0
        assert evidence.last_sample is not None
        waited = now - evidence.last_sample
        if waited >= self.refresh_seconds:
            return 1.0 + min(waited / 60.0, 0.9)
        return None

    def reset_uniform(self) -> None:
        """Forget every uniform look (the uniform is now described differently).

        Gender evidence is kept: it does not depend on the uniform's wording.
        """
        for evidence in self.tracks.values():
            evidence.uniform.clear()

    def forget(self, keep: Iterable[int]) -> None:
        """Drop evidence of tracks the tracker no longer keeps."""
        keep = set(keep)
        for track_id in [t for t in self.tracks if t not in keep]:
            del self.tracks[track_id]
