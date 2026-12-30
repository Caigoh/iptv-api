"""Minimal 5-field cron parser and next-run calculator.

Modified for IPTV-API (GNU AGPL-3.0) on 2026-12-30: adds update_mode=cron support.
Fields: minute hour day-of-month month day-of-week (0/7 = Sunday).
Supports *, lists, ranges, steps, and month/weekday names.
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass

MONTH_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
DOW_NAMES = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}


@dataclass(frozen=True)
class CronSpec:
    minutes: tuple[int, ...]
    hours: tuple[int, ...]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]  # Monday=1..Sunday=7 (cron 0/7 -> Sunday=7)
    days_restricted: bool
    weekdays_restricted: bool


def _parse_field(text: str, low: int, high: int, names: dict | None = None, dow: bool = False) -> tuple[tuple[int, ...], bool]:
    text = text.strip().lower()
    if not text:
        raise ValueError("empty field")
    restricted = text != "*"
    values: set[int] = set()

    def parse_atom(atom: str) -> int:
        if names and atom in names:
            return names[atom]
        if not re.fullmatch(r"\d+", atom):
            raise ValueError(f"invalid value: {atom}")
        number = int(atom)
        if dow and number == 7:
            number = 0
        if number < low or number > high:
            raise ValueError(f"value out of range: {atom}")
        return number

    for part in text.split(","):
        if not part:
            raise ValueError("empty list item")
        base, step = part, 1
        if "/" in part:
            base, step_text = part.split("/", 1)
            if not re.fullmatch(r"\d+", step_text) or int(step_text) <= 0:
                raise ValueError(f"invalid step: {part}")
            step = int(step_text)
        if base == "*":
            start, end = low, high
        elif "-" in base:
            a, b = base.split("-", 1)
            start, end = parse_atom(a), parse_atom(b)
            if dow:
                if start == 0:
                    start = 7
                if end == 0:
                    end = 7
            if start > end:
                raise ValueError(f"invalid range: {part}")
        else:
            start = end = parse_atom(base)
        for value in range(start, end + 1, step):
            if dow:
                values.add(value % 7 or 7)  # cron 0/7 -> internal Sunday=7
            else:
                values.add(value)
    return tuple(sorted(values)), restricted


def parse_cron(expr: str) -> CronSpec:
    if not isinstance(expr, str) or len(expr.split()) != 5:
        raise ValueError("需要 5 段 Cron 表达式，例如：0 6,18 * * *")
    minute_s, hour_s, day_s, month_s, dow_s = expr.split()
    minutes, _ = _parse_field(minute_s, 0, 59)
    hours, _ = _parse_field(hour_s, 0, 23)
    days_raw, days_restricted = _parse_field(day_s, 1, 31)
    months, _ = _parse_field(month_s, 1, 12, MONTH_NAMES)
    weekdays_raw, weekdays_restricted = _parse_field(dow_s, 0, 6, DOW_NAMES, dow=True)
    # internal: Monday=1 .. Sunday=7; Python weekday(): Monday=0..Sunday=6 -> +1
    weekdays = frozenset((w % 7 or 7) for w in weekdays_raw)
    return CronSpec(
        minutes=minutes,
        hours=hours,
        days=frozenset(days_raw),
        months=frozenset(months),
        weekdays=weekdays,
        days_restricted=days_restricted,
        weekdays_restricted=weekdays_restricted,
    )


def _day_matches(spec: CronSpec, day: datetime.date) -> bool:
    if day.month not in spec.months:
        return False
    dom_ok = day.day in spec.days
    dow = day.isoweekday()  # Monday=1..Sunday=7 matches internal weekdays
    dow_ok = dow in spec.weekdays
    if spec.days_restricted and spec.weekdays_restricted:
        return dom_ok or dow_ok
    if spec.days_restricted:
        return dom_ok
    if spec.weekdays_restricted:
        return dow_ok
    return True


def next_run(now: datetime.datetime, spec: CronSpec) -> datetime.datetime:
    """Return the next matching local datetime strictly after ``now``."""
    cur = now.replace(second=0, microsecond=0) + datetime.timedelta(minutes=1)
    for _ in range(366 * 8):
        if cur.month in spec.months and _day_matches(spec, cur.date()):
            for hour in spec.hours:
                if hour < cur.hour:
                    continue
                for minute in spec.minutes:
                    if (hour, minute) >= (cur.hour, cur.minute):
                        return cur.replace(hour=hour, minute=minute, second=0, microsecond=0)
        cur = (cur + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    raise ValueError("Cron 表达式在 8 年内没有匹配时间")
