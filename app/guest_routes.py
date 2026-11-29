"""No-login guest links (manage a booking, claim a waitlist seat) and the owner's view of the visit waitlist."""
from __future__ import annotations

from datetime import datetime

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import booking as booking_service
from . import waitlist
from .db import audit
from .errors import PortalError
from .i18n import t


def _day(value: str) -> str:
    datetime.strptime(value, "%Y-%m-%d")
    return value


class TokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    token: str = Field(min_length=10, max_length=200)


class WaitlistJoinIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    class_id: int
    occurrence_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    phone: str = Field(default="", max_length=30)

    @field_validator("occurrence_date")
    @classmethod
    def real_date(cls, value: str) -> str:
        return _day(value)

    @field_validator("email")
    @classmethod
    def email_shape(cls, value: str) -> str:
        lowered = value.lower()
        if lowered.count("@") != 1 or lowered.startswith("@") or lowered.endswith("@") or "." not in lowered.split("@")[1]:
            raise ValueError("enter a real email address")
        return lowered


class MemberWaitlistIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    participant_id: int
    class_id: int
    occurrence_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("occurrence_date")
    @classmethod
    def real_date(cls, value: str) -> str:
        return _day(value)


def register(app, *, settings, database, session_user, management, staff_or_management, http_call, deliver_due,
             region_settings, visible_participant) -> dict:
    def seat_freed(conn, class_id: int | None = None, occurrence_date: str | None = None) -> list[dict]:
        offers = waitlist.fill(conn, settings, class_id=class_id, occurrence_date=occurrence_date)
        for offer in offers:
            audit(conn, None, "waitlist_offer", "visit_waitlist", offer["id"], offer["expires_at"])
        return offers

    def tick(conn) -> dict:
        return {"waitlist_offers": len(seat_freed(conn))}

    app.state.tick_hooks = getattr(app.state, "tick_hooks", [])
    app.state.tick_hooks.append(tick)

    @app.post("/api/public/manage")
    def manage(payload: TokenIn):
        def run():
            with database.session() as conn:
                view = booking_service.manage_view(conn, settings, payload.token, region_settings(conn)["time_zone"])
                if view["booking"]["can_change"]:
                    times = booking_service.open_times(conn, region_settings(conn)["time_zone"], 4)
                    same = [row for row in times if row["class_id"] == view["booking"]["class_id"]]
                    other = [row for row in times if row["class_id"] != view["booking"]["class_id"]]
                    view["times"] = (same + other)[:60]
                else:
                    view["times"] = []
                return view
        return http_call(run)

    @app.post("/api/public/waitlist")
    def public_join(payload: WaitlistJoinIn):
        def run():
            with database.session() as conn:
                family = conn.execute("SELECT id FROM users WHERE email=? AND role='family' AND active=1", (payload.email,)).fetchone()
                result = waitlist.join(conn, settings, class_id=payload.class_id, occurrence_date=payload.occurrence_date,
                                       name=payload.name, email=payload.email, phone=payload.phone,
                                       family_id=family["id"] if family else None, enforce_public=True)
                deliver_due(conn)
                audit(conn, family["id"] if family else None, "join_visit_waitlist", "visit_waitlist", result["id"])
                return result
        return http_call(run)

    @app.post("/api/public/waitlist/leave")
    def public_leave(payload: TokenIn):
        def run():
            with database.session() as conn:
                result = waitlist.leave(conn, payload.token)
                seat_freed(conn, result["class_id"], result["occurrence_date"])
                deliver_due(conn)
                audit(conn, None, "leave_visit_waitlist", "visit_waitlist", result["id"])
                return {"id": result["id"], "status": result["status"]}
        return http_call(run)

    @app.post("/api/public/waitlist/offer")
    def public_offer(payload: TokenIn):
        def run():
            with database.session() as conn:
                return waitlist.offer_view(conn, settings, payload.token)
        return http_call(run)

    @app.post("/api/public/waitlist/claim")
    def public_claim(payload: TokenIn):
        def run():
            with database.session() as conn:
                created = waitlist.claim(conn, settings, payload.token)
                delivery = deliver_due(conn)
                audit(conn, created.get("family_id"), "claim_waitlist_seat", "booking", created["id"])
                return {key: created.get(key) for key in ("id", "status", "occurrence_date", "title", "start_time", "cancel_token", "manage_url", "deposit_cents", "deposit_paid_cents", "deposit_due_cents", "payment_url")} | {"delivery": delivery["delivery"]}
        return http_call(run)

    @app.post("/api/waitlist/visits")
    def member_join(payload: MemberWaitlistIn, user: dict = Depends(session_user)):
        def run():
            with database.session() as conn:
                person = visible_participant(conn, user, payload.participant_id)
                if not person or user["role"] == "staff":
                    raise PortalError(404, t("error.personMissing"))
                account = conn.execute("SELECT email, phone FROM users WHERE id=?", (person["family_id"],)).fetchone()
                result = waitlist.join(conn, settings, class_id=payload.class_id, occurrence_date=payload.occurrence_date,
                                       name=f"{person['first_name']} {person['last_name']}".strip(),
                                       email=account["email"] if account else "", phone=(account["phone"] if account else "") or "",
                                       participant_id=person["id"], family_id=person["family_id"], enforce_public=False)
                deliver_due(conn)
                audit(conn, user["id"], "join_visit_waitlist", "visit_waitlist", result["id"])
                result.pop("leave_token", None)
                return result
        return http_call(run)

    @app.get("/api/visit-waitlist")
    def owner_list(user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            rows = waitlist.listing(conn)
            policy = booking_service.read_policy(conn)
        return {"waitlist": rows, "auto": policy["waitlist_auto"], "claim_minutes": policy["waitlist_claim_minutes"]}

    @app.post("/api/visit-waitlist/{entry_id}/offer")
    def owner_offer(entry_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                row = conn.execute("SELECT * FROM visit_waitlist WHERE id=? AND status='waiting'", (entry_id,)).fetchone()
                if not row:
                    raise PortalError(404, t("waitlist.missing"))
                offers = waitlist.fill(conn, settings, class_id=row["class_id"], occurrence_date=row["occurrence_date"], force=True)
                if not offers:
                    raise PortalError(409, t("error.stillFull"))
                deliver_due(conn)
                audit(conn, user["id"], "waitlist_offer", "visit_waitlist", entry_id)
                return {"offered": len(offers)}
        return http_call(run)

    @app.post("/api/visit-waitlist/{entry_id}/remove")
    def owner_remove(entry_id: int, user: dict = Depends(management)):
        def run():
            with database.session() as conn:
                row = conn.execute("SELECT class_id, occurrence_date FROM visit_waitlist WHERE id=?", (entry_id,)).fetchone()
                waitlist.remove(conn, entry_id)
                if row:
                    seat_freed(conn, row["class_id"], row["occurrence_date"])
                deliver_due(conn)
                audit(conn, user["id"], "remove_visit_waitlist", "visit_waitlist", entry_id)
                return {"id": entry_id, "status": "withdrawn"}
        return http_call(run)

    @app.get("/api/closed-days")
    def list_closed(user: dict = Depends(staff_or_management)):
        with database.session() as conn:
            return {"days": conn.execute("SELECT day, note, created_at FROM closed_days ORDER BY day DESC").fetchall()}

    @app.post("/api/closed-days/{day}/reopen")
    def reopen(day: str, user: dict = Depends(management)):
        try:
            _day(day)
        except ValueError as exc:
            raise HTTPException(400, t("error.realDate")) from exc
        with database.session() as conn:
            conn.execute("DELETE FROM closed_days WHERE day=?", (day,))
            audit(conn, user["id"], "reopen_day", "portal", None, day)
        return {"day": day, "open": True}

    return {"seat_freed": seat_freed}
