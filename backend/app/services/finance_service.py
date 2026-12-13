from collections import defaultdict
from datetime import date, datetime
from io import BytesIO
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.availability import IST_TZ

CATEGORY_LABELS: dict[str, str] = {
    "hospital_rent": "Hospital Rent",
    "electricity": "Electricity",
    "dental_lab": "Dental Lab",
    "nurse_salary": "Nurse Salary",
    "medicine_purchase": "Medicine Purchase",
    "equipment_maintenance": "Equipment Maintenance",
    "other": "Other",
}


def _to_ist_date(iso_str: str) -> date:
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST_TZ)
    return dt.astimezone(IST_TZ).date()


def _init_bucket() -> dict[str, float]:
    return {"total": 0.0, "cash": 0.0, "upi": 0.0, "card": 0.0}


def _add_invoice_to_bucket(bucket: dict[str, float], inv: dict) -> None:
    paid = float(inv.get("paid_amount") or 0.0)
    if paid <= 0:
        return
    bucket["total"] += paid
    method = (inv.get("method") or "").lower()
    if method in ("cash", "upi", "card"):
        bucket[method] += paid


def compute_finance_summary(
    invoices: list[dict],
    expenses: list[dict],
    start_date: date,
    end_date: date,
    now_ist: Optional[datetime] = None,
) -> dict:
    """
    Compute IST-aligned Today's Collection (auto-resets at 00:00 IST),
    This Month's Collection/Expenses/Net, and range-filtered Tax/Cash-Flow data.
    """
    current_ist = (now_ist or datetime.now(IST_TZ)).astimezone(IST_TZ)
    today_ist = current_ist.date()
    month_start_ist = today_ist.replace(day=1)

    today_col = _init_bucket()
    month_col = _init_bucket()
    range_income = _init_bucket()
    daily_map: dict[str, dict[str, float]] = defaultdict(_init_bucket)

    for inv in invoices:
        created_at = inv.get("created_at")
        if not created_at:
            continue
        inv_date = _to_ist_date(created_at)

        if inv_date == today_ist:
            _add_invoice_to_bucket(today_col, inv)
        if month_start_ist <= inv_date <= today_ist:
            _add_invoice_to_bucket(month_col, inv)
        if start_date <= inv_date <= end_date:
            _add_invoice_to_bucket(range_income, inv)
            _add_invoice_to_bucket(daily_map[inv_date.isoformat()], inv)

    month_exp = 0.0
    range_exp = 0.0
    by_category: dict[str, float] = {k: 0.0 for k in CATEGORY_LABELS}
    range_expenses_list: list[dict] = []

    for exp in expenses:
        exp_date_raw = exp.get("expense_date")
        if not exp_date_raw:
            continue
        exp_date = date.fromisoformat(str(exp_date_raw)[:10])
        amt = float(exp.get("amount") or 0.0)

        if month_start_ist <= exp_date <= today_ist:
            month_exp += amt
        if start_date <= exp_date <= end_date:
            range_exp += amt
            cat = exp.get("category") or "other"
            by_category[cat] = by_category.get(cat, 0.0) + amt
            range_expenses_list.append(exp)

    daily_income = [
        {"date": d, **vals} for d, vals in sorted(daily_map.items(), key=lambda x: x[0])
    ]

    return {
        "today_ist": today_ist.isoformat(),
        "today_collection": today_col,
        "month_collection": month_col,
        "month_expenses": month_exp,
        "month_net_cashflow": month_col["total"] - month_exp,
        "range": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "total_income": range_income,
            "total_expense": range_exp,
            "net_cash_flow": range_income["total"] - range_exp,
            "expenses_by_category": by_category,
            "daily_income": daily_income,
            "expenses": range_expenses_list,
        },
    }


def build_cashflow_pdf_bytes(summary: dict, start_date: date, end_date: date) -> bytes:
    """Generate a clean, printable Clinic Cash Flow & Tax Statement PDF using ReportLab."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = []

    period_str = f"{start_date.strftime('%d %b %Y')} - {end_date.strftime('%d %b %Y')}"
    gen_str = datetime.now(IST_TZ).strftime("%d %b %Y, %I:%M %p IST")

    elements.append(Paragraph("<b>Dental Hospital AI — Clinic Cash Flow & Tax Statement</b>", styles["Title"]))
    elements.append(Paragraph(f"Statement Period: <b>{period_str}</b> &nbsp;|&nbsp; Generated: {gen_str}", styles["Normal"]))
    elements.append(Spacer(1, 14))

    rng = summary["range"]
    inc = rng["total_income"]
    net = rng["net_cash_flow"]

    # Executive Summary Table
    elements.append(Paragraph("<b>1. Executive Summary</b>", styles["Heading2"]))
    summary_rows = [
        ["Metric", "Amount (INR)"],
        ["Total Income (All Modes)", f"Rs. {inc['total']:,.2f}"],
        ["  - Cash Collection", f"Rs. {inc['cash']:,.2f}"],
        ["  - UPI Collection", f"Rs. {inc['upi']:,.2f}"],
        ["  - Card Collection", f"Rs. {inc['card']:,.2f}"],
        ["Total Clinic Expenses", f"Rs. {rng['total_expense']:,.2f}"],
        ["Net Cash Flow (Profit / Loss)", f"Rs. {net:,.2f}"],
    ]
    t_sum = Table(summary_rows, colWidths=[300, 180])
    t_sum.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#ecfdf5") if net >= 0 else colors.HexColor("#fef2f2")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(t_sum)
    elements.append(Spacer(1, 14))

    # Category-wise Expenses
    elements.append(Paragraph("<b>2. Expense Summary by Category</b>", styles["Heading2"]))
    cat_rows = [["Category", "Amount (INR)"]]
    for cat_key, label in CATEGORY_LABELS.items():
        amt = rng["expenses_by_category"].get(cat_key, 0.0)
        cat_rows.append([label, f"Rs. {amt:,.2f}"])
    t_cat = Table(cat_rows, colWidths=[300, 180])
    t_cat.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(t_cat)
    elements.append(Spacer(1, 14))

    # Daily Income Summary
    elements.append(Paragraph("<b>3. Daily Income Summary</b>", styles["Heading2"]))
    daily_rows = [["Date", "Cash", "UPI", "Card", "Total (INR)"]]
    for d in rng["daily_income"]:
        daily_rows.append([d["date"], f"{d['cash']:,.0f}", f"{d['upi']:,.0f}", f"{d['card']:,.0f}", f"{d['total']:,.2f}"])
    if len(daily_rows) == 1:
        daily_rows.append(["No income entries in this period", "-", "-", "-", "0.00"])
    t_day = Table(daily_rows, colWidths=[110, 85, 85, 85, 115])
    t_day.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(t_day)
    elements.append(Spacer(1, 14))

    # Itemized Expense Ledger
    elements.append(Paragraph("<b>4. Itemized Expense Ledger</b>", styles["Heading2"]))
    exp_rows = [["Date", "Category", "Description / Vendor", "Mode", "Amount (INR)"]]
    for e in rng["expenses"]:
        desc = e.get("description") or e.get("vendor_name") or "-"
        cat_label = CATEGORY_LABELS.get(e.get("category", "other"), "Other")
        exp_rows.append([
            str(e.get("expense_date", ""))[:10],
            cat_label,
            desc[:40],
            e.get("payment_mode", "-"),
            f"{float(e.get('amount') or 0):,.2f}",
        ])
    if len(exp_rows) == 1:
        exp_rows.append(["No expenses recorded in this period", "-", "-", "-", "0.00"])
    t_exp = Table(exp_rows, colWidths=[75, 105, 155, 65, 80])
    t_exp.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ALIGN", (4, 0), (4, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(t_exp)

    doc.build(elements)
    return buf.getvalue()
