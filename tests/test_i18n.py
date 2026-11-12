"""Locale catalogs, fallback, plural rules and preference order."""
import importlib
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from test_portal import build_world, login

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def make_client(tmp_path_factory, monkeypatch):
    stacks = []

    def _make(**env):
        monkeypatch.setenv("KIT_SQLITE_PATH", str(tmp_path_factory.mktemp("kit") / "portal.db"))
        monkeypatch.setenv("KIT_DEMO", "false")
        monkeypatch.setenv("KIT_ENV", "development")
        monkeypatch.setenv("KIT_SESSION_SECRET", "test-secret-test-secret-test-secret-1")
        monkeypatch.setenv("KIT_XERO_ENABLED", "false")
        monkeypatch.setenv("KIT_PASSWORD_ITERATIONS", "120000")
        monkeypatch.delenv("KIT_DATABASE_URL", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)
        for name in (
            "KIT_SMTP_HOST", "KIT_SMTP_PORT", "KIT_SMTP_USERNAME", "KIT_SMTP_PASSWORD", "KIT_SMTP_FROM", "KIT_SMTP_TLS",
            "KIT_PAYMENTS_ENABLED", "KIT_PAYMENT_MODE", "KIT_PAYMENT_LINK", "KIT_PAYMENT_INSTRUCTIONS", "KIT_STRIPE_PAYMENT_LINK",
        ):
            monkeypatch.delenv(name, raising=False)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        from app.main import create_app
        import app.config as config
        importlib.reload(config)
        app = create_app()
        stack = ExitStack()
        client = stack.enter_context(TestClient(app))
        stacks.append(stack)
        return client

    yield _make
    for stack in stacks:
        stack.close()

def test_catalogs_cover_code_and_match():
    script = ROOT / "scripts" / "check_i18n.py"
    result = subprocess.run([sys.executable, str(script)], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_plural_categories_match_intl():
    from app.i18n import plural_category

    node = subprocess.run(
        ["node", "-e", "for (const loc of ['en','es','fr','de','pt','zh-Hans']) { const r = new Intl.PluralRules(loc); console.log(loc, [0,1,2].map(n => r.select(n)).join(',')); }"],
        capture_output=True, text=True, check=True,
    )
    for line in node.stdout.splitlines():
        locale, cats = line.split()
        assert [plural_category(locale, n) for n in (0, 1, 2)] == cats.split(",")


def test_missing_key_falls_back_to_english():
    from app.i18n import set_locale, t

    set_locale("es")
    assert t("error.cancelClosed") == "La ventana de cancelación ya se cerró"
    assert "cancel" not in t("error.cancelClosed").lower() or "ventana" in t("error.cancelClosed").lower()
    assert t("missing.key") == "missing.key"
    set_locale("zz")
    assert t("error.signInRequired") == "Sign in required"


def test_explicit_preference_beats_accept_language_and_business_default(make_client):
    from app.i18n import resolve_locale

    assert resolve_locale(user_locale="fr", cookie="es", accept="de,en;q=0.5", business="pt") == "fr"
    assert resolve_locale(cookie="zh-Hans", accept="en", business="es") == "zh-Hans"
    assert resolve_locale(accept="pt-BR,en;q=0.8", business="de") == "pt"
    assert resolve_locale(accept="zh-CN", business="en") == "zh-Hans"
    assert resolve_locale(business="es") == "es"
    assert resolve_locale() == "en"

    client = make_client()
    world = build_world(client)
    login(client, "family@example.test", "FamilyPortal!26")
    saved = client.post("/api/me/preferences", json={"locale": "es", "time_zone": "Europe/Madrid"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["locale"] == "es"
    client.cookies.set("portal_locale", "fr")
    config = client.get("/api/public-config", headers={"Accept-Language": "de"})
    assert config.json()["locale"] == "es"
    assert config.json()["currency"]
    slot = client.get("/api/public/open-times").json()["times"]
    assert slot and slot[0]["starts_at"].endswith("+00:00")
    client.cookies.clear()
    login(client, "owner@example.test", "OwnerPortal!26", world["owner_secret"])
    updated = client.put("/api/region", json={
        "locale": "pt",
        "country": "BR",
        "currency": "BRL",
        "time_zone": "America/Sao_Paulo",
        "week_start": 0,
        "date_style": "short",
        "tax_label": "ICMS",
    })
    assert updated.status_code == 200, updated.text
    client.cookies.clear()
    guest = client.get("/api/public-config", headers={"Accept-Language": "fr"})
    assert guest.json()["locale"] == "fr"
    assert guest.json()["business_locale"] == "pt"
    assert guest.json()["currency"] == "BRL"
    assert guest.json()["week_start"] == 0
    assert guest.json()["tax_label"] == "ICMS"
    labels = {item["id"] for item in guest.json()["locales"]}
    assert labels == {"en", "es", "fr", "de", "pt", "zh-Hans"}


def test_wording_packs_exist_for_every_locale():
    import json
    from app.presets import PRESETS

    fields = ("participant", "participant_plural", "level", "session", "session_plural", "family", "staff", "manager", "owner")
    for locale in ("en", "es", "fr", "de", "pt", "zh-Hans"):
        messages = json.loads((ROOT / "static" / "i18n" / f"{locale}.json").read_text())["messages"]
        for kind in PRESETS:
            for field in fields:
                key = f"labels.{kind}.{field}"
                assert messages[key], key
        assert messages["labels.clinic.participant"] != messages["labels.general.participant"] or locale == "zh-Hans"


def test_spanish_api_error_uses_the_catalog(make_client):
    client = make_client()
    world = build_world(client)
    login(client, "owner@example.test", "OwnerPortal!26", world["owner_secret"])
    client.put("/api/booking-policy", json={
        "public_enabled": True,
        "cancel_window_hours": 24 * 40,
        "reminder_hours": 24,
        "cancellation_policy": "Cancel well before the visit.",
        "noshow_policy": "A missed time may be recorded as a no-show.",
        "deposit_cents": 0,
    })
    client.cookies.clear()
    slot = client.get("/api/public/open-times").json()["times"][0]
    booked = client.post("/api/public/bookings", json={
        "class_id": slot["class_id"],
        "occurrence_date": slot["occurrence_date"],
        "name": "Casey Example",
        "email": "casey.lang@example.test",
    })
    assert booked.status_code == 200, booked.text
    denied = client.post(
        "/api/public/bookings/cancel",
        json={"cancel_token": booked.json()["cancel_token"]},
        headers={"Accept-Language": "es"},
    )
    assert denied.status_code == 409
    assert denied.json()["detail"] == "La ventana de cancelación ya se cerró"
    assert denied.headers["content-language"] == "es"
