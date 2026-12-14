"use client";

import { useCallback, useEffect, useState } from "react";
import { getAuthHeaders } from "@/lib/staffRole";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface MoneyBucket {
  total: number;
  cash: number;
  upi: number;
  card: number;
}

interface ExpenseItem {
  id: string;
  expense_date: string;
  category: string;
  description: string;
  amount: number;
  payment_mode: string;
  vendor_name?: string | null;
}

interface FinanceSummary {
  today_ist: string;
  today_collection: MoneyBucket;
  month_collection: MoneyBucket;
  month_expenses: number;
  month_net_cashflow: number;
  range: {
    start_date: string;
    end_date: string;
    total_income: MoneyBucket;
    total_expense: number;
    net_cash_flow: number;
    expenses_by_category: Record<string, number>;
    expenses: ExpenseItem[];
  };
}

const CATEGORY_OPTIONS = [
  { key: "hospital_rent", label: "Hospital Rent" },
  { key: "electricity", label: "Electricity" },
  { key: "dental_lab", label: "Dental Lab" },
  { key: "nurse_salary", label: "Nurse Salary" },
  { key: "medicine_purchase", label: "Medicine Purchase" },
  { key: "equipment_maintenance", label: "Equipment Maintenance" },
  { key: "other", label: "Other" },
];

function getTodayIST(): string {
  return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
}

function getMonthStartIST(): string {
  return `${getTodayIST().slice(0, 7)}-01`;
}

function getLastMonthRange(): [string, string] {
  const today = new Date(`${getTodayIST()}T00:00:00`);
  const firstThisMonth = new Date(today.getFullYear(), today.getMonth(), 1);
  const lastPrevMonth = new Date(firstThisMonth.getTime() - 86400000);
  const firstPrevMonth = new Date(lastPrevMonth.getFullYear(), lastPrevMonth.getMonth(), 1);
  const fmt = (d: Date) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  return [fmt(firstPrevMonth), fmt(lastPrevMonth)];
}

export function FinancePanel() {
  const [startDate, setStartDate] = useState<string>(getMonthStartIST);
  const [endDate, setEndDate] = useState<string>(getTodayIST);
  const [summary, setSummary] = useState<FinanceSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  // Add Expense Form
  const [expDate, setExpDate] = useState<string>(getTodayIST);
  const [category, setCategory] = useState("hospital_rent");
  const [amount, setAmount] = useState("");
  const [paymentMode, setPaymentMode] = useState("UPI");
  const [vendorName, setVendorName] = useState("");
  const [description, setDescription] = useState("");
  const [saving, setSaving] = useState(false);

  const loadFinance = useCallback(async () => {
    try {
      const headers = await getAuthHeaders();
      const res = await fetch(
        `${API_BASE}/api/v1/finance/summary?start_date=${encodeURIComponent(startDate)}&end_date=${encodeURIComponent(endDate)}`,
        { cache: "no-store", headers }
      );
      if (!res.ok) throw new Error(`API error ${res.status}`);
      setSummary(await res.json());
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to load finance summary",
      });
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate]);

  useEffect(() => {
    loadFinance();
  }, [loadFinance]);

  async function handleAddExpense(e: React.FormEvent) {
    e.preventDefault();
    if (!amount || Number(amount) <= 0) return;
    setSaving(true);
    setFeedback(null);
    try {
      const authHeaders = await getAuthHeaders();
      const res = await fetch(`${API_BASE}/api/v1/finance/expenses`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders },
        body: JSON.stringify({
          expense_date: expDate,
          category,
          amount: Number(amount),
          payment_mode: paymentMode,
          vendor_name: vendorName.trim() || null,
          description: description.trim(),
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      setAmount("");
      setVendorName("");
      setDescription("");
      setFeedback({ type: "ok", msg: "Clinic expense recorded!" });
      await loadFinance();
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to save expense",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteExpense(id: string) {
    setFeedback(null);
    try {
      const headers = await getAuthHeaders();
      const res = await fetch(`${API_BASE}/api/v1/finance/expenses/${id}`, {
        method: "DELETE",
        headers,
      });
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      await loadFinance();
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to delete expense",
      });
    }
  }

  const pdfUrl = `${API_BASE}/api/v1/finance/statement/pdf?start_date=${encodeURIComponent(startDate)}&end_date=${encodeURIComponent(endDate)}`;

  async function handleDownloadPdf() {
    setFeedback(null);
    try {
      const headers = await getAuthHeaders();
      const res = await fetch(pdfUrl, { headers });
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `clinic-cashflow-${startDate}-to-${endDate}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to download PDF",
      });
    }
  }

  return (
    <div className="space-y-5">
      {feedback && (
        <div
          className={`rounded-xl border p-3 text-sm font-medium ${
            feedback.type === "ok"
              ? "bg-emerald-50 border-emerald-300 text-emerald-800"
              : "bg-rose-50 border-rose-300 text-rose-800"
          }`}
        >
          {feedback.type === "ok" ? "✅" : "⚠️"} {feedback.msg}
        </div>
      )}

      {/* Top IST KPI Cards */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
          <p className="text-xs font-semibold uppercase text-slate-500">
            Today&apos;s Collection (IST)
          </p>
          <p className="text-2xl font-bold text-slate-900 mt-1">
            ₹{(summary?.today_collection.total || 0).toLocaleString("en-IN")}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Cash ₹{summary?.today_collection.cash || 0} • UPI ₹{summary?.today_collection.upi || 0} • Card ₹{summary?.today_collection.card || 0}
          </p>
        </div>

        <div className="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
          <p className="text-xs font-semibold uppercase text-emerald-700">
            This Month&apos;s Collection
          </p>
          <p className="text-2xl font-bold text-emerald-700 mt-1">
            ₹{(summary?.month_collection.total || 0).toLocaleString("en-IN")}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Cash ₹{summary?.month_collection.cash || 0} • UPI ₹{summary?.month_collection.upi || 0}
          </p>
        </div>

        <div className="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
          <p className="text-xs font-semibold uppercase text-rose-700">
            This Month&apos;s Expenses
          </p>
          <p className="text-2xl font-bold text-rose-700 mt-1">
            ₹{(summary?.month_expenses || 0).toLocaleString("en-IN")}
          </p>
          <p className="text-xs text-slate-500 mt-1">Rent, Lab, Salaries &amp; Supplies</p>
        </div>

        <div className="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
          <p className="text-xs font-semibold uppercase text-slate-500">
            This Month Net Cash Flow
          </p>
          <p
            className={`text-2xl font-bold mt-1 ${
              (summary?.month_net_cashflow || 0) >= 0 ? "text-emerald-700" : "text-rose-700"
            }`}
          >
            ₹{(summary?.month_net_cashflow || 0).toLocaleString("en-IN")}
          </p>
          <p className="text-xs text-slate-500 mt-1">Resets daily at 00:00 IST</p>
        </div>
      </section>

      {/* Tax & Cash Flow Statement Bar */}
      <section className="rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              📊 Tax &amp; Cash Flow Statement Period
            </h2>
            <p className="text-xs text-slate-500">
              Select a preset or custom range, preview category totals, and export CA-ready PDF
            </p>
          </div>
          <button
            type="button"
            onClick={handleDownloadPdf}
            className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-bold text-white hover:bg-slate-800"
          >
            📄 Download Cash Flow PDF
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setStartDate(getMonthStartIST());
              setEndDate(getTodayIST());
            }}
            className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-semibold hover:bg-slate-100"
          >
            This Month
          </button>
          <button
            type="button"
            onClick={() => {
              const [s, e] = getLastMonthRange();
              setStartDate(s);
              setEndDate(e);
            }}
            className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-semibold hover:bg-slate-100"
          >
            Last Month
          </button>
          <button
            type="button"
            onClick={() => {
              setStartDate("2026-04-01");
              setEndDate("2027-03-31");
            }}
            className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-semibold hover:bg-slate-100"
          >
            FY 2026–27 (Apr–Mar)
          </button>
          <div className="flex items-center gap-2 ml-auto">
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <span className="text-xs text-slate-500">to</span>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </div>
        </div>

        {/* Range Preview Table */}
        {loading || !summary ? (
          <p className="text-sm text-slate-500">Loading statement...</p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-200 p-4 space-y-2 text-sm">
              <h3 className="font-bold text-slate-800">Range Summary ({startDate} to {endDate})</h3>
              <div className="flex justify-between">
                <span>Total Income (Cash/UPI/Card)</span>
                <span className="font-bold text-emerald-700">
                  ₹{summary.range.total_income.total.toLocaleString("en-IN")}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Total Expenses</span>
                <span className="font-bold text-rose-700">
                  ₹{summary.range.total_expense.toLocaleString("en-IN")}
                </span>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-2 font-bold">
                <span>Net Cash Flow (Profit / Loss)</span>
                <span className={summary.range.net_cash_flow >= 0 ? "text-emerald-700" : "text-rose-700"}>
                  ₹{summary.range.net_cash_flow.toLocaleString("en-IN")}
                </span>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 p-4 space-y-1.5 text-xs">
              <h3 className="font-bold text-sm text-slate-800 mb-2">Expenses by Category</h3>
              {CATEGORY_OPTIONS.map((c) => (
                <div key={c.key} className="flex justify-between text-slate-700">
                  <span>{c.label}</span>
                  <span className="font-semibold">
                    ₹{(summary.range.expenses_by_category[c.key] || 0).toLocaleString("en-IN")}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Add Expense Form + Ledger */}
      <div className="grid gap-5 lg:grid-cols-12">
        <section className="lg:col-span-5 rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
          <h2 className="text-base font-bold text-slate-900 mb-3">➕ Add Clinic Expense</h2>
          <form onSubmit={handleAddExpense} className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                {CATEGORY_OPTIONS.map((c) => (
                  <option key={c.key} value={c.key}>
                    {c.label}
                  </option>
                ))}
              </select>
              <input
                required
                type="number"
                min={1}
                step="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="Amount (₹) *"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={paymentMode}
                onChange={(e) => setPaymentMode(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="UPI">UPI</option>
                <option value="Cash">Cash</option>
                <option value="Bank Transfer">Bank Transfer</option>
                <option value="Card">Card</option>
              </select>
              <input
                required
                type="date"
                value={expDate}
                onChange={(e) => setExpDate(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <input
              value={vendorName}
              onChange={(e) => setVendorName(e.target.value)}
              placeholder="Vendor / Payee (optional)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Notes / Description (e.g. Monthly clinic rent)"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={saving}
              className="w-full rounded-xl bg-rose-600 py-2.5 text-sm font-bold text-white hover:bg-rose-700 disabled:opacity-50"
            >
              {saving ? "Saving..." : "💾 Record Expense"}
            </button>
          </form>
        </section>

        <section className="lg:col-span-7 rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
          <h2 className="text-base font-bold text-slate-900 mb-3">
            🧾 Expense Ledger ({summary?.range.expenses.length || 0})
          </h2>
          {!summary || summary.range.expenses.length === 0 ? (
            <p className="text-sm text-slate-500">No expenses recorded for this period.</p>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto">
              {summary.range.expenses.map((exp) => (
                <div
                  key={exp.id}
                  className="flex items-center justify-between gap-3 rounded-xl bg-slate-50 px-3.5 py-2.5 border border-slate-200 text-xs"
                >
                  <div>
                    <div className="font-bold text-slate-900">
                      {CATEGORY_OPTIONS.find((c) => c.key === exp.category)?.label || exp.category} — ₹
                      {Number(exp.amount).toLocaleString("en-IN")}
                    </div>
                    <div className="text-slate-500">
                      {exp.expense_date} • {exp.payment_mode}
                      {exp.vendor_name ? ` • ${exp.vendor_name}` : ""}
                      {exp.description ? ` — ${exp.description}` : ""}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDeleteExpense(exp.id)}
                    className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-rose-600 font-bold hover:bg-rose-50"
                    title="Delete expense"
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
