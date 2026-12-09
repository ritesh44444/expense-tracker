from datetime import date

from backend.services.recurring_service import advance_schedule_date


def test_advance_schedule_date_clamps_month_end():
    assert advance_schedule_date(date(2026, 1, 31), "monthly") == date(2026, 2, 28)
    assert advance_schedule_date(date(2024, 1, 31), "monthly") == date(2024, 2, 29)
    assert advance_schedule_date(date(2026, 12, 15), "monthly") == date(2027, 1, 15)
    assert advance_schedule_date(date(2026, 4, 1), "weekly") == date(2026, 4, 8)


def test_create_process_and_delete_recurring_expense(client, auth_headers):
    create_res = client.post(
        "/recurring",
        json={
            "title": "Cloud Hosting",
            "amount": "500.00",
            "category": "Utilities",
            "frequency": "monthly",
            "next_run_date": "2026-01-15",
            "description": "VPS",
        },
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    rule_id = create_res.json()["id"]

    # Process up to 2026-03-20 -> should generate Jan 15, Feb 15, Mar 15 (3 runs)
    proc_res = client.post(
        "/recurring/process?as_of_date=2026-03-20",
        headers=auth_headers,
    )
    assert proc_res.status_code == 200
    body = proc_res.json()
    assert body["generated_count"] == 3
    assert [e["date"] for e in body["expenses"]] == [
        "2026-01-15",
        "2026-02-15",
        "2026-03-15",
    ]

    # Next run date should now be 2026-04-15, so processing again on 2026-03-20 yields 0
    second_proc = client.post(
        "/recurring/process?as_of_date=2026-03-20",
        headers=auth_headers,
    )
    assert second_proc.json()["generated_count"] == 0

    rules = client.get("/recurring", headers=auth_headers).json()
    assert rules[0]["next_run_date"] == "2026-04-15"

    assert client.delete(f"/recurring/{rule_id}", headers=auth_headers).status_code == 200
    assert client.get("/recurring", headers=auth_headers).json() == []


def test_recurring_cross_user_isolation(client):
    client.post("/register", json={"email": "ra@example.com", "password": "password123"})
    client.post("/register", json={"email": "rb@example.com", "password": "password123"})

    a_tok = client.post(
        "/login", json={"email": "ra@example.com", "password": "password123"}
    ).json()["access_token"]
    b_tok = client.post(
        "/login", json={"email": "rb@example.com", "password": "password123"}
    ).json()["access_token"]

    a_hdr = {"Authorization": f"Bearer {a_tok}"}
    b_hdr = {"Authorization": f"Bearer {b_tok}"}

    rid = client.post(
        "/recurring",
        json={
            "title": "Gym",
            "amount": "1200.00",
            "category": "Health",
            "frequency": "monthly",
            "next_run_date": "2026-01-01",
        },
        headers=a_hdr,
    ).json()["id"]

    assert client.get("/recurring", headers=b_hdr).json() == []
    assert client.delete(f"/recurring/{rid}", headers=b_hdr).status_code == 404
