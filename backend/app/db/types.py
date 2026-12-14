"""Custom column types."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import DateTime, Dialect, Enum
from sqlalchemy.types import TypeDecorator

ENUM_LENGTH = 20


class UTCDateTime(TypeDecorator[datetime]):
    """Stores UTC as a naive timestamp and always returns an aware UTC datetime.

    Naive values passed in are assumed to be UTC already; aware values are converted.
    This keeps one storage convention on every backend (SQLite has no time zones)
    while the API always serialises unambiguous ``...Z`` timestamps.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None or value.tzinfo is None:
            return value
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


def enum_column(enum_cls: type[StrEnum], name: str) -> Enum:
    """A portable enum: ``VARCHAR`` plus a named CHECK constraint (``ck_<table>_<name>``).

    Non-native enums avoid PostgreSQL ``CREATE TYPE`` migrations whenever a value is
    added; the CHECK constraint still rejects anything outside the value set.
    """
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=ENUM_LENGTH,
        validate_strings=True,
        values_callable=lambda cls: [member.value for member in cls],
    )
