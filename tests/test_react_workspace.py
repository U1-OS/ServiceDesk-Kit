from test_booking import make_client


def test_workspace_demo_to_draft_and_logout(make_client):
    client = make_client(KIT_DEMO="true")
    assert not client.get("/api/session").json()["signed_in"]
    owner = client.post("/api/demo/enter", json={"role": "owner"})
    assert owner.status_code == 200
    session = client.get("/api/session").json()
    assert session["next"] == "ready"
    headers = {"X-CSRF-Token": session["csrf_token"]}
    account = client.get("/api/accounting/overview").json()["clients"][0]
    draft = client.post("/api/invoices", headers=headers, json={
        "family_id": account["id"], "description": "Workspace test", "amount_cents": 2400,
    })
    assert draft.status_code == 200 and draft.json()["status"] == "draft"
    assert client.post("/api/logout", headers=headers).status_code == 200
    assert not client.get("/api/session").json()["signed_in"]


def test_successive_closes_only_post_the_new_period(make_client):
    from test_portal import build_world
    from test_best_in_class import as_owner

    client = make_client()
    as_owner(client, build_world(client))
    with client.app.state.db.session() as conn:
        for day, amount, voided in [("2024-01-01", 2000, None), ("2025-01-01", 500, None),
                                    ("2025-01-02", 900, "2025-01-03")]:
            conn.execute("INSERT INTO expenses(spent_on,supplier,category,amount_cents,created_at,voided_at) "
                         "VALUES(?,?,?,?,?,?)", (day, "Supplier", "other", amount, day, voided))
    endpoint = "/api/accounting/year-end-close"
    first = client.post(endpoint, json={"close_date": "2024-06-30"}).json()
    assert first["net_profit_cents"] == -2000
    assert client.put("/api/accounting/lock-date", json={"lock_date": ""}).status_code == 200
    assert client.post(endpoint, json={"close_date": "2024-06-30"}).status_code == 400
    second = client.post(endpoint, json={"close_date": "2025-06-30"}).json()
    assert second["net_profit_cents"] == -500
