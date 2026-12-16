"""Zones: the parts of a camera's picture where the rules apply.

A camera often sees more than the area it is meant to watch: a public road behind the
gate, a reception desk where visitors of both genders meet, a poster of people on a
wall. Administrators draw zones on a still of the camera to say which parts count:

* **watch** zones: when a camera has any, only people standing inside one of them are
  checked (no watch zone means the whole picture is watched);
* **ignore** zones: people standing inside one are never checked, even inside a
  watch zone.

A person "stands" where their feet are: the middle of the bottom edge of their box.
That point lies on the ground, so a zone drawn on the floor of the scene matches
people walking on it however tall they look. Points are stored as fractions of the
picture's width and height (0–1), so zones survive a change of resolution.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

ZoneKind = Literal["watch", "ignore"]
ZONE_KINDS: tuple[ZoneKind, ...] = ("watch", "ignore")
MAX_ZONES = 12
MIN_POINTS = 3
MAX_POINTS = 32
MAX_NAME_LENGTH = 60

Point = tuple[float, float]


def point_in_polygon(point: Point, polygon: Sequence[Point]) -> bool:
    """Whether ``point`` lies inside ``polygon`` (even-odd rule; edges count as inside)."""
    x, y = point
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        # A point exactly on an edge is inside: people standing on a line still count.
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if (
            abs(cross) < 1e-12
            and min(x1, x2) - 1e-12 <= x <= max(x1, x2) + 1e-12
            and min(y1, y2) - 1e-12 <= y <= max(y1, y2) + 1e-12
        ):
            return True
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


@dataclass(frozen=True, slots=True)
class Zone:
    name: str
    kind: ZoneKind
    #: Corners as fractions of the picture's width and height, in drawing order.
    points: tuple[Point, ...]

    def contains(self, point: Point) -> bool:
        return point_in_polygon(point, self.points)

    @classmethod
    def of(cls, data: Any) -> Zone:
        """A zone from its stored form (a dict or an object with the same attributes)."""
        get = data.get if isinstance(data, dict) else lambda key: getattr(data, key)
        points = tuple((float(x), float(y)) for x, y in get("points"))
        return cls(name=str(get("name")), kind=get("kind"), points=points)


def feet_point(box: Sequence[float], width: int, height: int) -> Point:
    """Where a person stands, as fractions of the picture: the bottom middle of the box."""
    x1, _, x2, y2 = box[:4]
    return ((x1 + x2) / 2 / max(width, 1), y2 / max(height, 1))


class ZoneMap:
    """Decides which people the rules apply to, from a camera's zones."""

    def __init__(self, zones: Iterable[Any] = ()) -> None:
        self.zones = [zone if isinstance(zone, Zone) else Zone.of(zone) for zone in zones]
        self.watch = [zone for zone in self.zones if zone.kind == "watch"]
        self.ignore = [zone for zone in self.zones if zone.kind == "ignore"]

    def __bool__(self) -> bool:
        return bool(self.zones)

    def covers(self, box: Sequence[float], width: int, height: int) -> bool:
        """Whether a person with this box (in pixels of a ``width`` × ``height`` picture)
        is checked by the rules."""
        if not self.zones:
            return True
        point = feet_point(box, width, height)
        if any(zone.contains(point) for zone in self.ignore):
            return False
        return not self.watch or any(zone.contains(point) for zone in self.watch)
