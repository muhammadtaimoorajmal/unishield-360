"""Repeated events about the same people become one event, seen several times.

A man out of uniform who stays in view raises his event again after every cooldown,
and a person whose track is lost (hidden behind someone, or leaving and coming back)
is given a new track number, so the same situation would otherwise fill the review
queue with copies. Each camera keeps an :class:`IncidentBook` of what it raised
recently: an event of the same rule about the same people within the merge window
repeats the earlier one, which the review queue then shows as seen several times.

Two sightings are the same person when they share a track. A person whose track was
lost and who is seen again under a new track number counts as the same person only
when all of these hold:

* the earlier track is no longer in view (two people seen at once are never merged),
* it vanished at most :data:`REIDENTIFY_SECONDS` ago, and
* the two look alike: the cosine similarity of their SigLIP appearance embeddings
  reaches :data:`SAME_PERSON_SIMILARITY`.

Appearance alone is not enough: on local campus and street footage, different people
standing side by side reached a similarity of 0.97 (the embedding also sees the
background and the light), while the same person a few seconds apart had a median of
0.98. The time and visibility conditions keep different people apart; the similarity
then only has to tell a person who just reappeared from someone else.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np

#: Appearance similarity at which a reappearing person counts as the one who vanished.
SAME_PERSON_SIMILARITY = 0.96
#: Seconds after a person left the view within which they can be recognised again.
REIDENTIFY_SECONDS = 20.0
#: Most incidents a camera remembers; the oldest are forgotten first.
MAX_OPEN_INCIDENTS = 256


@dataclass(frozen=True, slots=True)
class Subject:
    """One person in an event: their role, track and appearance (if seen)."""

    role: str
    track: int
    appearance: np.ndarray | None = None


@dataclass(slots=True)
class _Trace:
    """Everything known about one person of an incident."""

    tracks: set[int]
    appearance: np.ndarray | None
    #: When one of the tracks was last in view.
    last_active: float


@dataclass(slots=True)
class Incident:
    key: str
    rule: str
    people: dict[str, _Trace]
    first_seen: float
    last_seen: float
    count: int = 1


@dataclass
class IncidentBook:
    """Recent events of one camera, to recognise repeats (used by one thread)."""

    #: Seconds after an incident was last seen during which it can still repeat;
    #: ``0`` turns merging off.
    window_seconds: float = 300.0
    similarity: float = SAME_PERSON_SIMILARITY
    reidentify_seconds: float = REIDENTIFY_SECONDS
    max_open: int = MAX_OPEN_INCIDENTS
    _open: list[Incident] = field(default_factory=list)
    _visible: frozenset[int] = frozenset()

    def update(self, visible: Iterable[int], now: float) -> None:
        """Note the tracks in view in the newest frame (called every frame)."""
        self._visible = frozenset(visible)
        for incident in self._open:
            for trace in incident.people.values():
                if not trace.tracks.isdisjoint(self._visible):
                    trace.last_active = now

    def observe(self, key: str, rule: str, subjects: Iterable[Subject], now: float) -> str | None:
        """Note an event. Returns the key of the earlier event it repeats, or ``None``.

        A repeat refreshes the earlier incident (newest tracks and looks), so later
        repeats keep matching it; a new event opens an incident of its own.
        """
        subjects = list(subjects)
        self._expire(now)
        if self.window_seconds > 0:
            for incident in reversed(self._open):  # the most recent match wins
                if incident.rule == rule and self._same_people(incident, subjects, now):
                    incident.last_seen = now
                    incident.count += 1
                    for subject in subjects:
                        trace = incident.people[subject.role]
                        trace.tracks.add(subject.track)
                        trace.last_active = now
                        if subject.appearance is not None:
                            trace.appearance = subject.appearance
                    return incident.key
        self._open.append(
            Incident(
                key=key,
                rule=rule,
                people={s.role: _Trace({s.track}, s.appearance, now) for s in subjects},
                first_seen=now,
                last_seen=now,
            )
        )
        del self._open[: -self.max_open]
        return None

    def clear(self) -> None:
        self._open.clear()

    def __len__(self) -> int:
        return len(self._open)

    def _expire(self, now: float) -> None:
        self._open = [i for i in self._open if now - i.last_seen <= self.window_seconds]

    def _same_people(self, incident: Incident, subjects: list[Subject], now: float) -> bool:
        if len(subjects) != len(incident.people) or not subjects:
            return False
        return all(
            (trace := incident.people.get(s.role)) is not None and self._same(trace, s, now)
            for s in subjects
        )

    def _same(self, trace: _Trace, subject: Subject, now: float) -> bool:
        if subject.track in trace.tracks:
            return True
        if (
            trace.appearance is None
            or subject.appearance is None
            or not trace.tracks.isdisjoint(self._visible)  # the earlier person is still here
            or now - trace.last_active > self.reidentify_seconds
        ):
            return False
        return float(trace.appearance @ subject.appearance) >= self.similarity
