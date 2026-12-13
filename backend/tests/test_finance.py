from datetime import date, datetime
from fastapi.testclient import TestClient

from app.main import app
from app.services.availability import IST_TZ
from app.services.finance_service import build_cashflow_pdf_bytes, compute_finance_summary


def test_finance_ist_daily_reset_and_net_cashflow():
    now_ist = datetime(2026, 12, 10, 9, 0, tzinfo=IST_TZ)
    invoices = [
        # Yesterday 11:55 PM IST -> counts in month, NOT today
        {"paid_amount": 1000, "method": "cash", "created_at": "2026-12-09T23:55:00+05:30"},
        # Today 12:10 AM IST -> counts in today AND month
        {"paid_amount": 500, "method": "upi", "created_at": "2026-12-10T00:10:00+05:30"},
        # Today 08:30 AM IST -> counts in today AND month
        {"paid_amount": 300, "method": "card", "created_at": "2026-12-10T08:30:00+05:30"},
    ]
    expenses = [
        {"expense_date": "2026-12-05", "category": "hospital_rent", "amount": 600, "payment_mode": "UPI"},
        {"expense_date": "2026-12-10", "category": "electricity", "amount": 200, "payment_mode": "Cash"},
    ]

    res = compute_finance_summary(
        invoices=invoices,
        expenses=expenses,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        now_ist=now_ist,
    )

    assert res["today_collection"]["total"] == 800.0
    assert res["today_collection"]["upi"] == 500.0
    assert res["today_collection"]["card"] == 300.0
    assert res["today_collection"]["cash"] == 0.0

    assert res["month_collection"]["total"] == 1800.0
    assert res["month_expenses"] == 800.0
    assert res["month_net_cashflow"] == 1000.0
    assert res["range"]["net_cash_flow"] == 1000.0
    assert res["range"]["expenses_by_category"]["hospital_rent"] == 600.0


def test_cashflow_pdf_generation_and_endpoint(monkeypatch):
    import app.main as main_mod

    sample_summary = compute_finance_summary(
        invoices=[{"paid_amount": 1500, "method": "upi", "created_at": "2026-12-10T10:00:00+05:30"}],
        expenses=[{"expense_date": "2026-12-10", "category": "dental_lab", "amount": 400, "payment_mode": "UPI", "description": "Crown"}],
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
    )

    pdf_bytes = build_cashflow_pdf_bytes(sample_summary, date(2026, 12, 1), date(2026, 12, 31))
    assert pdf_bytes.startswith(b"%PDF-1.")

    monkeypatch.setattr(main_mod, "get_finance_summary", lambda s, e: sample_summary)
    client = TestClient(app)
    resp = client.get("/api/v1/finance/statement/pdf?start_date=2026-12-01&end_date=2026-12-31")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF-1.")
