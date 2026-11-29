"""iCalendar (.ics) output: a private subscribe feed and single-booking downloads.

Google Calendar, Apple Calendar and Outlook can all subscribe to the feed URL,
so bookings show up next to everything else without a two-way sync to break.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .booking import _start


def _escape(value: str) -> str:
    return (value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _fold(line: str) -> str:
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line
    parts, current = [], b""
    for ch in line:
        piece = ch.encode("utf-8")
        if len(current) + len(piece) > 74:
            parts.append(current.decode("utf-8"))
            current = b""
        current += piece
    parts.append(current.decode("utf-8"))
    return "\r\n ".join(parts)


def event(row: dict, *, tz_name: str, business: str, host: str) -> list[str]:
    start = _start(row["occurrence_date"], row["start_time"], tz_name)
    end = start + timedelta(minutes=int(row.get("duration_minutes") or 60))
    who = f"{row.get('first_name') or row.get('guest_name') or ''} {row.get('last_name') or ''}".strip()
    summary = f"{row['title']}" + (f" · {who}" if who else "")
    status = "CANCELLED" if row.get("status") == "cancelled" else "CONFIRMED"
    return [
        "BEGIN:VEVENT",
        f"UID:booking-{row['id']}@{host}",
        f"DTSTAMP:{_stamp(datetime.now(timezone.utc))}",
        f"DTSTART:{_stamp(start)}",
        f"DTEND:{_stamp(end)}",
        f"SUMMARY:{_escape(summary)}",
        f"ORGANIZER;CN={_escape(business)}:mailto:noreply@{host}",
        f"STATUS:{status}",
        "END:VEVENT",
    ]


def calendar(rows: list[dict], *, tz_name: str, business: str, host: str) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ServiceDesk Kit//Portal//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{_escape(business)}", "REFRESH-INTERVAL;VALUE=DURATION:PT1H"]
    for row in rows:
        lines.extend(event(row, tz_name=tz_name, business=business, host=host))
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
