"""Fictional demo records. Nothing here is a real customer, staff member or business."""
from __future__ import annotations

from .crypto import encrypt_text, fernet_for
from .db import audit
from .intake import install_defaults, store_submission, active_template
from .security import now_iso, password_hash

DEMO_PASSWORD = "DemoPortal!26"
DEMO_MFA_SECRET = "NBSWY3DPEHPK3PXP"


def add_user(db, *, email, password, role, first_name, last_name="", phone="", mfa_secret=None, mfa_enabled=0, iterations=600_000, cipher=None):
    stored_secret = encrypt_text(cipher, mfa_secret) if cipher and mfa_secret else mfa_secret
    with db.session() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email=?", (email.lower(),)).fetchone()
        if existing:
            return existing["id"]
        return conn.execute(
            """INSERT INTO users(email,password_hash,role,first_name,last_name,phone,mfa_secret,mfa_enabled,active,created_at)
               VALUES(?,?,?,?,?,?,?,?,1,?)""",
            (email.lower(), password_hash(password, iterations), role, first_name, last_name, phone,
             stored_secret, 1 if mfa_enabled else 0, now_iso()),
        ).lastrowid


def seed_if_empty(db, settings) -> bool:
    with db.session() as conn:
        if conn.execute("SELECT id FROM users LIMIT 1").fetchone():
            return False
    iterations = settings.password_iterations
    cipher = fernet_for(settings.data_key)
    owner = add_user(db, email="rowan.blake@example.test", password=DEMO_PASSWORD, role="owner",
                     first_name="Rowan", last_name="Blake", mfa_secret=DEMO_MFA_SECRET, mfa_enabled=1,
                     iterations=iterations, cipher=cipher)
    add_user(db, email="quinn.adeyemi@example.test", password=DEMO_PASSWORD, role="manager",
             first_name="Quinn", last_name="Adeyemi", mfa_secret=DEMO_MFA_SECRET, mfa_enabled=1,
             iterations=iterations, cipher=cipher)
    # Two-factor is mandatory for every role, so every fictional account shares the published demo TOTP secret.
    staff = add_user(db, email="jordan.hale@example.test", password=DEMO_PASSWORD, role="staff",
                     first_name="Jordan", last_name="Hale", mfa_secret=DEMO_MFA_SECRET, mfa_enabled=1,
                     iterations=iterations, cipher=cipher)
    family = add_user(db, email="priya.shah@example.test", password=DEMO_PASSWORD, role="family",
                      first_name="Priya", last_name="Shah", phone="+61 400 000 001", mfa_secret=DEMO_MFA_SECRET, mfa_enabled=1,
                      iterations=iterations, cipher=cipher)
    with db.session() as conn:
        created = now_iso()
        leo = conn.execute(
            "INSERT INTO participants(family_id,first_name,last_name,level,care_alert,active,created_at) VALUES(?,?,?,?,?,1,?)",
            (family, "Leo", "Shah", "Foundations", encrypt_text(cipher, "Allergic to nuts. Keep the labelled packet with the team."), created),
        ).lastrowid
        amina = conn.execute(
            "INSERT INTO participants(family_id,first_name,last_name,level,care_alert,active,created_at) VALUES(?,?,?,?,?,1,?)",
            (family, "Amina", "Shah", "Practice", "", created),
        ).lastrowid
        foundations = conn.execute(
            """INSERT INTO classes(title,level,weekday,start_time,duration_minutes,capacity,price_cents,instructor_id,active)
               VALUES(?,?,?,?,?,?,?,?,1)""",
            ("Weekday foundations", "Foundations", 1, "16:00", 30, 6, 2500, staff),
        ).lastrowid
        practice = conn.execute(
            """INSERT INTO classes(title,level,weekday,start_time,duration_minutes,capacity,price_cents,instructor_id,active)
               VALUES(?,?,?,?,?,?,?,?,1)""",
            ("After-school practice", "Practice", 3, "17:00", 45, 8, 2800, staff),
        ).lastrowid
        saturday = conn.execute(
            """INSERT INTO classes(title,level,weekday,start_time,duration_minutes,capacity,price_cents,instructor_id,active)
               VALUES(?,?,?,?,?,?,?,?,1)""",
            ("Saturday family session", "Mixed", 5, "09:30", 40, 10, 2500, staff),
        ).lastrowid
        enrolment = conn.execute(
            "INSERT INTO enrolments(participant_id,class_id,status,created_at) VALUES(?,?,?,?)",
            (leo, foundations, "confirmed", created),
        ).lastrowid
        conn.execute(
            "INSERT INTO enrolments(participant_id,class_id,status,created_at) VALUES(?,?,?,?)",
            (amina, practice, "confirmed", created),
        )
        conn.execute(
            "INSERT INTO enrolments(participant_id,class_id,status,created_at) VALUES(?,?,?,?)",
            (leo, saturday, "requested", created),
        )
        conn.execute(
            "INSERT INTO rosters(staff_id,shift_date,start_time,end_time,status,created_at) VALUES(?,?,?,?,?,?)",
            (staff, "2026-11-16", "15:30", "18:30", "published", created),
        )
        conn.execute(
            "INSERT INTO rosters(staff_id,shift_date,start_time,end_time,status,created_at) VALUES(?,?,?,?,?,?)",
            (staff, "2026-11-19", "16:30", "18:00", "published", created),
        )
        conn.execute(
            "INSERT INTO care_notes(participant_id,author_id,note,flagged,created_at) VALUES(?,?,?,?,?)",
            (leo, staff, encrypt_text(cipher, "Allergic to nuts. Keep the labelled packet with the team."), 1, created),
        )
        conn.execute(
            "INSERT INTO notices(audience,title,body,channel,status,created_by,created_at) VALUES(?,?,?,?,?,?,?)",
            ("families", "No classes on the public holiday",
             "Classes do not run on the public holiday. We will confirm the next date in the portal.",
             "email", "held", owner, created),
        )
        conn.execute(
            """INSERT INTO invoices(family_id,description,amount_cents,status,created_by,created_at)
               VALUES(?,?,?,'draft',?,?)""",
            (family, "November term, two classes a week", 48000, owner, created),
        )
        pack_id = conn.execute(
            """INSERT INTO credit_packs(family_id,name,kind,sessions_total,sessions_remaining,low_balance_at,status,invoice_id,created_by,created_at)
               VALUES(?,?,?,?,?,?, 'active', NULL, ?, ?)""",
            (family, "8 session pack", "pack", 8, 2, 2, owner, created),
        ).lastrowid
        conn.execute(
            "INSERT INTO credit_ledger(pack_id,delta,reason,actor_id,created_at) VALUES(?,?,?,?,?)",
            (pack_id, 8, "recorded", owner, created),
        )
        install_defaults(conn, "general", required=False)
        template = active_template(conn, "general")
        if template:
            store_submission(
                conn, template=template, family_id=family, participant_id=leo,
                answers={"phone": "+61 400 000 001", "emergency_contact": "Avery Shah", "goals": "A weekly time that fits after school."},
                waiver_accepted=True, seal=lambda value: encrypt_text(cipher, value),
            )
        conn.execute(
            """INSERT INTO lesson_logs(class_id,occurrence_date,instructor_id,present,late,absent,excused,updated_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            (foundations, "2026-11-10", staff, 1, 0, 0, 0, created),
        )
        conn.execute(
            "INSERT INTO attendance(enrolment_id,occurrence_date,status,recorded_by,recorded_at) VALUES(?,?,?,?,?)",
            (enrolment, "2026-11-10", "present", staff, created),
        )
        audit(conn, None, "seed_demo", "system", None, "Fictional demo records created")
    return True


def demo_directory() -> dict:
    return {
        "fictional": True,
        "password": DEMO_PASSWORD,
        "mfa_secret": DEMO_MFA_SECRET,
        "accounts": [
            {"role": "owner", "email": "rowan.blake@example.test", "name": "Rowan Blake", "mfa": True},
            {"role": "manager", "email": "quinn.adeyemi@example.test", "name": "Quinn Adeyemi", "mfa": True},
            {"role": "staff", "email": "jordan.hale@example.test", "name": "Jordan Hale", "mfa": True},
            {"role": "family", "email": "priya.shah@example.test", "name": "Priya Shah", "mfa": True},
        ],
    }


DEMO_CLIENTS = [
    ("marcus.lee@example.test", "Marcus", "Lee", "Noah"),
    ("sofia.romano@example.test", "Sofia", "Romano", "Isla"),
    ("hannah.kim@example.test", "Hannah", "Kim", "Theo"),
    ("daniel.okafor@example.test", "Daniel", "Okafor", "Zara"),
]


def seed_money(db, settings, *, today, issue, pay) -> None:
    """A believable trading history for the demo: twelve weeks of paid invoices, a few still owing, one overdue,
    and next week's first session full so the waitlist shows. `issue(conn, family_id, lines, on)` approves an
    invoice dated `on`; `pay(conn, invoice_id, cents, method, on)` records a payment."""
    import hashlib
    import secrets
    from datetime import timedelta

    cipher = fernet_for(settings.data_key)
    with db.session() as conn:
        owner = conn.execute("SELECT id FROM users WHERE role='owner' ORDER BY id LIMIT 1").fetchone()
        if not owner or conn.execute("SELECT id FROM payments LIMIT 1").fetchone():
            return
        families = [row["id"] for row in conn.execute("SELECT id FROM users WHERE role='family' ORDER BY id").fetchall()]
    for email, first, last, child in DEMO_CLIENTS:
        family = add_user(db, email=email, password=secrets.token_urlsafe(18), role="family", first_name=first, last_name=last,
                          iterations=settings.password_iterations, cipher=cipher)
        families.append(family)
        with db.session() as conn:
            conn.execute(
                "INSERT INTO participants(family_id,first_name,last_name,level,care_alert,active,created_at) VALUES(?,?,?,?,?,1,?)",
                (family, child, last, "Foundations", "", now_iso()),
            )
    services = [("Weekday foundations, 4 weeks", 10000), ("After-school practice, 4 weeks", 11200), ("Saturday family session", 2500),
                ("Private 1:1 session", 6500), ("8 session pack", 18000), ("Assessment and plan", 4500)]
    with db.session() as conn:
        for week in range(12, 0, -1):
            for n in range(2 + (week % 3)):
                family = families[(week + n) % len(families)]
                description, cents = services[(week * 3 + n) % len(services)]
                on = today - timedelta(days=week * 7 - n * 2)
                invoice_id = issue(conn, family, [{"description": description, "quantity": 1, "unit_cents": cents}], on)
                method = ("card", "bank", "link", "cash")[(week + n) % 4]
                pay(conn, invoice_id, None, method, min(today, on + timedelta(days=1 + n)))
        # Still owing: two recent, one part-paid, one overdue.
        issue(conn, families[1], [{"description": "Weekday foundations, 4 weeks", "quantity": 1, "unit_cents": 10000}], today - timedelta(days=3))
        issue(conn, families[2], [{"description": "Private 1:1 session", "quantity": 2, "unit_cents": 6500}], today - timedelta(days=5))
        partial = issue(conn, families[3], [{"description": "8 session pack", "quantity": 1, "unit_cents": 18000}], today - timedelta(days=9))
        pay(conn, partial, 9000, "bank", today - timedelta(days=8))
        issue(conn, families[4], [{"description": "After-school practice, 4 weeks", "quantity": 1, "unit_cents": 11200}], today - timedelta(days=38))
        # Next week's first foundations session is full, so visitors see "Full · join waitlist".
        lesson = conn.execute("SELECT id, weekday, capacity FROM classes WHERE active=1 ORDER BY id LIMIT 1").fetchone()
        if lesson:
            day = today + timedelta(days=1)
            while day.weekday() != lesson["weekday"]:
                day += timedelta(days=1)
            standing = conn.execute("SELECT COUNT(*) AS n FROM enrolments WHERE class_id=? AND status='confirmed'", (lesson["id"],)).fetchone()["n"]
            guests = [("Ava Turner", "ava.turner@example.test"), ("Liam Chen", "liam.chen@example.test"), ("Mia Patel", "mia.patel@example.test"),
                      ("Ethan Brooks", "ethan.brooks@example.test"), ("Olivia Nguyen", "olivia.nguyen@example.test"), ("Lucas Gray", "lucas.gray@example.test")]
            for name, email in guests[: max(0, int(lesson["capacity"]) - int(standing))]:
                conn.execute(
                    """INSERT INTO bookings(class_id,occurrence_date,guest_name,guest_email,status,cancel_token_hash,created_at)
                       VALUES(?,?,?,?,'booked',?,?)""",
                    (lesson["id"], day.isoformat(), name, email, hashlib.sha256(secrets.token_bytes(32)).hexdigest(), now_iso()),
                )
        audit(conn, None, "seed_demo_money", "system", None, "Fictional invoices, payments and bookings created")
