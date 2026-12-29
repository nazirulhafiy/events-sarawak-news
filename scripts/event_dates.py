"""Asia/Kuching calendar rules for upcoming and past events.

An event is past only after its last day. Undated events take their year from
the trailing year in the id and stay listed until that month ends.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re

MYT = dt.timezone(dt.timedelta(hours=8))
ID_YEAR_RE = re.compile(r"-(\d{4})$")


def kuching_now(now: dt.datetime | None = None) -> dt.datetime:
    if now is None:
        return dt.datetime.now(MYT)
    if now.tzinfo is None:
        return now.replace(tzinfo=MYT)
    return now.astimezone(MYT)


def kuching_today(now: dt.datetime | None = None) -> dt.date:
    return kuching_now(now).date()


def trailing_year(event_id: str) -> int | None:
    match = ID_YEAR_RE.search(event_id or "")
    if not match:
        return None
    year = int(match.group(1))
    if year < 2000 or year > 2100:
        return None
    return year


def tbc_year(ev: dict) -> int:
    year = trailing_year(str(ev.get("id") or ""))
    if year is None:
        raise ValueError(
            f"{ev.get('id', '?')}: undated event needs a trailing year in its id"
        )
    return year


def month_end(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def parse_iso_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    return dt.date.fromisoformat(value)


def last_day(ev: dict) -> dt.date:
    """Last calendar day the event is still upcoming, in Asia/Kuching."""
    if ev.get("date_tbc") or not ev.get("start_date"):
        return month_end(tbc_year(ev), int(ev["month"]))
    end = parse_iso_date(ev.get("end_date")) or parse_iso_date(ev.get("start_date"))
    if end is None:
        raise ValueError(f"{ev.get('id', '?')}: dated event is missing start_date")
    return end


def listed_year_months(ev: dict) -> list[tuple[int, int]]:
    """Every calendar month the event runs in, including months after the start."""
    if ev.get("date_tbc") or not ev.get("start_date"):
        return [(tbc_year(ev), int(ev["month"]))]
    start = parse_iso_date(ev["start_date"])
    end = last_day(ev)
    if start is None:
        raise ValueError(f"{ev.get('id', '?')}: dated event is missing start_date")
    year, month = start.year, start.month
    out: list[tuple[int, int]] = []
    while (year, month) <= (end.year, end.month):
        out.append((year, month))
        month += 1
        if month == 13:
            month = 1
            year += 1
    return out


def is_past(ev: dict, today: dt.date) -> bool:
    return last_day(ev) < today


def is_upcoming(ev: dict, today: dt.date) -> bool:
    return not is_past(ev, today)


def add_months(year: int, month: int, count: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + count
    return idx // 12, idx % 12 + 1


def ym_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def parse_ym(key: str) -> tuple[int, int]:
    year_s, month_s = key.split("-", 1)
    return int(year_s), int(month_s)


def upcoming_window(today: dt.date, events: list[dict], minimum: int = 12) -> list[tuple[int, int]]:
    """Consecutive months from the current Kuching month, at least ``minimum`` long.

    Extends further when an upcoming listed event runs later than that span.
    """
    start = (today.year, today.month)
    end = add_months(today.year, today.month, minimum - 1)
    for ev in events:
        if not is_upcoming(ev, today):
            continue
        for year_month in listed_year_months(ev):
            if year_month >= start and year_month > end:
                end = year_month
    months: list[tuple[int, int]] = []
    cursor = start
    while cursor <= end:
        months.append(cursor)
        cursor = add_months(cursor[0], cursor[1], 1)
    return months


def event_runs_in(ev: dict, year: int, month: int) -> bool:
    return (year, month) in listed_year_months(ev)


def sort_upcoming(ev: dict):
    return (ev.get("start_date") or "9999", ev["name"].lower())


def sort_past(ev: dict):
    last = last_day(ev)
    return (-last.toordinal(), ev["name"].lower())


def upcoming_in_month(events: list[dict], year: int, month: int, today: dt.date) -> list[dict]:
    items = [
        ev for ev in events
        if is_upcoming(ev, today) and event_runs_in(ev, year, month)
    ]
    return sorted(items, key=sort_upcoming)


def past_groups(events: list[dict], today: dt.date) -> list[tuple[tuple[int, int], list[dict]]]:
    """Past events grouped by last-day month, newest month first, latest first inside."""
    buckets: dict[tuple[int, int], list[dict]] = {}
    for ev in events:
        if not is_past(ev, today):
            continue
        last = last_day(ev)
        buckets.setdefault((last.year, last.month), []).append(ev)
    groups = []
    for key in sorted(buckets, reverse=True):
        groups.append((key, sorted(buckets[key], key=sort_past)))
    return groups


def primary_home_month(ev: dict, window: list[tuple[int, int]]) -> tuple[int, int] | None:
    listed = listed_year_months(ev)
    for year_month in window:
        if year_month in listed:
            return year_month
    return listed[0] if listed else None


def card_dom_id(event_id: str, year: int, month: int, primary: tuple[int, int]) -> str:
    if (year, month) == primary:
        return event_id
    return f"{event_id}--{year}-{month:02d}"
