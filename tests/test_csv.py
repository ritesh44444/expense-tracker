import csv
import io


def test_csv_export_filters_and_formula_sanitization(client, auth_headers):
    client.post(
        "/expenses",
        json={
            "title": "=CMD|' /C calc'!A0",
            "amount": "120.00",
            "category": "Food",
            "date": "2026-04-02",
            "description": "+dangerous",
        },
        headers=auth_headers,
    )
    client.post(
        "/expenses",
        json={
            "title": "Train Ticket",
            "amount": "450.00",
            "category": "Transport",
            "date": "2026-04-03",
            "description": "Commute",
        },
        headers=auth_headers,
    )

    res = client.get("/expenses/export?category=Food", headers=auth_headers)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert 'filename="expenses.csv"' in res.headers["content-disposition"]

    rows = list(csv.reader(io.StringIO(res.text)))
    assert rows[0] == ["title", "amount", "category", "date", "description"]
    assert len(rows) == 2
    assert rows[1][0] == "'=CMD|' /C calc'!A0"
    assert rows[1][1] == "120.00"
    assert rows[1][4] == "'+dangerous"


def test_csv_import_success_and_utf8_bom(client, auth_headers):
    csv_text = (
        "\ufefftitle,amount,category,date,description\n"
        "Coffee,150.50,Food,2026-04-01,Latte\n"
        "Bus,40.00,Transport,2026-04-02,\n"
    )
    res = client.post(
        "/expenses/import",
        files={"file": ("expenses.csv", csv_text.encode("utf-8"), "text/csv")},
        headers=auth_headers,
    )
    assert res.status_code == 201, res.text
    assert res.json() == {"imported_count": 2}

    listed = client.get("/expenses", headers=auth_headers).json()
    assert listed["total"] == 2


def test_csv_import_atomic_rollback_on_row_error(client, auth_headers):
    csv_text = (
        "title,amount,category,date,description\n"
        "Valid Row,100.00,Food,2026-04-01,Good\n"
        "Bad Row,-25.00,Food,2026-04-02,Negative amount\n"
    )
    res = client.post(
        "/expenses/import",
        files={"file": ("bad.csv", csv_text.encode("utf-8"), "text/csv")},
        headers=auth_headers,
    )
    assert res.status_code == 422
    errors = res.json()["detail"]["errors"]
    assert errors[0]["row"] == 3

    # Atomic check: Valid Row must NOT have been inserted.
    assert client.get("/expenses", headers=auth_headers).json()["total"] == 0


def test_csv_import_missing_headers_and_bad_encoding(client, auth_headers):
    res_missing = client.post(
        "/expenses/import",
        files={"file": ("missing.csv", b"title,amount\nTea,20\n", "text/csv")},
        headers=auth_headers,
    )
    assert res_missing.status_code == 400

    res_binary = client.post(
        "/expenses/import",
        files={"file": ("bin.csv", b"\xff\xfe\x00\x00", "text/csv")},
        headers=auth_headers,
    )
    assert res_binary.status_code == 400
