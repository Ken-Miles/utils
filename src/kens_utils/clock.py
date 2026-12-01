"""Current-time helpers.

Lives in its own module with no package imports so :mod:`.constants` can use it without a circular import
(:mod:`.methods` imports :mod:`.constants`). :mod:`.methods` re-exports both names.
"""

from __future__ import annotations

import datetime
import sys

if sys.version_info >= (3, 11):
    UTC = datetime.UTC
else:
    UTC = datetime.timezone.utc

__all__ = (
    'UTC',
    'utcnow',
    'now',
    'time',
)


def utcnow() -> datetime.datetime:
    """Returns the current UTC time as a timezone-aware datetime object.
    Intended to be a drop-in replacement for the depricated :func:`datetime.datetime.utcnow` or :func:`discord.utils.utcnow` functions."""
    return datetime.datetime.now(UTC)


def now(tz: datetime.tzinfo | None = None) -> datetime.datetime:
    """Returns the current time, passing ``tz`` to :meth:`datetime.datetime.now`.

    .. warning::

        Calling this without ``tz`` returns a **naive** datetime (no timezone) in the machine's local time.
        Naive datetimes are easy to compare against the wrong zone, so use :func:`utcnow` for the
        current UTC time, or pass an explicit ``tz``.
    """
    return datetime.datetime.now(tz)


def time() -> float:
    """Returns the current timestamp as a number, intended to be a drop-in replacement for :func:`time.time`."""
    return float(utcnow().timestamp())
