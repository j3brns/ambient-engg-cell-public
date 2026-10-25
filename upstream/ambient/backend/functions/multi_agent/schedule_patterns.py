# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Pure schedule pattern calculations shared by creation and dispatch.

Creation chooses today's remaining daily occurrence; dispatch advances daily
jobs to tomorrow and also supports minute intervals. These existing policies
remain explicit rather than silently unifying their different behavior.
"""

from datetime import datetime, timedelta


def _interval(pattern: str, default: int) -> int:
    if "every" in pattern:
        for part in pattern.split():
            if part.isdigit():
                try:
                    return int(part)
                except ValueError:
                    return default
    return default


def _daily_time(pattern: str):
    if "at" not in pattern:
        return None
    time_part = pattern.split("at")[1].strip()
    if "am" not in time_part and "pm" not in time_part:
        return None
    time_str = time_part.replace("am", "").replace("pm", "").strip()
    if ":" in time_str:
        hour, minute = map(int, time_str.split(":"))
    else:
        hour, minute = int(time_str), 0
    if "pm" in time_part and hour != 12:
        hour += 12
    elif "am" in time_part and hour == 12:
        hour = 0
    return hour, minute


def _daily_run(pattern: str, now: datetime, always_tomorrow: bool) -> str:
    try:
        clock = _daily_time(pattern)
        if clock is not None:
            hour, minute = clock
            next_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if always_tomorrow or next_run <= now:
                next_run += timedelta(days=1)
            return next_run.isoformat()
    except (ValueError, IndexError):
        pass
    return (now + timedelta(days=1)).isoformat()


def _recurring_run(pattern: str, now: datetime, *, dispatch: bool) -> str:
    if "daily" in pattern:
        return _daily_run(pattern, now, always_tomorrow=dispatch)
    if "hourly" in pattern or "hour" in pattern:
        return (now + timedelta(hours=_interval(pattern, 1))).isoformat()
    if "weekly" in pattern:
        return (now + timedelta(weeks=1)).isoformat()
    if dispatch and "minute" in pattern:
        return (now + timedelta(minutes=_interval(pattern, 5))).isoformat()
    return (now + timedelta(hours=1)).isoformat()


def initial_run(schedule: dict, now: datetime):
    """Calculate the API's initial run, preserving one-time parse semantics."""
    schedule_type = schedule.get("type")
    pattern = schedule.get("pattern", "").lower()
    if not schedule.get("enabled", True):
        return None
    if schedule_type == "one_time":
        try:
            return datetime.fromisoformat(pattern.replace("Z", "+00:00")).isoformat()
        except (ValueError, TypeError):
            return None
    if schedule_type == "recurring":
        return _recurring_run(pattern, now, dispatch=False)
    return (now + timedelta(hours=1)).isoformat()


def dispatched_run(schedule: dict, now: datetime):
    """Advance a recurring job using the scheduler's existing pattern policy."""
    pattern = schedule.get("pattern", "").lower()
    if not schedule.get("enabled", True):
        return None
    return _recurring_run(pattern, now, dispatch=True)
