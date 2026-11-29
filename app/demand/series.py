"""Standing bookings ("same time every week until I say stop") and closing a day in one go.

A series books real seats a few weeks ahead and tops itself up from the
background loop. Each date is tried once: if a client cancels one week, or the
time is full, that date is not booked again behind their back.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .. import booking as booking_service
from .. import mailer
from ..errors import PortalError
from ..i18n import t
from ..security import now_iso
from .util import savepoint

AHEAD_WEEKS = 8


def _first_on_or_after(day: date, weekday: int) -> date:
    return day + timedelta(days=(weekday - day.weekday()) % 7)


def create_series(conn, settings, *, participant: dict, class_id: int, every_weeks: int, start_date: str, end_date: str,
                  actor_id: int, today: date) -> dict:
    lesson = conn.execute("SELECT * FROM classes WHERE id=? AND active=1", (class_id,)).fetchone()
    if not lesson:
        raise PortalError(404, t("error.notFound"))
    if not 1 <= every_weeks <= 8:
        raise PortalError(400, t("demand.series.every"))
    try:
        start = date.fromisoformat(start_date) if start_date else today
        end = date.fromisoformat(end_date) if end_date else None
    except ValueError as exc:
        raise PortalError(400, t("error.realDate")) from exc
    start = _first_on_or_after(max(start, today), lesson["weekday"])
    if end and end < start:
        raise PortalError(400, t("demand.err.endDate"))
    existing = conn.execute(
        "SELECT id FROM booking_series WHERE participant_id=? AND class_id=? AND status='active'", (participant["id"], class_id)
    ).fetchone()
    if existing:
        raise PortalError(409, t("demand.series.exists"))
    series_id = conn.execute(
        """INSERT INTO booking_series(participant_id,family_id,class_id,every_weeks,start_date,end_date,status,created_by,created_at)
           VALUES(?,?,?,?,?,?,'active',?,?)""",
        (participant["id"], participant["family_id"], class_id, every_weeks, start.isoformat(), end.isoformat() if end else "",
         actor_id, now_iso()),
    ).lastrowid
    made = top_up(conn, settings, today=today, series_id=series_id)
    row = conn.execute("SELECT * FROM booking_series WHERE id=?", (series_id,)).fetchone()
    return {**row, "booked": made}


def top_up(conn, settings, *, today: date, series_id: int | None = None) -> list[dict]:
    """Book the next few weeks for every active series. Safe to run as often as you like."""
    query = "SELECT * FROM booking_series WHERE status='active'"
    params: tuple = ()
    if series_id is not None:
        query += " AND id=?"
        params = (series_id,)
    results = []
    horizon = today + timedelta(weeks=AHEAD_WEEKS)
    for series in conn.execute(query, params).fetchall():
        start = date.fromisoformat(series["start_date"])
        end = date.fromisoformat(series["end_date"]) if series["end_date"] else None
        if end and end < today:
            conn.execute("UPDATE booking_series SET status='ended' WHERE id=?", (series["id"],))
            continue
        person = conn.execute("SELECT * FROM participants WHERE id=?", (series["participant_id"],)).fetchone()
        account = conn.execute("SELECT email, phone, active FROM users WHERE id=?", (series["family_id"],)).fetchone()
        if not person or not person["active"] or not account or not account["active"]:
            continue
        tried = {row["occurrence_date"] for row in conn.execute(
            "SELECT occurrence_date FROM series_occurrences WHERE series_id=?", (series["id"],)
        ).fetchall()}
        day = start
        while day <= horizon and (end is None or day <= end):
            iso = day.isoformat()
            if day > today and iso not in tried:
                outcome, booking_id = "booked", None
                try:
                    with savepoint(conn):
                        made = booking_service.create_booking(
                            conn, settings, class_id=series["class_id"], occurrence_date=iso,
                            name=f"{person['first_name']} {person['last_name']}".strip(), email=account["email"] or "",
                            phone=account["phone"] or "", participant_id=person["id"], family_id=series["family_id"], enforce_public=False,
                        )
                    booking_id = made["id"]
                except PortalError as exc:
                    outcome = "full" if exc.status == 409 else "skipped"
                conn.execute(
                    "INSERT INTO series_occurrences(series_id,occurrence_date,booking_id,outcome,created_at) VALUES(?,?,?,?,?)",
                    (series["id"], iso, booking_id, outcome, now_iso()),
                )
                results.append({"series_id": series["id"], "occurrence_date": iso, "booking_id": booking_id, "outcome": outcome})
            day += timedelta(weeks=int(series["every_weeks"]))
    return results


def list_series(conn, *, family_id: int | None = None) -> list[dict]:
    base = """SELECT s.*, c.title, c.start_time, c.weekday, p.first_name, p.last_name,
                     (SELECT COUNT(*) FROM series_occurrences o JOIN bookings b ON b.id=o.booking_id
                      WHERE o.series_id=s.id AND b.status='booked') AS upcoming,
                     (SELECT COUNT(*) FROM series_occurrences o WHERE o.series_id=s.id AND o.outcome='full') AS missed
              FROM booking_series s JOIN classes c ON c.id=s.class_id JOIN participants p ON p.id=s.participant_id"""
    if family_id is None:
        return conn.execute(base + " ORDER BY s.status, c.weekday, c.start_time, s.id").fetchall()
    return conn.execute(base + " WHERE s.family_id=? ORDER BY s.status, s.id", (family_id,)).fetchall()


def end_series(conn, settings, series_id: int, *, user: dict, from_date: str, today: date) -> dict:
    """Stop a series from a date ("this and following"): future seats from that date are released."""
    series = conn.execute("SELECT * FROM booking_series WHERE id=?", (series_id,)).fetchone()
    if not series or (user["role"] == "family" and series["family_id"] != user["id"]):
        raise PortalError(404, t("demand.series.missing"))
    cut = from_date or (today + timedelta(days=1)).isoformat()
    rows = conn.execute(
        """SELECT b.id FROM series_occurrences o JOIN bookings b ON b.id=o.booking_id
           WHERE o.series_id=? AND o.occurrence_date>=? AND b.status='booked'""",
        (series_id, cut),
    ).fetchall()
    released = 0
    for row in rows:
        try:
            with savepoint(conn):
                booking_service.cancel_booking(conn, settings, row["id"], user)
            released += 1
        except PortalError:
            continue  # inside the cancel window: the client keeps that seat, same as a one-off booking
    last = (date.fromisoformat(cut) - timedelta(days=1)).isoformat()
    conn.execute("UPDATE booking_series SET status='ended', end_date=? WHERE id=?", (last, series_id))
    return {"id": series_id, "status": "ended", "released": released}


def close_day(conn, settings, *, day: str, action: str, note: str, user: dict, today: date) -> dict:
    """Weather, illness, a public holiday: cancel or push every booking on one date a week later, and tell each client."""
    if action not in {"cancel", "move"}:
        raise PortalError(400, t("demand.close.action"))
    try:
        when = date.fromisoformat(day)
    except ValueError as exc:
        raise PortalError(400, t("error.realDate")) from exc
    if when < today:
        raise PortalError(400, t("error.alreadyStarted"))
    # Remember the day so nobody can book back into it and the waitlist does not offer its seats.
    conn.execute("INSERT INTO closed_days(day, note, created_at) VALUES(?, ?, ?) ON CONFLICT(day) DO NOTHING",
                 (day, note.strip()[:300], now_iso()))
    rows = conn.execute(
        """SELECT b.*, c.title, c.start_time FROM bookings b JOIN classes c ON c.id=b.class_id
           WHERE b.occurrence_date=? AND b.status='booked' ORDER BY c.start_time, b.id""",
        (day,),
    ).fetchall()
    moved, cancelled, failed = [], [], []
    for row in rows:
        target = (when + timedelta(days=7)).isoformat()
        if action == "move":
            try:
                with savepoint(conn):
                    made = booking_service.reschedule_booking(conn, settings, row["id"], user, class_id=row["class_id"], occurrence_date=target)
                moved.append({"from": row["id"], "to": made["id"], "date": target})
                outcome = t("demand.close.movedTo", date=target, time=row["start_time"])
            except PortalError:
                action_used = "cancel"
            else:
                action_used = "move"
        else:
            action_used = "cancel"
        if action_used == "cancel":
            try:
                with savepoint(conn):
                    booking_service.cancel_booking(conn, settings, row["id"], user)
                cancelled.append(row["id"])
                outcome = t("demand.close.cancelled")
            except PortalError:
                failed.append(row["id"])
                continue
        if row["guest_email"]:
            body = "\n".join(part for part in [
                t("demand.close.mailBody", title=row["title"], date=day, time=row["start_time"]), outcome, note.strip()[:800]
            ] if part)
            mailer.enqueue(conn, channel="email", kind="day_closed", to_address=row["guest_email"],
                           subject=t("mail.subject.day_closed", date=day), body=body, booking_id=None, scheduled_for=now_iso())
    return {"date": day, "moved": moved, "cancelled": cancelled, "failed": failed}
