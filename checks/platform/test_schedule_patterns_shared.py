"""Observable recurrence behavior for initial scheduling and later dispatch."""

from datetime import datetime

import pytest


@pytest.mark.parametrize(
    "pattern,initial,dispatch",
    [
        ("daily at 9am", "2026-10-25T09:00:00", "2026-10-26T09:00:00"),
        ("daily at 12am", "2026-10-26T00:00:00", "2026-10-26T00:00:00"),
        ("daily at 12pm", "2026-10-25T12:00:00", "2026-10-26T12:00:00"),
        ("daily at 2:30pm", "2026-10-25T14:30:00", "2026-10-26T14:30:00"),
        ("daily at 99pm", "2026-10-26T08:15:00", "2026-10-26T08:15:00"),
        ("daily", "2026-10-26T08:15:00", "2026-10-26T08:15:00"),
        ("every 6 hours", "2026-10-25T14:15:00", "2026-10-25T14:15:00"),
        ("hourly", "2026-10-25T09:15:00", "2026-10-25T09:15:00"),
        ("weekly", "2026-11-01T08:15:00", "2026-11-01T08:15:00"),
        ("every 2 minutes", "2026-10-25T09:15:00", "2026-10-25T08:17:00"),
        ("minutes", "2026-10-25T09:15:00", "2026-10-25T08:20:00"),
        ("unrecognized", "2026-10-25T09:15:00", "2026-10-25T09:15:00"),
    ],
)
def test_initial_and_dispatch_policies(pattern, initial, dispatch):
    from ambient_cell.domain.schedule_patterns import dispatched_run, initial_run

    schedule = {"type": "recurring", "pattern": pattern}
    now = datetime(2026, 10, 25, 8, 15)
    assert initial_run(schedule, now) == initial
    assert dispatched_run(schedule, now) == dispatch


def test_disabled_and_one_time_contracts():
    from ambient_cell.domain.schedule_patterns import dispatched_run, initial_run

    now = datetime(2026, 10, 25)
    schedule = {"type": "recurring", "pattern": "daily", "enabled": False}
    assert initial_run(schedule, now) is None
    assert dispatched_run(schedule, now) is None
    assert (
        initial_run({"type": "one_time", "pattern": "2026-12-01T09:00:00+00:00"}, now)
        == "2026-12-01T09:00:00+00:00"
    )
    assert initial_run({"type": "one_time", "pattern": "invalid"}, now) is None
    # Existing lowercasing occurs before parsing, including a terminal Z.
    assert initial_run({"type": "one_time", "pattern": "2026-12-01T09:00:00Z"}, now) is None
