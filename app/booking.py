"""Public and portal booking into open times, with an owner-set cancel window."""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import mailer
from .errors import PortalError
from .i18n import t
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
    "waitlist_auto": "true",
    "waitlist_claim_minutes": "120",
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
        "waitlist_auto": flag("booking_waitlist_auto", DEFAULTS["waitlist_auto"]),
        "waitlist_claim_minutes": max(10, _hours(stored.get("booking_waitlist_claim_minutes"), 120, 60 * 48)),
    }


def save_policy(conn, payload: dict) -> dict:
    cancel = _hours(str(payload["cancel_window_hours"]), 24, 24 * 60)
    reminder = _hours(str(payload["reminder_hours"]), 24, 24 * 30)
    deposit = _hours(str(payload.get("deposit_cents", 0)), 0, 10_000_000)
    cancellation = (payload.get("cancellation_policy") or DEFAULTS["cancellation_policy"]).strip()[:1000]
    noshow = (payload.get("noshow_policy") or DEFAULTS["noshow_policy"]).strip()[:1000]
    if len(cancellation) < 8 or len(noshow) < 8:
        raise PortalError(400, t("error.policyShort"))
    values = {
        "booking_public_enabled": "true" if payload.get("public_enabled", True) else "false",
        "booking_cancel_window_hours": str(cancel),
        "booking_reminder_hours": str(reminder),
        "booking_cancellation_policy": cancellation,
        "booking_noshow_policy": noshow,
        "booking_deposit_cents": str(deposit),
        "booking_waitlist_auto": "true" if payload.get("waitlist_auto", True) else "false",
        "booking_waitlist_claim_minutes": str(max(10, _hours(str(payload.get("waitlist_claim_minutes", 120)), 120, 60 * 48))),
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
        raise PortalError(400, t("error.realDate")) from exc
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone_for(tz_name))


def cancel_blocked(start: datetime, hours: int, now: datetime | None = None) -> bool:
    moment = now or datetime.now(timezone.utc)
    deadline = start - timedelta(hours=hours)
    return moment.astimezone(timezone.utc) >= deadline.astimezone(timezone.utc)


def closed_days(conn) -> set[str]:
    return {row["day"] for row in conn.execute("SELECT day FROM closed_days").fetchall()}


def live_holds(conn, *, class_id: int | None = None, occurrence_date: str | None = None, exclude: int | None = None) -> dict:
    """Seats held for a waitlisted client who has a claim link that has not run out yet."""
    rows = conn.execute(
        "SELECT id, class_id, occurrence_date FROM visit_waitlist WHERE status='offered' AND offer_expires_at>?",
        (now_iso(),),
    ).fetchall()
    held: dict = {}
    for row in rows:
        if exclude is not None and int(row["id"]) == int(exclude):
            continue
        if class_id is not None and (int(row["class_id"]) != int(class_id) or row["occurrence_date"] != occurrence_date):
            continue
        key = (row["class_id"], row["occurrence_date"])
        held[key] = held.get(key, 0) + 1
    return held


def open_times(conn, tz_name: str, weeks: int, policy: dict | None = None, include_full: bool = False) -> list[dict]:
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
    held = live_holds(conn)
    shut = closed_days(conn)
    times = []
    for lesson in classes:
        day = now.date()
        while day <= last:
            if day.weekday() == lesson["weekday"] and day.isoformat() not in shut:
                start = _start(day.isoformat(), lesson["start_time"], tz_name)
                if start > now:
                    key = (lesson["id"], day.isoformat())
                    used = standing.get(lesson["id"], 0) + reserved.get(key, 0) + held.get(key, 0)
                    remaining = max(0, int(lesson["capacity"]) - used)
                    if remaining > 0 or include_full:
                        times.append({
                            "class_id": lesson["id"],
                            "title": lesson["title"],
                            "level": lesson["level"],
                            "weekday": WEEKDAYS[lesson["weekday"]],
                            "occurrence_date": day.isoformat(),
                            "starts_at": start.astimezone(timezone.utc).isoformat(),
                            "start_time": lesson["start_time"],
                            "duration_minutes": lesson["duration_minutes"],
                            "capacity": lesson["capacity"],
                            "remaining": remaining,
                            "price_cents": lesson["price_cents"],
                            "full": remaining <= 0,
                        })
            day += timedelta(days=1)
    return times


def _lesson(conn, class_id: int):
    lesson = conn.execute("SELECT * FROM classes WHERE id=? AND active=1", (class_id,)).fetchone()
    if not lesson:
        raise PortalError(404, t("error.timeUnavailable"))
    return lesson


def _remaining(conn, class_id: int, occurrence_date: str, capacity: int, hold_id: int | None = None) -> int:
    standing = conn.execute(
        "SELECT COUNT(*) AS n FROM enrolments WHERE class_id=? AND status='confirmed'",
        (class_id,),
    ).fetchone()["n"]
    reserved = conn.execute(
        "SELECT COUNT(*) AS n FROM bookings WHERE class_id=? AND occurrence_date=? AND status='booked'",
        (class_id, occurrence_date),
    ).fetchone()["n"]
    held = sum(live_holds(conn, class_id=class_id, occurrence_date=occurrence_date, exclude=hold_id).values())
    return int(capacity) - int(standing) - int(reserved) - held


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _queue_messages(conn, settings, policy: dict, booking: dict, lesson: dict, *, kind: str, when: datetime, token: str | None) -> None:
    when_text = f"{booking['occurrence_date']} {lesson['start_time']}"
    policy_text = policy["cancellation_policy"]
    window = policy["cancel_window_hours"]
    verb = t(f"mail.verb.{kind}")
    lines = [
        t("mail.body.status", title=lesson["title"], state=verb, when=when_text),
        t("mail.body.window", hours=window),
        policy_text,
        policy["noshow_policy"],
    ]
    if booking.get("deposit_cents") and booking.get("deposit_due_cents", booking["deposit_cents"]) > 0:
        amount = f"{booking['deposit_due_cents'] / 100:.2f}" if "deposit_due_cents" in booking else f"{booking['deposit_cents'] / 100:.2f}"
        lines.append(t("mail.body.deposit", amount=amount, currency=settings.currency))
        if booking.get("payment_url"):
            lines.append(t("mail.body.link", url=booking["payment_url"]))
        if booking.get("payment_note"):
            lines.append(booking["payment_note"])
    if token and kind == "booking_confirmation":
        link = manage_link(settings, token)
        if link:
            lines.append(t("mail.body.manage", url=link))
        lines.append(t("mail.body.code", code=token))
    body = "\n".join(lines)
    subject = t(f"mail.subject.{kind}", title=lesson["title"])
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


def manage_link(settings, token: str) -> str:
    """A no-login link to move or cancel one booking. The secret rides in the #fragment, so it never reaches logs."""
    base = (getattr(settings, "public_url", "") or "").rstrip("/")
    return f"{base}/manage#{token}" if base and token else ""


def _deposit_pay_link(settings, booking_id: int) -> str:
    if not getattr(settings, "stripe_checkout_enabled", False):
        return ""
    base = (getattr(settings, "public_url", "") or "").rstrip("/")
    if not base:
        return ""
    token = hmac.new(settings.session_secret.encode(), f"pay-deposit:{booking_id}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{base}/pay/deposit/{booking_id}?k={token}"


def deposit_paid_cents(conn, booking_id: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) AS paid FROM payments WHERE booking_id=? AND kind='deposit' AND voided_at IS NULL",
        (booking_id,),
    ).fetchone()
    return int((row or {}).get("paid") or 0)


def _deposit_paid_map(conn, booking_ids: list[int]) -> dict[int, int]:
    if not booking_ids:
        return {}
    marks = ",".join("?" for _ in booking_ids)
    rows = conn.execute(
        f"""SELECT booking_id, COALESCE(SUM(amount_cents), 0) AS paid
            FROM payments
            WHERE booking_id IN ({marks}) AND kind='deposit' AND voided_at IS NULL
            GROUP BY booking_id""",
        tuple(booking_ids),
    ).fetchall()
    return {int(row["booking_id"]): int(row["paid"] or 0) for row in rows}


def _with_deposit_status(view: dict, paid: int) -> dict:
    required = int(view.get("deposit_cents") or 0)
    due = max(0, required - paid)
    view["deposit_paid_cents"] = paid
    view["deposit_due_cents"] = due
    if required > 0 and due == 0:
        view["payment_url"] = ""
    return view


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
    hold_id: int | None = None,
    deposit_already_paid: int = 0,
    override_deposit_cents: int | None = None,
) -> dict:
    policy = read_policy(conn)
    if enforce_public and not policy["public_enabled"]:
        raise PortalError(403, t("error.publicOff"))
    lesson = _lesson(conn, class_id)
    start = _start(occurrence_date, lesson["start_time"], settings.timezone)
    if start <= datetime.now(zone_for(settings.timezone)):
        raise PortalError(400, t("error.alreadyStarted"))
    if start.date().weekday() != lesson["weekday"]:
        raise PortalError(400, t("error.wrongWeekday"))
    if occurrence_date in closed_days(conn):
        raise PortalError(409, t("error.dayClosed"))
    horizon = datetime.now(zone_for(settings.timezone)) + timedelta(days=12 * 7)
    if start > horizon:
        raise PortalError(400, t("error.tooFar"))
    email = email.strip().lower()
    if enforce_public:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        recent = conn.execute(
            "SELECT COUNT(*) AS n FROM bookings WHERE guest_email=? AND created_at>?",
            (email, cutoff),
        ).fetchone()["n"]
        if recent >= 5:
            raise PortalError(429, t("error.bookWait"))
    if _remaining(conn, class_id, occurrence_date, lesson["capacity"], hold_id) <= 0:
        raise PortalError(409, t("error.timeFull"))
    if participant_id is not None:
        taken = conn.execute(
            """SELECT id FROM bookings
               WHERE class_id=? AND occurrence_date=? AND participant_id=? AND status='booked'""",
            (class_id, occurrence_date, participant_id),
        ).fetchone()
        if taken:
            raise PortalError(409, t("error.alreadyPerson"))
    if email:
        taken = conn.execute(
            """SELECT id FROM bookings
               WHERE class_id=? AND occurrence_date=? AND guest_email=? AND status='booked'""",
            (class_id, occurrence_date, email),
        ).fetchone()
        if taken:
            raise PortalError(409, t("error.alreadyEmail"))
    req_deposit = policy["deposit_cents"] if override_deposit_cents is None else override_deposit_cents
    deposit_cents, payment_url, payment_note = deposit_attachment(settings, req_deposit)
    if deposit_already_paid >= deposit_cents and deposit_cents > 0:
        payment_url, payment_note = "", ""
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
        raise PortalError(409, t("error.timeFull")) from exc
    if _remaining(conn, class_id, occurrence_date, lesson["capacity"], hold_id) < 0:
        raise PortalError(409, t("error.timeFull"))
    if deposit_cents > deposit_already_paid and not payment_url:
        auto_url = _deposit_pay_link(settings, booking_id)
        if auto_url:
            conn.execute("UPDATE bookings SET payment_url=? WHERE id=?", (auto_url, booking_id))
    row = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    view = _with_deposit_status(_public_view(row, lesson), deposit_already_paid)
    _queue_messages(conn, settings, policy, view, lesson, kind="booking_confirmation", when=datetime.now(timezone.utc), token=token)
    view["cancel_token"] = token
    view["manage_url"] = manage_link(settings, token)
    view["cancel_window_hours"] = policy["cancel_window_hours"]
    return view


def list_bookings(conn, *, role: str, user_id: int, tz_name: str = "UTC") -> list[dict]:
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
    paid_by_booking = _deposit_paid_map(conn, [int(row["id"]) for row in rows])
    items = []
    for row in rows:
        item = _with_deposit_status(_public_view(row), paid_by_booking.get(int(row["id"]), 0))
        item["title"] = row["title"]
        item["start_time"] = row["start_time"]
        try:
            item["starts_at"] = _start(row["occurrence_date"], row["start_time"], tz_name).astimezone(timezone.utc).isoformat()
        except PortalError:
            item["starts_at"] = ""
        item["first_name"] = row["first_name"] or ""
        item["last_name"] = row["last_name"] or ""
        items.append(item)
    return items


def _load(conn, booking_id: int):
    row = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    if not row:
        raise PortalError(404, t("error.bookingMissing"))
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
        raise PortalError(404, t("error.bookingMissing"))
    if row["status"] != "booked":
        raise PortalError(409, t("error.cancelBooked"))
    lesson = conn.execute("SELECT * FROM classes WHERE id=?", (row["class_id"],)).fetchone()
    if user["role"] == "family":
        start = _start(row["occurrence_date"], lesson["start_time"], settings.timezone)
        policy = read_policy(conn)
        if cancel_blocked(start, policy["cancel_window_hours"]):
            raise PortalError(409, t("error.cancelClosed"))
    return _mark_cancelled(conn, settings, row, lesson)


def cancel_with_token(conn, settings, token: str) -> dict:
    if not token:
        raise PortalError(404, t("error.bookingMissing"))
    row = conn.execute("SELECT * FROM bookings WHERE cancel_token_hash=?", (_token_hash(token),)).fetchone()
    if not row:
        raise PortalError(404, t("error.bookingMissing"))
    if row["status"] != "booked":
        raise PortalError(409, t("error.cancelBooked"))
    lesson = conn.execute("SELECT * FROM classes WHERE id=?", (row["class_id"],)).fetchone()
    policy = read_policy(conn)
    start = _start(row["occurrence_date"], lesson["start_time"], settings.timezone)
    if cancel_blocked(start, policy["cancel_window_hours"]):
        raise PortalError(409, t("error.cancelClosed"))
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
        raise PortalError(400, t("error.unknownOutcome"))
    row = _load(conn, booking_id)
    if user["role"] == "family" or not _owns(conn, row, user):
        raise PortalError(404, t("error.bookingMissing"))
    if row["status"] not in {"booked", "attended", "no_show"}:
        raise PortalError(409, t("error.bookingFrozen"))
    if row["status"] == status:
        lesson = conn.execute("SELECT title, start_time FROM classes WHERE id=?", (row["class_id"],)).fetchone()
        view = _public_view(row, lesson)
        return view
    conn.execute("UPDATE bookings SET status=? WHERE id=?", (status, booking_id))
    updated = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    lesson = conn.execute("SELECT title, start_time FROM classes WHERE id=?", (row["class_id"],)).fetchone()
    return _public_view(updated, lesson)


def _move(conn, settings, row, *, class_id: int, occurrence_date: str) -> dict:
    if row["status"] != "booked":
        raise PortalError(409, t("error.cancelBooked"))
    if int(class_id) == int(row["class_id"]) and occurrence_date == row["occurrence_date"]:
        raise PortalError(409, t("error.sameTime"))
    # Free the old seat first so a move inside the same full time still works.
    already_paid = deposit_paid_cents(conn, row["id"])
    mailer.skip_queued(conn, row["id"], "Booking was moved to another time.")
    conn.execute("UPDATE bookings SET status='cancelled', cancelled_at=? WHERE id=?", (now_iso(), row["id"]))
    created = create_booking(
        conn, settings, class_id=class_id, occurrence_date=occurrence_date, name=row["guest_name"],
        email=row["guest_email"], phone=row["guest_phone"], participant_id=row["participant_id"],
        family_id=row["family_id"], enforce_public=False,
        deposit_already_paid=already_paid,
        override_deposit_cents=int(row["deposit_cents"] or 0) if already_paid > 0 else None,
    )
    conn.execute("UPDATE bookings SET rescheduled_from=? WHERE id=?", (row["id"], created["id"]))
    conn.execute("UPDATE payments SET booking_id=? WHERE booking_id=? AND invoice_id IS NULL", (created["id"], row["id"]))
    created["rescheduled_from"] = row["id"]
    return _with_deposit_status(created, deposit_paid_cents(conn, created["id"]))


def reschedule_booking(conn, settings, booking_id: int, user: dict, *, class_id: int, occurrence_date: str) -> dict:
    row = _load(conn, booking_id)
    if not _owns(conn, row, user):
        raise PortalError(404, t("error.bookingMissing"))
    if user["role"] == "family":
        lesson = conn.execute("SELECT * FROM classes WHERE id=?", (row["class_id"],)).fetchone()
        start = _start(row["occurrence_date"], lesson["start_time"], settings.timezone)
        if cancel_blocked(start, read_policy(conn)["cancel_window_hours"]):
            raise PortalError(409, t("error.rescheduleClosed"))
    return _move(conn, settings, row, class_id=class_id, occurrence_date=occurrence_date)


def reschedule_with_token(conn, settings, token: str, *, class_id: int, occurrence_date: str) -> dict:
    row = conn.execute("SELECT * FROM bookings WHERE cancel_token_hash=?", (_token_hash(token or ""),)).fetchone()
    if not row:
        raise PortalError(404, t("error.bookingMissing"))
    lesson = conn.execute("SELECT * FROM classes WHERE id=?", (row["class_id"],)).fetchone()
    start = _start(row["occurrence_date"], lesson["start_time"], settings.timezone)
    if cancel_blocked(start, read_policy(conn)["cancel_window_hours"]):
        raise PortalError(409, t("error.rescheduleClosed"))
    return _move(conn, settings, row, class_id=class_id, occurrence_date=occurrence_date)


def queue_review_request(conn, booking_id: int, *, business: str, review_link: str, delay_hours: int) -> bool:
    """After a visit is marked attended, ask once for a review (email and/or text)."""
    if not review_link:
        return False
    row = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    if not row or row.get("review_requested_at") or row["status"] != "attended":
        return False
    email = (row.get("guest_email") or "").strip()
    phone = (row.get("guest_phone") or "").strip()
    if not email and not phone:
        return False
    when = (datetime.now(timezone.utc) + timedelta(hours=delay_hours)).isoformat()
    body = t("mail.body.review", business=business, link=review_link)
    subject = t("mail.subject.review_request", business=business)
    if email:
        mailer.enqueue(conn, channel="email", kind="review_request", to_address=email, subject=subject, body=body,
                       booking_id=booking_id, scheduled_for=when)
    if phone:
        mailer.enqueue(conn, channel="sms", kind="review_request", to_address=phone, subject="", body=body[:500],
                       booking_id=booking_id, scheduled_for=when)
    conn.execute("UPDATE bookings SET review_requested_at=? WHERE id=?", (now_iso(), booking_id))
    return True


def manage_view(conn, settings, token: str, tz_name: str) -> dict:
    """What a guest sees behind their manage link: the booking, the policy, and whether it can still change."""
    row = conn.execute("SELECT * FROM bookings WHERE cancel_token_hash=?", (_token_hash(token or ""),)).fetchone()
    if not row:
        raise PortalError(404, t("error.bookingMissing"))
    lesson = conn.execute("SELECT * FROM classes WHERE id=?", (row["class_id"],)).fetchone()
    policy = read_policy(conn)
    start = _start(row["occurrence_date"], lesson["start_time"], tz_name)
    deadline = start - timedelta(hours=policy["cancel_window_hours"])
    now = datetime.now(timezone.utc)
    started = start.astimezone(timezone.utc) <= now
    can_change = row["status"] == "booked" and not cancel_blocked(start, policy["cancel_window_hours"])
    moved_to = None
    if row["status"] == "cancelled":
        newer = conn.execute("SELECT id, occurrence_date FROM bookings WHERE rescheduled_from=?", (row["id"],)).fetchone()
        if newer:
            moved_to = newer["occurrence_date"]
    view = _with_deposit_status(_public_view(row, lesson), deposit_paid_cents(conn, row["id"]))
    for key in ("participant_id", "family_id", "guest_phone", "payment_note"):
        view.pop(key, None)
    view.update({
        "starts_at": start.astimezone(timezone.utc).isoformat(),
        "duration_minutes": lesson["duration_minutes"],
        "deadline": deadline.astimezone(timezone.utc).isoformat(),
        "can_change": can_change,
        "started": started,
        "moved_to": moved_to,
        "stripe_enabled": bool(getattr(settings, "stripe_checkout_enabled", False)),
    })
    return {"booking": view, "policy": {key: policy[key] for key in ("cancel_window_hours", "cancellation_policy", "noshow_policy")}}
