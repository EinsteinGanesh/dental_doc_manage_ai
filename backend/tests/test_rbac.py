from datetime import date
from fastapi.testclient import TestClient

from app.auth import CurrentStaff, verify_staff_token
from app.main import app
from app.services.finance_service import compute_finance_summary


def test_nurse_forbidden_on_finance_endpoints(monkeypatch):
    import app.main as main_mod

    app.dependency_overrides[verify_staff_token] = lambda: CurrentStaff(
        id="nurse-1", full_name="Priya", role="nurse"
    )
    try:
        client = TestClient(app)
        res_summary = client.get("/api/v1/finance/summary")
        assert res_summary.status_code == 403

        res_pdf = client.get("/api/v1/finance/statement/pdf")
        assert res_pdf.status_code == 403

        monkeypatch.setattr(
            main_mod,
            "get_doctor_dashboard_data",
            lambda: {
                "appointments": [{"id": "a1"}],
                "revenue": {"total_billed": 1000, "total_collected": 1000, "pending_balance": 0, "by_method": {"cash": 1000, "upi": 0, "card": 0}},
                "morning_digest_ta": "Secret revenue",
            },
        )
        res_dash = client.get("/api/v1/doctor/dashboard")
        assert res_dash.status_code == 200
        assert res_dash.json()["revenue"] is None
        assert res_dash.json()["morning_digest_ta"] is None
    finally:
        app.dependency_overrides.clear()


def test_doctor_allowed_on_finance_endpoints(monkeypatch):
    import app.main as main_mod

    sample_summary = compute_finance_summary(
        invoices=[{"paid_amount": 1500, "method": "upi", "created_at": "2026-12-10T10:00:00+05:30"}],
        expenses=[],
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
    )
    monkeypatch.setattr(main_mod, "get_finance_summary", lambda s, e: sample_summary)

    app.dependency_overrides[verify_staff_token] = lambda: CurrentStaff(
        id="doc-1", full_name="Dr. Karthik", role="doctor"
    )
    try:
        client = TestClient(app)
        res_summary = client.get("/api/v1/finance/summary?start_date=2026-12-01&end_date=2026-12-31")
        assert res_summary.status_code == 200

        res_pdf = client.get("/api/v1/finance/statement/pdf?start_date=2026-12-01&end_date=2026-12-31")
        assert res_pdf.status_code == 200
        assert res_pdf.headers["content-type"] == "application/pdf"
    finally:
        app.dependency_overrides.clear()
