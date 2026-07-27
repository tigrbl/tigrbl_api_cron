"""Small standard-library evaluator for conventional five-field cron expressions."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from functools import lru_cache


class CronExpressionError(ValueError):
    """Raised when a cron expression cannot be parsed."""


_MONTH_NAMES = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}
_WEEKDAY_NAMES = {
    "SUN": 0,
    "MON": 1,
    "TUE": 2,
    "WED": 3,
    "THU": 4,
    "FRI": 5,
    "SAT": 6,
}
_MACROS = {
    "@hourly": "0 * * * *",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@weekly": "0 0 * * 0",
    "@monthly": "0 0 1 * *",
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
}


def _value(token: str, *, names: dict[str, int], minimum: int, maximum: int) -> int:
    normalized = token.strip().upper()
    if normalized in names:
        return names[normalized]
    try:
        value = int(normalized)
    except ValueError as exc:
        raise CronExpressionError(f"invalid value {token!r}") from exc
    if not minimum <= value <= maximum:
        raise CronExpressionError(
            f"value {value} is outside the allowed range {minimum}-{maximum}"
        )
    return value


def _field(
    raw: str,
    *,
    minimum: int,
    maximum: int,
    names: dict[str, int] | None = None,
    sunday_alias: bool = False,
) -> tuple[tuple[int, ...], bool]:
    names = names or {}
    values: set[int] = set()
    wildcard = raw.strip().startswith("*")

    for item in raw.split(","):
        item = item.strip()
        if not item:
            raise CronExpressionError("empty list item")

        parts = item.split("/")
        if len(parts) > 2:
            raise CronExpressionError(f"invalid step syntax {item!r}")
        base = parts[0]
        if len(parts) == 2:
            try:
                step = int(parts[1])
            except ValueError as exc:
                raise CronExpressionError(f"invalid step {parts[1]!r}") from exc
            if step <= 0:
                raise CronExpressionError("step must be greater than zero")
        else:
            step = 1

        if base == "*":
            start, end = minimum, maximum
        elif "-" in base:
            bounds = base.split("-")
            if len(bounds) != 2:
                raise CronExpressionError(f"invalid range {base!r}")
            start = _value(bounds[0], names=names, minimum=minimum, maximum=maximum)
            end = _value(bounds[1], names=names, minimum=minimum, maximum=maximum)
            if start > end:
                raise CronExpressionError(f"range start exceeds end in {base!r}")
        else:
            start = _value(base, names=names, minimum=minimum, maximum=maximum)
            end = start

        values.update(range(start, end + 1, step))

    if sunday_alias and 7 in values:
        values.remove(7)
        values.add(0)
    if not values:
        raise CronExpressionError("field selects no values")
    return tuple(sorted(values)), wildcard


@dataclass(frozen=True)
class CronExpression:
    """Parsed five-field cron expression."""

    minutes: tuple[int, ...]
    hours: tuple[int, ...]
    days: tuple[int, ...]
    months: tuple[int, ...]
    weekdays: tuple[int, ...]
    day_wildcard: bool
    weekday_wildcard: bool

    @classmethod
    def parse(cls, expression: str) -> "CronExpression":
        expanded = _MACROS.get(expression.strip().lower(), expression.strip())
        fields = expanded.split()
        if len(fields) != 5:
            raise CronExpressionError(
                "expected five fields: minute hour day month weekday"
            )

        minutes, _ = _field(fields[0], minimum=0, maximum=59)
        hours, _ = _field(fields[1], minimum=0, maximum=23)
        days, day_wildcard = _field(fields[2], minimum=1, maximum=31)
        months, _ = _field(fields[3], minimum=1, maximum=12, names=_MONTH_NAMES)
        weekdays, weekday_wildcard = _field(
            fields[4],
            minimum=0,
            maximum=7,
            names=_WEEKDAY_NAMES,
            sunday_alias=True,
        )
        return cls(
            minutes=minutes,
            hours=hours,
            days=days,
            months=months,
            weekdays=weekdays,
            day_wildcard=day_wildcard,
            weekday_wildcard=weekday_wildcard,
        )

    def matches_date(self, value: dt.date) -> bool:
        if value.month not in self.months:
            return False

        day_matches = value.day in self.days
        cron_weekday = (value.weekday() + 1) % 7
        weekday_matches = cron_weekday in self.weekdays

        if self.day_wildcard and self.weekday_wildcard:
            return True
        if self.day_wildcard:
            return weekday_matches
        if self.weekday_wildcard:
            return day_matches
        return day_matches or weekday_matches


@lru_cache(maxsize=256)
def parse_cron(expression: str) -> CronExpression:
    """Parse and cache a cron expression."""

    return CronExpression.parse(expression)


def latest_occurrence(
    expression: str,
    *,
    start: dt.datetime,
    end: dt.datetime,
    start_inclusive: bool = True,
) -> dt.datetime | None:
    """Return the latest cron occurrence between ``start`` and ``end``.

    Evaluation is date-based rather than minute-scanning, so long-lived
    schedules remain inexpensive without a third-party parser.
    """

    if end < start:
        return None
    schedule = parse_cron(expression)
    upper = end.replace(second=0, microsecond=0)
    current_date = upper.date()
    first_date = start.date()

    while current_date >= first_date:
        if schedule.matches_date(current_date):
            for hour in reversed(schedule.hours):
                for minute in reversed(schedule.minutes):
                    candidate = dt.datetime.combine(
                        current_date,
                        dt.time(hour, minute),
                        tzinfo=end.tzinfo,
                    )
                    if candidate > upper:
                        continue
                    if candidate > start or (start_inclusive and candidate == start):
                        return candidate
        current_date -= dt.timedelta(days=1)
    return None


__all__ = [
    "CronExpression",
    "CronExpressionError",
    "latest_occurrence",
    "parse_cron",
]
