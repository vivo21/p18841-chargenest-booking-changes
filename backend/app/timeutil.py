from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Iterable
from zoneinfo import ZoneInfo

from fastapi import HTTPException

UTC = timezone.utc
SHANGHAI = ZoneInfo("Asia/Shanghai")
OPEN_AT = time(6, 0)
CLOSE_AT = time(23, 0)
PEAK_START = time(18, 0)
PEAK_END = time(22, 0)
SLOT = timedelta(minutes=30)


def require_aware(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(status_code=422, detail=f"{field} 必须包含时区")
    return value.astimezone(UTC)


def validate_window(start_at: datetime, end_at: datetime, now: datetime) -> tuple[datetime, datetime]:
    start = require_aware(start_at, "start_at")
    end = require_aware(end_at, "end_at")
    if start.second != 0 or start.microsecond != 0 or end.second != 0 or end.microsecond != 0:
        raise HTTPException(status_code=422, detail="预约时间必须落在 30 分钟刻度上")
    if start.minute not in (0, 30) or end.minute not in (0, 30):
        raise HTTPException(status_code=422, detail="预约时间必须落在 30 分钟刻度上")
    if end <= start:
        raise HTTPException(status_code=422, detail="结束时间必须晚于开始时间")
    duration = end - start
    if duration not in {timedelta(minutes=m) for m in (30, 60, 90, 120, 150, 180)}:
        raise HTTPException(status_code=422, detail="单次预约时长必须为 30 至 180 分钟且为 30 分钟整数倍")
    if start <= now.astimezone(UTC):
        raise HTTPException(status_code=422, detail="预约开始时间必须晚于当前时间")
    local_start = start.astimezone(SHANGHAI)
    local_end = end.astimezone(SHANGHAI)
    if local_start.date() != local_end.date():
        raise HTTPException(status_code=422, detail="预约必须结束于开始当日的营业时间内")
    if local_start.time() < OPEN_AT or local_end.time() > CLOSE_AT:
        raise HTTPException(status_code=422, detail="预约时间必须在每日 06:00 至 23:00（北京时间）内")
    return start, end


def slot_starts(start_at: datetime, end_at: datetime) -> list[datetime]:
    start = require_aware(start_at, "start_at")
    end = require_aware(end_at, "end_at")
    slots: list[datetime] = []
    cursor = start
    while cursor < end:
        slots.append(cursor)
        cursor += SLOT
    return slots


def to_db_utc(value: datetime) -> datetime:
    aware = require_aware(value, "datetime")
    return aware.replace(tzinfo=None)


def from_db_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def iso_z(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def utc_naive_now(now: datetime) -> datetime:
    return require_aware(now, "now").replace(tzinfo=None)


def iter_days(start_local: datetime, end_local: datetime) -> Iterable:
    cursor = start_local
    while cursor.date() <= end_local.date():
        yield cursor.date()
        cursor += timedelta(days=1)
