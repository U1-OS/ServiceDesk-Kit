"""Guest manage links (move or cancel with no login) and the self-filling waitlist with timed claim links."""
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client, next_slot  # noqa: E402,F401
from test_portal import build_world, login  # noqa: E402

OWNER = ("owner@example.test", "OwnerPortal!26")


def guest_book(client, world, slot, n):
    response = client.post("/api/public/bookings", json={"class_id": world["class_id"], "occurrence_date": slot["occurrence_date"],
                                                          "name": f"Guest {n}", "email": f"guest{n}@example.test"})
    assert response.status_code == 200, response.text
    return response.json()


def fill_slot(client, world):
    slot = next_slot(client, world["class_id"])
    made = [guest_book(client, world, slot, n) for n in range(slot["remaining"])]
    return slot, made


def outbound(client, kind):
    with client.app.state.db.session() as conn:
        return conn.execute("SELECT * FROM outbound_messages WHERE kind=? ORDER BY id", (kind,)).fetchall()


def claim_token(row):
    match = re.search(r"/claim#([A-Za-z0-9_-]+)", row["body"])
    assert match, row["body"]
    return match.group(1)


def join(client, world, slot, n):
    response = client.post("/api/public/waitlist", json={"class_id": world["class_id"], "occurrence_date": slot["occurrence_date"],
                                                         "name": f"Waiter {n}", "email": f"waiter{n}@example.test"})
    assert response.status_code == 200, response.text
    return response.json()


def test_manage_link_shows_booking_and_moves_it_without_login(make_client):
    client = make_client(KIT_PUBLIC_URL="https://portal.example.test")
    world = build_world(client)
    slot = next_slot(client, world["class_id"])
    booked = guest_book(client, world, slot, 1)
    assert booked["manage_url"] == f"https://portal.example.test/manage#{booked['cancel_token']}"
    mail = outbound(client, "booking_confirmation")[0]
    assert "/manage#" in mail["body"]
    view = client.post("/api/public/manage", json={"token": booked["cancel_token"]})
    assert view.status_code == 200, view.text
    body = view.json()
    assert body["booking"]["can_change"] is True
    assert body["booking"]["title"] == "Weekday foundations"
    assert "guest_phone" not in body["booking"]
    assert body["times"] and body["times"][0]["class_id"] == world["class_id"]
    target = next(row for row in body["times"] if row["occurrence_date"] != slot["occurrence_date"])
    moved = client.post("/api/public/bookings/reschedule", json={"class_id": target["class_id"], "occurrence_date": target["occurrence_date"],
                                                                 "cancel_token": booked["cancel_token"]})
    assert moved.status_code == 200, moved.text
    assert moved.json()["manage_url"].startswith("https://portal.example.test/manage#")
    old = client.post("/api/public/manage", json={"token": booked["cancel_token"]}).json()
    assert old["booking"]["status"] == "cancelled"
    assert old["booking"]["moved_to"] == target["occurrence_date"]
    assert old["booking"]["can_change"] is False
    assert client.post("/api/public/manage", json={"token": "not-a-real-token-at-all"}).status_code == 404


def test_manage_link_respects_policy_window(make_client):
    client = make_client()
    world = build_world(client)
    slot = next_slot(client, world["class_id"])
    booked = guest_book(client, world, slot, 1)
    login(client, *OWNER, world["owner_secret"])
    policy = client.get("/api/booking-policy").json()
    saved = client.put("/api/booking-policy", json={"public_enabled": True, "cancel_window_hours": 24 * 60, "reminder_hours": 24,
                                                    "cancellation_policy": policy["cancellation_policy"], "noshow_policy": policy["noshow_policy"]})
    assert saved.status_code == 200, saved.text
    client.cookies.clear()
    view = client.post("/api/public/manage", json={"token": booked["cancel_token"]}).json()
    assert view["booking"]["can_change"] is False
    assert view["times"] == []
    assert client.post("/api/public/bookings/cancel", json={"cancel_token": booked["cancel_token"]}).status_code == 409


def test_waitlist_offers_freed_seat_holds_it_and_claim_books(make_client):
    client = make_client(KIT_PUBLIC_URL="https://portal.example.test")
    world = build_world(client)
    slot, made = fill_slot(client, world)
    # A full time no longer shows as open, but can be listed for the waitlist.
    assert not [row for row in client.get("/api/public/open-times").json()["times"]
                if row["class_id"] == world["class_id"] and row["occurrence_date"] == slot["occurrence_date"]]
    listed = client.get("/api/public/open-times?include_full=true").json()["times"]
    assert any(row["full"] for row in listed if row["occurrence_date"] == slot["occurrence_date"])
    first = join(client, world, slot, 1)
    assert first["position"] == 1 and first["leave_token"]
    second = join(client, world, slot, 2)
    assert second["position"] == 2
    dup = client.post("/api/public/waitlist", json={"class_id": world["class_id"], "occurrence_date": slot["occurrence_date"],
                                                    "name": "Waiter 1", "email": "waiter1@example.test"})
    assert dup.status_code == 409
    assert outbound(client, "waitlist_joined")
    # Someone cancels: the first person waiting is offered the seat straight away and it is held for them.
    assert client.post("/api/public/bookings/cancel", json={"cancel_token": made[0]["cancel_token"]}).status_code == 200
    offers = outbound(client, "waitlist_offer")
    assert len(offers) == 1 and offers[0]["to_address"] == "waiter1@example.test"
    token = claim_token(offers[0])
    stranger = client.post("/api/public/bookings", json={"class_id": world["class_id"], "occurrence_date": slot["occurrence_date"],
                                                         "name": "Late Comer", "email": "late@example.test"})
    assert stranger.status_code == 409
    peek = client.post("/api/public/waitlist/offer", json={"token": token})
    assert peek.status_code == 200 and peek.json()["status"] == "offered"
    claimed = client.post("/api/public/waitlist/claim", json={"token": token})
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["status"] == "booked" and claimed.json()["manage_url"]
    assert client.post("/api/public/waitlist/claim", json={"token": token}).status_code in (404, 409)
    # The owner sees who is waiting and what happened.
    login(client, *OWNER, world["owner_secret"])
    rows = client.get("/api/visit-waitlist").json()["waitlist"]
    assert {row["status"] for row in rows} == {"booked", "waiting"}


def test_expired_claim_moves_to_next_person(make_client):
    client = make_client(KIT_PUBLIC_URL="https://portal.example.test")
    world = build_world(client)
    slot, made = fill_slot(client, world)
    join(client, world, slot, 1)
    join(client, world, slot, 2)
    client.post("/api/public/bookings/cancel", json={"cancel_token": made[0]["cancel_token"]})
    token = claim_token(outbound(client, "waitlist_offer")[0])
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    with client.app.state.db.session() as conn:
        conn.execute("UPDATE visit_waitlist SET offer_expires_at=? WHERE status='offered'", (past,))
    summary = client.app.state.background_tick()
    assert summary["waitlist_offers"] == 1
    offers = outbound(client, "waitlist_offer")
    assert [row["to_address"] for row in offers] == ["waiter1@example.test", "waiter2@example.test"]
    assert client.post("/api/public/waitlist/claim", json={"token": token}).status_code == 410
    assert client.post("/api/public/waitlist/claim", json={"token": claim_token(offers[1])}).status_code == 200


def test_waitlist_leave_rules_and_manual_mode(make_client):
    client = make_client()
    world = build_world(client)
    slot = next_slot(client, world["class_id"])
    not_full = client.post("/api/public/waitlist", json={"class_id": world["class_id"], "occurrence_date": slot["occurrence_date"],
                                                         "name": "Early Bird", "email": "early@example.test"})
    assert not_full.status_code == 409
    made = [guest_book(client, world, slot, n) for n in range(slot["remaining"])]
    entry = join(client, world, slot, 1)
    assert client.post("/api/public/waitlist/leave", json={"token": entry["leave_token"]}).status_code == 200
    assert client.post("/api/public/waitlist/leave", json={"token": entry["leave_token"]}).status_code == 404
    join(client, world, slot, 2)
    login(client, *OWNER, world["owner_secret"])
    policy = client.get("/api/booking-policy").json()
    saved = client.put("/api/booking-policy", json={"public_enabled": True, "cancel_window_hours": 0, "reminder_hours": 24,
                                                    "cancellation_policy": policy["cancellation_policy"], "noshow_policy": policy["noshow_policy"],
                                                    "waitlist_auto": False, "waitlist_claim_minutes": 30})
    assert saved.status_code == 200 and saved.json()["waitlist_auto"] is False and saved.json()["waitlist_claim_minutes"] == 30
    client.cookies.clear()
    client.post("/api/public/bookings/cancel", json={"cancel_token": made[0]["cancel_token"]})
    assert outbound(client, "waitlist_offer") == []
    login(client, *OWNER, world["owner_secret"])
    waiting = [row for row in client.get("/api/visit-waitlist").json()["waitlist"] if row["status"] == "waiting"]
    offered = client.post(f"/api/visit-waitlist/{waiting[0]['id']}/offer")
    assert offered.status_code == 200, offered.text
    assert len(outbound(client, "waitlist_offer")) == 1
    family = client.post("/api/visit-waitlist/1/offer")
    assert family.status_code in (404, 409)


def test_closed_day_cannot_be_booked_and_is_not_offered(make_client):
    client = make_client()
    world = build_world(client)
    slot = next_slot(client, world["class_id"])
    login(client, *OWNER, world["owner_secret"])
    closed = client.post("/api/close-day", json={"date": slot["occurrence_date"], "action": "cancel", "note": "Storm"})
    assert closed.status_code == 200, closed.text
    client.cookies.clear()
    times = client.get("/api/public/open-times?include_full=true").json()["times"]
    assert slot["occurrence_date"] not in {row["occurrence_date"] for row in times}
    again = client.post("/api/public/bookings", json={"class_id": world["class_id"], "occurrence_date": slot["occurrence_date"],
                                                      "name": "Casey", "email": "casey@example.test"})
    assert again.status_code == 409
    login(client, *OWNER, world["owner_secret"])
    assert slot["occurrence_date"] in [row["day"] for row in client.get("/api/closed-days").json()["days"]]
    assert client.post(f"/api/closed-days/{slot['occurrence_date']}/reopen").status_code == 200
    client.cookies.clear()
    times = client.get("/api/public/open-times").json()["times"]
    assert slot["occurrence_date"] in {row["occurrence_date"] for row in times}


def test_signed_in_client_can_join_waitlist_for_their_person(make_client):
    client = make_client()
    world = build_world(client)
    slot, _ = fill_slot(client, world)
    login(client, "family@example.test", "FamilyPortal!26")
    joined = client.post("/api/waitlist/visits", json={"participant_id": world["participant"], "class_id": world["class_id"],
                                                       "occurrence_date": slot["occurrence_date"]})
    assert joined.status_code == 200, joined.text
    assert "leave_token" not in joined.json()
    hidden = client.post("/api/waitlist/visits", json={"participant_id": world["hidden"], "class_id": world["class_id"],
                                                       "occurrence_date": slot["occurrence_date"]})
    assert hidden.status_code == 404
