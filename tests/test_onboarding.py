"""First-run setup guide: business details, logo, colour, hours, payments, finish; and the brand shows everywhere."""
import base64
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_booking import make_client  # noqa: E402,F401
from test_portal import build_world, login  # noqa: E402

OWNER = ("owner@example.test", "OwnerPortal!26")
PNG_1PX = base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360f8cfc000000301010018dd8db00000000049454e44ae426082")).decode()


def _png(size=(120, 48)) -> str:
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGBA", size, (20, 184, 166, 255)).save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


PNG = _png()


def test_guide_saves_each_step_and_brand_reaches_public_config(make_client):
    client = make_client()
    world = build_world(client)
    login(client, *OWNER, world["owner_secret"])
    start = client.get("/api/onboarding").json()
    assert start["total"] == 7 and start["finished"] is False
    assert [step["id"] for step in start["steps"]] == ["business", "brand", "services", "hours", "payments", "booking", "live"]
    saved = client.put("/api/onboarding/business", json={"business_name": "Harbour Pilates", "tagline": "Strong, calm, on time.",
                                                          "contact_email": "Hello@Harbour.test", "contact_phone": "+61 400 123 456",
                                                          "contact_address": "1 Wharf Rd", "website": "harbour.test"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["business"]["website"] == "https://harbour.test"
    assert saved.json()["business"]["contact_email"] == "hello@harbour.test"
    brand = client.put("/api/onboarding/brand", json={"logo": f"data:image/png;base64,{PNG}", "accent": "#14B8A6"})
    assert brand.status_code == 200, brand.text
    logo_url = brand.json()["brand"]["logo"]
    # The guide stores through the brand kit: one re-encoded copy that every branded surface uses.
    assert logo_url.startswith("/media/b/") and logo_url.endswith(".png")
    assert client.put("/api/onboarding/brand", json={"logo": f"data:image/png;base64,{PNG_1PX}", "accent": ""}).status_code == 400
    image = client.get(logo_url)
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    assert image.content.startswith(b"\x89PNG")
    assert "immutable" in image.headers["cache-control"]
    assert client.get(logo_url, headers={"If-None-Match": image.headers["etag"]}).status_code == 304
    hours = client.put("/api/onboarding/hours", json={"hours": {"0": [["09:00", "17:00"]], "5": [["08:00", "12:00"]]}})
    assert hours.status_code == 200, hours.text
    pay = client.put("/api/onboarding/payments", json={"bank_details": "Harbour Pilates · BSB 062-000 · Acc 1234 5678", "payment_terms_days": 14})
    assert pay.status_code == 200, pay.text
    status = pay.json()
    assert {step["id"]: step["done"] for step in status["steps"]} == {
        "business": True, "brand": True, "services": True, "hours": True, "payments": True, "booking": False, "live": False}
    qr = client.get("/api/onboarding/qr")
    assert qr.status_code == 200 and qr.text.startswith("<svg")
    done = client.post("/api/onboarding/finish").json()
    assert done["finished"] is True
    config = client.get("/api/public-config").json()
    assert config["business_name"] == "Harbour Pilates"
    assert config["logo"] == logo_url
    assert config["colours"]["blue"] == "#14b8a6"
    assert config["contact"]["phone"] == "+61 400 123 456"
    assert config["hours"]["5"] == [["08:00", "12:00"]]


def test_guide_rejects_unsafe_logo_and_bad_hours(make_client):
    client = make_client()
    world = build_world(client)
    login(client, *OWNER, world["owner_secret"])
    svg = base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>").decode()
    assert client.put("/api/onboarding/brand", json={"logo": f"data:image/svg+xml;base64,{svg}", "accent": ""}).status_code == 400
    fake = base64.b64encode(b"not really a png at all").decode()
    assert client.put("/api/onboarding/brand", json={"logo": f"data:image/png;base64,{fake}", "accent": ""}).status_code == 400
    assert client.put("/api/onboarding/brand", json={"accent": "red"}).status_code == 422
    assert client.put("/api/onboarding/hours", json={"hours": {"0": [["17:00", "09:00"]]}}).status_code == 422
    assert client.put("/api/onboarding/hours", json={"hours": {"9": [["09:00", "17:00"]]}}).status_code == 422
    assert client.get("/brand/logo").status_code == 404


def test_guide_is_owner_only(make_client):
    client = make_client()
    build_world(client)
    assert client.get("/api/onboarding").status_code == 401
    login(client, "family@example.test", "FamilyPortal!26")
    assert client.get("/api/onboarding").status_code == 403
    assert client.put("/api/onboarding/business", json={"business_name": "Nope"}).status_code == 403


def test_portal_errors_return_json_not_a_crash(make_client):
    client = make_client()
    world = build_world(client)
    login(client, *OWNER, world["owner_secret"])
    response = client.put("/api/onboarding/business", json={"business_name": "Card Shop", "tagline": "4111 1111 1111 1111"})
    assert response.status_code == 400
    assert response.json()["detail"]
