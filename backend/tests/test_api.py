"""API smoke tests: health, reports, exceptions listing."""
from fastapi.testclient import TestClient


def _client():
    from app.main import app
    return TestClient(app)


def test_health():
    c = _client()
    assert c.get("/api/v1/health").json()["status"] == "ok"


def test_ready_reports_database():
    c = _client()
    r = c.get("/api/v1/ready")
    assert r.status_code == 200
    assert "database" in r.json()


def test_exceptions_csv_columns(db):
    """CSV export must contain exactly the five required columns."""
    import csv, io, uuid
    from app.models.orm import ExceptionRow
    row = ExceptionRow(
        issue_type="PAID_BUT_FAILED", order_ref="PG_TEST", payment_ref="pay_TEST",
        amount_paise=10000, explanation="Test row for exporter.",
        fingerprint=f"test-{uuid.uuid4()}", status="open",
    )
    db.add(row)
    db.commit()

    c = _client()
    r = c.get("/api/v1/reports/exceptions.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert rows, "expected at least the seeded row"
    assert list(rows[0].keys()) == [
        "issue_type", "order_id", "payment_id", "amount", "explanation"
    ]
    seeded = [x for x in rows if x["order_id"] == "PG_TEST"]
    assert seeded and seeded[0]["amount"] == "100.00"

    # cleanup
    db.delete(row)
    db.commit()


def test_exception_workflow(db):
    """List -> note -> resolve round-trip."""
    import uuid
    from app.models.orm import ExceptionRow, ExceptionNote
    row = ExceptionRow(
        issue_type="COD_SHORT_REMITTANCE", order_ref="PG_WF", payment_ref="AWB1",
        amount_paise=5000, explanation="Short by ₹50.",
        fingerprint=f"wf-{uuid.uuid4()}", status="open",
    )
    db.add(row)
    db.commit()

    c = _client()
    lst = c.get("/api/v1/exceptions?q=PG_WF").json()
    assert lst["total"] >= 1

    note = c.post(f"/api/v1/exceptions/{row.id}/notes", json={"note": "Chased courier"})
    assert note.status_code == 200

    res = c.post(f"/api/v1/exceptions/{row.id}/resolve")
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"

    detail = c.get(f"/api/v1/exceptions/{row.id}").json()
    assert detail["status"] == "resolved"
    assert len(detail["notes"]) == 1

    db.delete(row)  # cascade removes notes
    db.commit()
