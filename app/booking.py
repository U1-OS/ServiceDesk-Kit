"""Public and portal booking into open times, with an owner-set cancel window."""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import mailer
from .errors import PortalError
from .payments import deposit_attachment
from .security import new_token, now_iso

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

DEFAULTS = {
    "public_enabled": "true",
    "cancel_window_hours": "24",
    "reminder_hours": "24",
    "cancellation_policy": "You can cancel until the cancel window closes. After that, contact the business.",
    "noshow_policy": "A missed time may be recorded as a no-show. The business decides what happens next.",
    "deposit_cents": "0",
}


def _hours(value: str | None, default: int, limit: int) -> int:
    try:
        number = int(value if value is not None else default)
    except (TypeError, ValueError):
        return default
    return max(0, min(number, limit))


def read_policy(conn) -> dict:
    stored = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM portal_settings").fetchall()}

    def flag(key: str, default: str) -> bool:
        return stored.get(key, default).strip().lower() in {"1", "true", "yes", "on"}

    return {
        "public_enabled": flag("booking_public_enabled", DEFAULTS["public_enabled"]),
        "cancel_window_hours": _hours(stored.get("booking_cancel_window_hours"), 24, 24 * 60),
        "reminder_hours": _hours(stored.get("booking_reminder_hours"), 24, 24 * 30),
        "cancellation_policy": (stored.get("booking_cancellation_policy") or DEFAULTS["cancellation_policy"])[:1000],
        "noshow_policy": (stored.get("booking_noshow_policy") or DEFAULTS["noshow_policy"])[:1000],
        "deposit_cents": _hours(stored.get("booking_deposit_cents"), 0, 10_000_000),
    }


def save_policy(conn, payload: dict) -> dict:
    cancel = _hours(str(payload["cancel_window_hours"]), 24, 24 * 60)
    reminder = _hours(str(payload["reminder_hours"]), 24, 24 * 30)
    deposit = _hours(str(payload.get("deposit_cents", 0)), 0, 10_000_000)
    cancellation = (payload.get("cancellation_policy") or DEFAULTS["cancellation_policy"]).strip()[:1000]
    noshow = (payload.get("noshow_policy") or DEFAULTS["noshow_policy"]).strip()[:1000]
    if len(cancellation) < 8 or len(noshow) < 8:
        raise PortalError(400, "Write a short cancellation policy and a short no-show policy")
    values = {
        "booking_public_enabled": "true" if payload.get("public_enabled", True) else "false",
        "booking_cancel_window_hours": str(cancel),
        "booking_reminder_hours": str(reminder),
        "booking_cancellation_policy": cancellation,
        "booking_noshow_policy": noshow,
        "booking_deposit_cents": str(deposit),
    }
    for key, value in values.items():
        conn.execute(
            """INSERT INTO portal_settings(key, value) VALUES(?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
            (key, value),
        )
    return read_policy(conn)


def zone_for(name: str):
    try:
        return ZoneInfo(name or "UTC")
    except KeyError:
        return timezone.utc


def _start(occurrence_date: str, start_time: str, tz_name: str) -> datetime:
    try:
        day = datetime.strptime(occurrence_date, "%Y-%m-%d").date()
        hour, minute = (int(part) for part in start_time.split(":", 1))
    except ValueError as exc:
        raise PortalError(400, "Use a real date and time") from exc
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone_for(tz_name))


def cancel_blocked(start: datetime, hours: int, now: datetime | None = None) -> bool:
    moment = now or datetime.now(timezone.utc)
    deadline = start - timedelta(hours=hours)
    return moment.astimezone(timezone.utc) >= deadline.astimezone(timezone.utc)


def open_times(conn, tz_name: str, weeks: int, policy: dict | None = None) -> list[dict]:
    policy = policy or read_policy(conn)
    if not policy["public_enabled"]:
        return []
    weeks = max(1, min(int(weeks or 4), 12))
    tz = zone_for(tz_name)
    now = datetime.now(tz)
    last = (now + timedelta(days=weeks * 7)).date()
    classes = conn.execute(
        """SELECT id, title, level, weekday, start_time, duration_minutes, capacity, price_cents
           FROM classes WHERE active=1 ORDER BY weekday, start_time, id"""
    ).fetchall()
    standing = {
        row["class_id"]: row["n"]
        for row in conn.execute(
            "SELECT class_id, COUNT(*) AS n FROM enrolments WHERE status='confirmed' GROUP BY class_id"
        ).fetchall()
    }
    reserved = {
        (row["class_id"], row["occurrence_date"]): row["n"]
        for row in conn.execute(
            "SELECT class_id, occurrence_date, COUNT(*) AS n FROM bookings WHERE status='booked' GROUP BY class_id, occurrence_date"
        ).fetchall()
    }
    times = []
    for lesson in classes:
        day = now.date()
        while day <= last:
            if day.weekday() == lesson["weekday"]:
                start = _start(day.isoformat(), lesson["start_time"], tz_name)
                if start > now:
                    used = standing.get(lesson["id"], 0) + reserved.get((lesson["id"], day.isoformat()), 0)
                    remaining = int(lesson["capacity"]) - used
                    if remaining > 0:
                        times.append({
                            "class_id": lesson["id"],
                            "title": lesson["title"],
                            "level": lesson["level"],
                            "weekday": WEEKDAYS[lesson["weekday"]],
                            "occurrence_date": day.isoformat(),
                            "start_time": lesson["start_time"],
                            "duration_minutes": lesson["duration_minutes"],
                            "capacity": lesson["capacity"],
                            "remaining": remaining,
                            "price_cents": lesson["price_cents"],
                        })
            day += timedelta(days=1)
    return times


def _lesson(conn, class_id: int):
    lesson = conn.execute("SELECT * FROM classes WHERE id=? AND active=1", (class_id,)).fetchone()
    if not lesson:
        raise PortalError(404, "That time is not available")
    return lesson


def _remaining(conn, class_id: int, occurrence_date: str, capacity: int) -> int:
    standing = conn.execute(
        "SELECT COUNT(*) AS n FROM enrolments WHERE class_id=? AND status='confirmed'",
        (class_id,),
    ).fetchone()["n"]
    reserved = conn.execute(
        "SELECT COUNT(*) AS n FROM bookings WHERE class_id=? AND occurrence_date=? AND status='booked'",
        (class_id, occurrence_date),
    ).fetchone()["n"]
    return int(capacity) - int(standing) - int(reserved)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _queue_messages(conn, settings, policy: dict, booking: dict, lesson: dict, *, kind: str, when: datetime, token: str | None) -> None:
    when_text = f"{booking['occurrence_date']} {lesson['start_time']}"
    policy_text = policy["cancellation_policy"]
    window = policy["cancel_window_hours"]
    verb = {"booking_confirmation": "confirmed", "booking_reminder": "coming up", "booking_cancellation": "cancelled"}[kind]
    lines = [
        f"{lesson['title']} is {verb} for {when_text}.",
        f"Cancel window: {window} hours before the start.",
        policy_text,
        policy["noshow_policy"],
    ]
    if booking.get("deposit_cents"):
        amount = f"{booking['deposit_cents'] / 100:.2f}"
        lines.append(f"Deposit due: {amount} {settings.currency}.")
        if booking.get("payment_url"):
            lines.append(f"Payment link: {booking['payment_url']}")
        if booking.get("payment_note"):
            lines.append(booking["payment_note"])
    if token and kind == "booking_confirmation":
        lines.append(f"Cancellation code: {token}")
    body = "\n".join(lines)
    subject = {
        "booking_confirmation": f"Confirmed: {lesson['title']}",
        "booking_reminder": f"Reminder: {lesson['title']}",
        "booking_cancellation": f"Cancelled: {lesson['title']}",
    }[kind]
    email = (booking.get("guest_email") or "").strip()
    phone = (booking.get("guest_phone") or "").strip()
    if email:
        mailer.enqueue(
            conn, channel="email", kind=kind, to_address=email, subject=subject, body=body,
            booking_id=booking["id"], scheduled_for=when.astimezone(timezone.utc).isoformat(),
        )
    if phone:
        mailer.enqueue(
            conn, channel="sms", kind=kind, to_address=phone, subject="", body=body[:500],
            booking_id=booking["id"], scheduled_for=when.astimezone(timezone.utc).isoformat(),
        )
    if kind == "booking_confirmation":
        remind_at = _start(booking["occurrence_date"], lesson["start_time"], settings.timezone) - timedelta(hours=policy["reminder_hours"])
        now = datetime.now(timezone.utc)
        if remind_at.astimezone(timezone.utc) < now:
            remind_at = now
        reminder = "\n".join([
            f"Reminder: {lesson['title']} on {when_text}.",
            f"Cancel window: {window} hours before the start.",
            policy_text,
        ])
        if email:
            mailer.enqueue(
                conn, channel="email", kind="booking_reminder", to_address=email,
                subject=f"Reminder: {lesson['title']}", body=reminder, booking_id=booking["id"],
                scheduled_for=remind_at.astimezone(timezone.utc).isoformat(),
            )
        if phone:
            mailer.enqueue(
                conn, channel="sms", kind="booking_reminder", to_address=phone, subject="",
                body=reminder[:500], booking_id=booking["id"],
                scheduled_for=remind_at.astimezone(timezone.utc).isoformat(),
            )


def _public_view(row: dict, lesson: dict | None = None) -> dict:
    payload = {
        "id": row["id"],
        "class_id": row["class_id"],
        "occurrence_date": row["occurrence_date"],
        "participant_id": row["participant_id"],
        "family_id": row["family_id"],
        "guest_name": row["guest_name"],
        "guest_email": row["guest_email"],
        "guest_phone": row["guest_phone"],
        "status": row["status"],
        "deposit_cents": row["deposit_cents"],
        "payment_url": row["payment_url"],
        "payment_note": row["payment_note"],
        "created_at": row["created_at"],
        "cancelled_at": row["cancelled_at"],
    }
    if lesson:
        payload["title"] = lesson["title"]
        payload["start_time"] = lesson["start_time"]
    return payload


def create_booking(
    conn,
    settings,
    *,
    class_id: int,
    occurrence_date: str,
    name: str,
    email: str,
    phone: str,
    participant_id: int | None,
    family_id: int | None,
    enforce_public: bool,
) -> dict:
    policy = read_policy(conn)
    if enforce_public and not policy["public_enabled"]:
        raise PortalError(403, "Public booking is turned off")
    lesson = _lesson(conn, class_id)
    start = _start(occurrence_date, lesson["start_time"], settings.timezone)
    if start <= datetime.now(zone_for(settings.timezone)):
        raise PortalError(400, "That time has already started")
    if start.date().weekday() != lesson["weekday"]:
        raise PortalError(400, "That date does not match this time")
    horizon = datetime.now(zone_for(settings.timezone)) + timedelta(days=12 * 7)
    if start > horizon:
        raise PortalError(400, "That date is too far ahead")
    email = email.strip().lower()
    if enforce_public:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        recent = conn.execute(
            "SELECT COUNT(*) AS n FROM bookings WHERE guest_email=? AND created_at>?",
            (email, cutoff),
        ).fetchone()["n"]
        if recent >= 5:
            raise PortalError(429, "Please wait before booking again")
    if _remaining(conn, class_id, occurrence_date, lesson["capacity"]) <= 0:
        raise PortalError(409, "That time is full")
    if participant_id is not None:
        taken = conn.execute(
            """SELECT id FROM bookings
               WHERE class_id=? AND occurrence_date=? AND participant_id=? AND status='booked'""",
            (class_id, occurrence_date, participant_id),
        ).fetchone()
        if taken:
            raise PortalError(409, "That person already has this time")
    if email:
        taken = conn.execute(
            """SELECT id FROM bookings
               WHERE class_id=? AND occurrence_date=? AND guest_email=? AND status='booked'""",
            (class_id, occurrence_date, email),
        ).fetchone()
        if taken:
            raise PortalError(409, "That email already has this time")
    deposit_cents, payment_url, payment_note = deposit_attachment(settings, policy["deposit_cents"])
    token = new_token(32)
    from .db import Conflict
    try:
        booking_id = conn.execute(
            """INSERT INTO bookings(class_id,occurrence_date,participant_id,family_id,guest_name,guest_email,guest_phone,
                   status,cancel_token_hash,deposit_cents,payment_url,payment_note,created_at)
               VALUES(?,?,?,?,?,?,?,'booked',?,?,?,?,?)""",
            (class_id, occurrence_date, participant_id, family_id, name.strip(), email, phone.strip(),
             _token_hash(token), deposit_cents, payment_url, payment_note, now_iso()),
        ).lastrowid
    except Conflict as exc:
        raise PortalError(409, "That time is full") from exc
    if _remaining(conn, class_id, occurrence_date, lesson["capacity"]) < 0:
        raise PortalError(409, "That time is full")
    row = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    view = _public_view(row, lesson)
    _queue_messages(conn, settings, policy, view, lesson, kind="booking_confirmation", when=datetime.now(timezone.utc), token=token)
    view["cancel_token"] = token
    view["cancel_window_hours"] = policy["cancel_window_hours"]
    return view


def list_bookings(conn, *, role: str, user_id: int) -> list[dict]:
    if role == "family":
        rows = conn.execute(
            """SELECT b.*, c.title, c.start_time, p.first_name, p.last_name
               FROM bookings b
               JOIN classes c ON c.id=b.class_id
               LEFT JOIN participants p ON p.id=b.participant_id
               WHERE b.family_id=? OR p.family_id=?
               ORDER BY b.occurrence_date, c.start_time, b.id""",
            (user_id, user_id),
        ).fetchall()
    elif role == "staff":
        rows = conn.execute(
            """SELECT b.*, c.title, c.start_time, p.first_name, p.last_name
               FROM bookings b
               JOIN classes c ON c.id=b.class_id
               LEFT JOIN participants p ON p.id=b.participant_id
               WHERE c.instructor_id=?
               ORDER BY b.occurrence_date, c.start_time, b.id""",
            (user_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT b.*, c.title, c.start_time, p.first_name, p.last_name
               FROM bookings b
               JOIN classes c ON c.id=b.class_id
               LEFT JOIN participants p ON p.id=b.participant_id
               ORDER BY b.occurrence_date DESC, b.id DESC"""
        ).fetchall()
    items = []
    for row in rows:
        item = _public_view(row)
        item["title"] = row["title"]
        item["start_time"] = row["start_time"]
        item["first_name"] = row["first_name"] or ""
        item["last_name"] = row["last_name"] or ""
        items.append(item)
    return items


def _load(conn, booking_id: int):
    row = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    if not row:
        raise PortalError(404, "Booking not found")
    return row


def _owns(conn, row, user: dict) -> bool:
    if user["role"] in {"owner", "manager"}:
        return True
    if user["role"] == "family":
        if row["family_id"] == user["id"]:
            return True
        if row["participant_id"]:
            person = conn.execute("SELECT family_id FROM participants WHERE id=?", (row["participant_id"],)).fetchone()
            return bool(person and person["family_id"] == user["id"])
        return False
    if user["role"] == "staff":
        lesson = conn.execute("SELECT instructor_id FROM classes WHERE id=?", (row["class_id"],)).fetchone()
        return bool(lesson and lesson["instructor_id"] == user["id"])
    return False


def cancel_booking(conn, settings, booking_id: int, user: dict) -> dict:
    row = _load(conn, booking_id)
    if not _owns(conn, row, user):
        raise PortalError(404, "Booking not found")
    if row["status"] != "booked":
        raise PortalError(409, "Only a booked time can be cancelled")
    lesson = conn.execute("SELECT * FROM classes WHERE id=?", (row["class_id"],)).fetchone()
    if user["role"] == "family":
        start = _start(row["occurrence_date"], lesson["start_time"], settings.timezone)
        policy = read_policy(conn)
        if cancel_blocked(start, policy["cancel_window_hours"]):
            raise PortalError(409, "The cancel window has closed")
    return _mark_cancelled(conn, settings, row, lesson)


def cancel_with_token(conn, settings, token: str) -> dict:
    if not token:
        raise PortalError(404, "Booking not found")
    row = conn.execute("SELECT * FROM bookings WHERE cancel_token_hash=?", (_token_hash(token),)).fetchone()
    if not row:
        raise PortalError(404, "Booking not found")
    if row["status"] != "booked":
        raise PortalError(409, "Only a booked time can be cancelled")
    lesson = conn.execute("SELECT * FROM classes WHERE id=?", (row["class_id"],)).fetchone()
    policy = read_policy(conn)
    start = _start(row["occurrence_date"], lesson["start_time"], settings.timezone)
    if cancel_blocked(start, policy["cancel_window_hours"]):
        raise PortalError(409, "The cancel window has closed")
    return _mark_cancelled(conn, settings, row, lesson)


def _mark_cancelled(conn, settings, row, lesson) -> dict:
    mailer.skip_queued(conn, row["id"], "Booking was cancelled before this message was sent.")
    conn.execute(
        "UPDATE bookings SET status='cancelled', cancelled_at=? WHERE id=?",
        (now_iso(), row["id"]),
    )
    updated = conn.execute("SELECT * FROM bookings WHERE id=?", (row["id"],)).fetchone()
    policy = read_policy(conn)
    view = _public_view(updated, lesson)
    _queue_messages(conn, settings, policy, view, lesson, kind="booking_cancellation", when=datetime.now(timezone.utc), token=None)
    return view


def set_outcome(conn, booking_id: int, user: dict, status: str) -> dict:
    if status not in {"no_show", "attended"}:
        raise PortalError(400, "Unknown booking outcome")
    row = _load(conn, booking_id)
    if user["role"] == "family" or not _owns(conn, row, user):
        raise PortalError(404, "Booking not found")
    if row["status"] not in {"booked", "attended", "no_show"}:
        raise PortalError(409, "That booking can no longer be updated")
    if row["status"] == status:
        lesson = conn.execute("SELECT title, start_time FROM classes WHERE id=?", (row["class_id"],)).fetchone()
        view = _public_view(row, lesson)
        return view
    conn.execute("UPDATE bookings SET status=? WHERE id=?", (status, booking_id))
    updated = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    lesson = conn.execute("SELECT title, start_time FROM classes WHERE id=?", (row["class_id"],)).fetchone()
    return _public_view(updated, lesson)
