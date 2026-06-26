"""
app/utils/date_utils.py
─────────────────────────────────────────────
Date/time helpers used throughout the app.
All dates are in local time; no timezone gymnastics for MVP.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Generator

from dateutil import parser as dateutil_parser


# ── Current time helpers ──────────────────────────────────────────────────────

def today_str() -> str:
    """Return today as ISO 8601 date string: '2026-06-26'"""
    return date.today().isoformat()


def now_dt() -> datetime:
    """Current local datetime."""
    return datetime.now()


def now_str() -> str:
    """Current timestamp as ISO string: '2026-06-26T14:30:00'"""
    return datetime.now().isoformat(timespec="seconds")


# ── Parsing ───────────────────────────────────────────────────────────────────

def parse_date_str(text: str) -> date | None:
    """
    Parse a date from natural language or ISO format.
    Returns None if parsing fails.

    Examples:
        "today"          → today
        "yesterday"      → today - 1
        "2 days ago"     → today - 2
        "last Monday"    → last Monday
        "June 20"        → June 20 (current year)
        "2026-06-15"     → date(2026, 6, 15)
        "15/06/2026"     → date(2026, 6, 15)
    """
    if not text:
        return None

    text_lower = text.lower().strip()
    today = date.today()

    # Relative keywords
    if text_lower in ("today", "now"):
        return today
    if text_lower in ("yesterday", "yday"):
        return today - timedelta(days=1)
    if text_lower == "tomorrow":
        return today + timedelta(days=1)

    # "N days ago"
    import re
    match = re.search(r"(\d+)\s*days?\s*ago", text_lower)
    if match:
        return today - timedelta(days=int(match.group(1)))

    # "last weekday"
    weekdays = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    for i, day in enumerate(weekdays):
        if f"last {day}" in text_lower or text_lower == day:
            diff = (today.weekday() - i) % 7 or 7
            return today - timedelta(days=diff)

    # "this week" → Monday of current week
    if "this week" in text_lower:
        return today - timedelta(days=today.weekday())

    # Fallback: try dateutil
    try:
        dt = dateutil_parser.parse(text, default=datetime(today.year, today.month, today.day))
        return dt.date()
    except (ValueError, OverflowError):
        return None


def parse_datetime_str(text: str) -> datetime | None:
    """Parse a datetime from text; returns None on failure."""
    try:
        return dateutil_parser.parse(text)
    except (ValueError, OverflowError):
        return None


# ── Formatting ────────────────────────────────────────────────────────────────

def format_date(d: date, style: str = "medium") -> str:
    """
    Format a date for display.

    style:
        "short"   → "26/06"
        "medium"  → "Jun 26, 2026"   (default)
        "long"    → "Friday, June 26, 2026"
        "iso"     → "2026-06-26"
        "relative" → "Today" / "Yesterday" / "2 days ago" / "Jun 26"
    """
    today = date.today()

    if style == "relative":
        delta = (today - d).days
        if delta == 0:
            return "Today"
        elif delta == 1:
            return "Yesterday"
        elif delta <= 6:
            return f"{delta} days ago"
        else:
            return d.strftime("%b %d")

    fmt_map = {
        "short":  "%d/%m",
        "medium": "%b %d, %Y",
        "long":   "%A, %B %d, %Y",
        "iso":    "%Y-%m-%d",
    }
    return d.strftime(fmt_map.get(style, "%b %d, %Y"))


def format_time(dt: datetime) -> str:
    """Format time as '2:30 PM'."""
    return dt.strftime("%I:%M %p").lstrip("0")


def format_datetime(dt: datetime) -> str:
    """Format as 'Jun 26, 2:30 PM'."""
    return dt.strftime("%b %d, %I:%M %p").lstrip("0")


# ── Date ranges ───────────────────────────────────────────────────────────────

def date_range(start: date, end: date) -> Generator[date, None, None]:
    """Yield each date from start to end (inclusive)."""
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def week_range(reference: date | None = None) -> tuple[date, date]:
    """Return (Monday, Sunday) of the week containing `reference`."""
    ref = reference or date.today()
    monday = ref - timedelta(days=ref.weekday())
    sunday = monday + timedelta(days=6)
    return monday, sunday


def month_range(year: int | None = None, month: int | None = None) -> tuple[date, date]:
    """Return (first_day, last_day) of a month."""
    import calendar
    today = date.today()
    y = year or today.year
    m = month or today.month
    last_day = calendar.monthrange(y, m)[1]
    return date(y, m, 1), date(y, m, last_day)


def last_n_days(n: int) -> tuple[date, date]:
    """Return (start, end) for the last N days including today."""
    end = date.today()
    start = end - timedelta(days=n - 1)
    return start, end


def days_between(d1: date, d2: date) -> int:
    """Absolute number of days between two dates."""
    return abs((d2 - d1).days)


def meal_time_label() -> str:
    """
    Return the most likely meal type based on current hour.
    Used as a default when the user doesn't specify.
    """
    hour = datetime.now().hour
    if 5 <= hour < 11:
        return "breakfast"
    elif 11 <= hour < 15:
        return "lunch"
    elif 15 <= hour < 18:
        return "snack"
    else:
        return "dinner"
