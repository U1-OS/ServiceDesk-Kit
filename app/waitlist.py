"""Self-filling waitlist for dated visits.

When a seat frees up (a cancel, a move, a bigger capacity), the next person waiting for that exact time gets a
claim link. The seat is held for them until the link runs out, then it moves on to the next person. Nobody has to
watch the screen or ring around.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

from . import booking as booking_service
from . import mailer
from .errors import PortalError
from .i18n import t
from .security import new_token, now_iso

MIN_LEAD_MINUTES = 15
MAX_WAITING_PER_TIME = 50


def _hash(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def claim_link(settings, token: str) -> str:
    base = (getattr(settings, "public_url", "") or "").rstrip("/")
    return f"{base}/claim#{token}" if base and token else ""


def _start(conn, settings, class_id: int, occurrence_date: str):
    lesson = conn.execute("SELECT * FROM classes WHERE id=?", (class_id,)).fetchone()
    if not lesson:
        raise PortalError(404, t("error.timeUnavailable"))
    return lesson, booking_service._start(occurrence_date, lesson["start_time"], settings.timezone)


def join(conn, settings, *, class_id: int, occurrence_date: str, name: str, email: str, phone: str = "",
         participant_id: int | None = None, family_id: int | None = None, enforce_public: bool = True) -> dict:
    policy = booking_service.read_policy(conn)
    if enforce_public and not policy["public_enabled"]:
        raise PortalError(403, t("error.publicOff"))
    lesson = conn.execute("SELECT * FROM classes WHERE id=? AND active=1", (class_id,)).fetchone()
    if not lesson:
        raise PortalError(404, t("error.timeUnavailable"))
    start = booking_service._start(occurrence_date, lesson["start_time"], settings.timezone)
    if start.date().weekday() != lesson["weekday"]:
        raise PortalError(400, t("error.wrongWeekday"))
    if start <= datetime.now(timezone.utc) + timedelta(minutes=MIN_LEAD_MINUTES):
        raise PortalError(400, t("error.alreadyStarted"))
    if occurrence_date in booking_service.closed_days(conn):
        raise PortalError(409, t("error.dayClosed"))
    email = (email or "").strip().lower()
    if not email and not phone:
        raise PortalError(400, t("waitlist.needContact"))
    if booking_service._remaining(conn, class_id, occurrence_date, lesson["capacity"]) > 0:
        raise PortalError(409, t("waitlist.notFull"))
    if enforce_public:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        recent = conn.execute("SELECT COUNT(*) AS n FROM visit_waitlist WHERE guest_email=? AND created_at>?", (email, cutoff)).fetchone()["n"]
        if recent >= 5:
            raise PortalError(429, t("error.bookWait"))
    open_rows = conn.execute(
        "SELECT * FROM visit_waitlist WHERE class_id=? AND occurrence_date=? AND status IN ('waiting','offered') ORDER BY id",
        (class_id, occurrence_date),
    ).fetchall()
    for row in open_rows:
        if (email and row["guest_email"] == email) or (participant_id and row["participant_id"] == participant_id):
            raise PortalError(409, t("waitlist.already"))
    if len(open_rows) >= MAX_WAITING_PER_TIME:
        raise PortalError(409, t("waitlist.long"))
    leave = new_token(24)
    ident = conn.execute(
        """INSERT INTO visit_waitlist(class_id,occurrence_date,participant_id,family_id,guest_name,guest_email,guest_phone,
               status,leave_token_hash,created_at) VALUES(?,?,?,?,?,?,?,'waiting',?,?)""",
        (class_id, occurrence_date, participant_id, family_id, name.strip()[:100], email, (phone or "").strip()[:30], _hash(leave), now_iso()),
    ).lastrowid
    position = len(open_rows) + 1
    if email:
        body = "\n".join([
            t("waitlist.mail.joinedBody", title=lesson["title"], when=f"{occurrence_date} {lesson['start_time']}", position=position),
            t("waitlist.mail.howItWorks", minutes=policy["waitlist_claim_minutes"]),
        ])
        mailer.enqueue(conn, channel="email", kind="waitlist_joined", to_address=email,
                       subject=t("waitlist.mail.joinedSubject", title=lesson["title"]), body=body, booking_id=None, scheduled_for=now_iso())
    return {"id": ident, "status": "waiting", "position": position, "leave_token": leave, "title": lesson["title"],
            "occurrence_date": occurrence_date, "start_time": lesson["start_time"], "claim_minutes": policy["waitlist_claim_minutes"]}


def leave(conn, token: str) -> dict:
    row = conn.execute("SELECT * FROM visit_waitlist WHERE leave_token_hash=? AND status IN ('waiting','offered')", (_hash(token),)).fetchone()
    if not row:
        raise PortalError(404, t("waitlist.missing"))
    conn.execute("UPDATE visit_waitlist SET status='withdrawn' WHERE id=?", (row["id"],))
    return {"id": row["id"], "status": "withdrawn", "class_id": row["class_id"], "occurrence_date": row["occurrence_date"]}


def expire(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM visit_waitlist WHERE status='offered' AND offer_expires_at<=?", (now_iso(),)).fetchall()
    for row in rows:
        conn.execute("UPDATE visit_waitlist SET status='expired' WHERE id=?", (row["id"],))
    return rows


def _offer(conn, settings, row: dict, lesson: dict, start: datetime, minutes: int) -> dict:
    token = new_token(32)
    now = datetime.now(timezone.utc)
    until = min(now + timedelta(minutes=minutes), start.astimezone(timezone.utc) - timedelta(minutes=5))
    conn.execute(
        "UPDATE visit_waitlist SET status='offered', offer_token_hash=?, offered_at=?, offer_expires_at=? WHERE id=?",
        (_hash(token), now.isoformat(), until.isoformat(), row["id"]),
    )
    link = claim_link(settings, token)
    when = f"{row['occurrence_date']} {lesson['start_time']}"
    lines = [t("waitlist.mail.offerBody", title=lesson["title"], when=when),
             t("waitlist.mail.offerUntil", minutes=max(1, int((until - now).total_seconds() // 60)))]
    if link:
        lines.append(t("waitlist.mail.offerLink", url=link))
    body = "\n".join(lines)
    subject = t("waitlist.mail.offerSubject", title=lesson["title"])
    if row["guest_email"]:
        mailer.enqueue(conn, channel="email", kind="waitlist_offer", to_address=row["guest_email"], subject=subject, body=body,
                       booking_id=None, scheduled_for=now.isoformat())
    if row["guest_phone"]:
        mailer.enqueue(conn, channel="sms", kind="waitlist_offer", to_address=row["guest_phone"], subject="", body=body[:500],
                       booking_id=None, scheduled_for=now.isoformat())
    return {"id": row["id"], "token": token, "expires_at": until.isoformat(), "link": link}


def fill(conn, settings, *, class_id: int | None = None, occurrence_date: str | None = None, force: bool = False) -> list[dict]:
    """Expire stale claim links, then offer every free seat to the next person waiting for that time."""
    expire(conn)
    policy = booking_service.read_policy(conn)
    if not policy["waitlist_auto"] and not force:
        return []
    query = "SELECT DISTINCT class_id, occurrence_date FROM visit_waitlist WHERE status='waiting'"
    params: tuple = ()
    if class_id is not None:
        query += " AND class_id=? AND occurrence_date=?"
        params = (class_id, occurrence_date)
    shut = booking_service.closed_days(conn)
    now = datetime.now(timezone.utc)
    offers = []
    for slot in conn.execute(query, params).fetchall():
        if slot["occurrence_date"] in shut:
            continue
        lesson = conn.execute("SELECT * FROM classes WHERE id=? AND active=1", (slot["class_id"],)).fetchone()
        if not lesson:
            continue
        start = booking_service._start(slot["occurrence_date"], lesson["start_time"], settings.timezone)
        if start.astimezone(timezone.utc) <= now + timedelta(minutes=MIN_LEAD_MINUTES):
            conn.execute("UPDATE visit_waitlist SET status='missed' WHERE class_id=? AND occurrence_date=? AND status='waiting'",
                         (slot["class_id"], slot["occurrence_date"]))
            continue
        free = booking_service._remaining(conn, slot["class_id"], slot["occurrence_date"], lesson["capacity"])
        if free <= 0:
            continue
        waiting = conn.execute(
            "SELECT * FROM visit_waitlist WHERE class_id=? AND occurrence_date=? AND status='waiting' ORDER BY id LIMIT ?",
            (slot["class_id"], slot["occurrence_date"], free),
        ).fetchall()
        for row in waiting:
            offers.append(_offer(conn, settings, row, lesson, start, policy["waitlist_claim_minutes"]))
    return offers


def _offer_row(conn, token: str):
    row = conn.execute("SELECT * FROM visit_waitlist WHERE offer_token_hash=?", (_hash(token),)).fetchone() if token else None
    if not row:
        raise PortalError(404, t("waitlist.missing"))
    return row


def offer_view(conn, settings, token: str) -> dict:
    expire(conn)
    row = _offer_row(conn, token)
    lesson, start = _start(conn, settings, row["class_id"], row["occurrence_date"])
    return {"status": row["status"], "title": lesson["title"], "occurrence_date": row["occurrence_date"], "start_time": lesson["start_time"],
            "starts_at": start.astimezone(timezone.utc).isoformat(), "duration_minutes": lesson["duration_minutes"],
            "expires_at": row["offer_expires_at"], "name": row["guest_name"]}


def claim(conn, settings, token: str) -> dict:
    expire(conn)
    row = _offer_row(conn, token)
    if row["status"] == "booked":
        raise PortalError(409, t("waitlist.claimed"))
    if row["status"] != "offered":
        raise PortalError(410, t("waitlist.expired"))
    created = booking_service.create_booking(
        conn, settings, class_id=row["class_id"], occurrence_date=row["occurrence_date"], name=row["guest_name"],
        email=row["guest_email"], phone=row["guest_phone"], participant_id=row["participant_id"], family_id=row["family_id"],
        enforce_public=False, hold_id=row["id"],
    )
    conn.execute("UPDATE visit_waitlist SET status='booked', booking_id=?, offer_token_hash='' WHERE id=?", (created["id"], row["id"]))
    return created


def listing(conn) -> list[dict]:
    expire(conn)
    rows = conn.execute(
        """SELECT w.id, w.class_id, w.occurrence_date, w.guest_name, w.guest_email, w.status, w.offered_at, w.offer_expires_at,
                  w.booking_id, w.created_at, c.title, c.start_time
           FROM visit_waitlist w JOIN classes c ON c.id=w.class_id
           WHERE w.occurrence_date>=? ORDER BY w.occurrence_date, c.start_time, w.id""",
        ((datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat(),),
    ).fetchall()
    return rows


def remove(conn, entry_id: int) -> None:
    row = conn.execute("SELECT id FROM visit_waitlist WHERE id=? AND status IN ('waiting','offered')", (entry_id,)).fetchone()
    if not row:
        raise PortalError(404, t("waitlist.missing"))
    conn.execute("UPDATE visit_waitlist SET status='withdrawn', offer_token_hash='' WHERE id=?", (entry_id,))
