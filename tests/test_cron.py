from __future__ import annotations

import datetime as dt

import pytest

from tigrbl_cron.cron import CronExpressionError, latest_occurrence, parse_cron


UTC = dt.timezone.utc


def test_steps_lists_ranges_and_names():
    schedule = parse_cron("*/15 9-17 * JAN,MAR MON-FRI")
    assert schedule.minutes == (0, 15, 30, 45)
    assert schedule.hours == tuple(range(9, 18))
    assert schedule.months == (1, 3)
    assert schedule.weekdays == (1, 2, 3, 4, 5)


def test_latest_occurrence_uses_normal_cron_day_or_semantics():
    result = latest_occurrence(
        "0 8 1 * MON",
        start=dt.datetime(2024, 1, 1, tzinfo=UTC),
        end=dt.datetime(2024, 1, 9, tzinfo=UTC),
    )
    assert result == dt.datetime(2024, 1, 8, 8, tzinfo=UTC)


def test_latest_occurrence_honors_exclusive_start():
    occurrence = dt.datetime(2024, 1, 1, 12, 0, tzinfo=UTC)
    assert (
        latest_occurrence(
            "* * * * *",
            start=occurrence,
            end=occurrence,
            start_inclusive=False,
        )
        is None
    )


def test_sunday_alias_and_macro():
    start = dt.datetime(2024, 1, 1, tzinfo=UTC)
    end = dt.datetime(2024, 1, 7, 23, 59, tzinfo=UTC)
    assert latest_occurrence("0 0 * * 7", start=start, end=end) == dt.datetime(
        2024, 1, 7, tzinfo=UTC
    )
    assert latest_occurrence("@daily", start=start, end=end) == dt.datetime(
        2024, 1, 7, tzinfo=UTC
    )


@pytest.mark.parametrize(
    "expression",
    ["", "* * *", "60 * * * *", "*/0 * * * *", "1-0 * * * *"],
)
def test_invalid_expressions(expression):
    with pytest.raises(CronExpressionError):
        parse_cron(expression)
