"use client";

import { useCallback, useEffect, useState } from "react";
import { BlockedSlotItem, CalendarAppointment, DayCalendar } from "@/components/DayCalendar";
import { FinancePanel } from "@/components/FinancePanel";
import { getAuthHeaders, useStaffRole } from "@/lib/staffRole";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface PatientInfo {
  id: string;
  full_name: string;
  phone: string;
  age?: number | null;
  patient_allergies?: { allergen_name: string }[];
  patient_conditions?: { condition_name: string }[];
}

interface AppointmentItem extends CalendarAppointment {
  scheduled_end?: string;
}

interface RevenueSummary {
  total_billed: number;
  total_collected: number;
  pending_balance: number;
  by_method: { cash: number; upi: number; card: number };
}

interface SafetyAlert {
  drug_name: string;
  conflict_type: "allergy" | "condition";
  conflict_target: string;
  severity: "warning" | "critical";
  alert_message_en: string;
  alert_message_ta: string;
  safe_alternative?: string | null;
}

interface PrescriptionDraft {
  drug_name: string;
  dosage: string;
  frequency: string;
  duration_days: number;
}

interface FollowUpReminderItem {
  id: string;
  scheduled_for: string;
  reminder_type: string;
  status: string;
  patients?: { full_name: string; phone: string } | null;
  treatment_plans?: {
    treatment_type: string;
    completed_sittings: number;
    total_sittings: number;
  } | null;
}

const PROCEDURE_OPTIONS = [
  "Consultation",
  "Scaling & Polishing",
  "Extraction",
  "Root Canal (RCT)",
  "Composite Filling",
  "Crown / Bridge",
  "X-Ray",
];

function formatTimeIST(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString("en-IN", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
      timeZone: "Asia/Kolkata",
    });
  } catch {
    return iso;
  }
}

export default function DoctorDashboardPage() {
  const { isDoctorOrAdmin } = useStaffRole();
  const [appointments, setAppointments] = useState<AppointmentItem[]>([]);
  const [blockedSlots, setBlockedSlots] = useState<BlockedSlotItem[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>(() =>
    new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" })
  );
  const [viewMode, setViewMode] = useState<"calendar" | "list">("calendar");
  const [doctorTab, setDoctorTab] = useState<"clinical" | "finance">("clinical");
  const [revenue, setRevenue] = useState<RevenueSummary>({
    total_billed: 0,
    total_collected: 0,
    pending_balance: 0,
    by_method: { cash: 0, upi: 0, card: 0 },
  });
  const [digest, setDigest] = useState<string>("");
  const [selectedAppt, setSelectedAppt] = useState<AppointmentItem | null>(null);

  // Clinical & Billing form state
  const [diagnosis, setDiagnosis] = useState("");
  const [procedures, setProcedures] = useState<string[]>([]);
  const [notes, setNotes] = useState("");
  const [drugInput, setDrugInput] = useState("");
  const [dosageInput, setDosageInput] = useState("500mg");
  const [freqInput, setFreqInput] = useState("1-0-1");
  const [daysInput, setDaysInput] = useState(5);
  const [prescriptions, setPrescriptions] = useState<PrescriptionDraft[]>([]);
  const [safetyAlerts, setSafetyAlerts] = useState<SafetyAlert[]>([]);
  const [totalAmount, setTotalAmount] = useState<number>(500);
  const [paidAmount, setPaidAmount] = useState<number>(500);
  const [paymentMethod, setPaymentMethod] = useState<"cash" | "upi" | "card" | "pending">("upi");

  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  // Follow-Up Reminders state
  const [reminders, setReminders] = useState<FollowUpReminderItem[]>([]);
  const [followUpType, setFollowUpType] = useState("Root Canal");
  const [totalSittings, setTotalSittings] = useState(3);
  const [schedulingPlan, setSchedulingPlan] = useState(false);

  // Block Time / Holiday modal state
  const [showBlockModal, setShowBlockModal] = useState(false);
  const [blockDate, setBlockDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [blockStart, setBlockStart] = useState("13:00");
  const [blockEnd, setBlockEnd] = useState("14:00");
  const [blockReason, setBlockReason] = useState("Doctor Unavailable");

  const loadDashboard = useCallback(async () => {
    try {
      const headers = await getAuthHeaders();
      const [dashRes, apptRes, fuRes] = await Promise.all([
        fetch(`${API_BASE}/api/v1/doctor/dashboard`, { cache: "no-store", headers }),
        fetch(`${API_BASE}/api/v1/appointments?date=${encodeURIComponent(selectedDate)}`, {
          cache: "no-store",
        }),
        fetch(`${API_BASE}/api/v1/follow-ups`, { cache: "no-store" }),
      ]);
      if (!dashRes.ok) throw new Error(`API error ${dashRes.status}`);
      const data = await dashRes.json();
      if (data.revenue) setRevenue(data.revenue);
      setDigest(data.morning_digest_ta || "");

      if (apptRes.ok) {
        const apptData = await apptRes.json();
        const dayAppts: AppointmentItem[] = apptData.appointments || [];
        setAppointments(dayAppts);
        setBlockedSlots(apptData.blocked_slots || []);
        if (dayAppts.length > 0 && (!selectedAppt || !dayAppts.some((a) => a.id === selectedAppt.id))) {
          setSelectedAppt(dayAppts[0]);
        } else if (dayAppts.length === 0) {
          setSelectedAppt(null);
        }
      }

      if (fuRes.ok) {
        const fuData = await fuRes.json();
        setReminders(fuData.reminders || []);
      }
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to load doctor dashboard",
      });
    }
  }, [selectedAppt, selectedDate]);

  function shiftSelectedDate(days: number) {
    const d = new Date(`${selectedDate}T00:00:00`);
    d.setDate(d.getDate() + days);
    setSelectedDate(d.toISOString().slice(0, 10));
  }

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  function toggleProcedure(proc: string) {
    setProcedures((prev) =>
      prev.includes(proc) ? prev.filter((p) => p !== proc) : [...prev, proc]
    );
  }

  async function handleCheckAndAddDrug() {
    if (!selectedAppt || !drugInput.trim()) return;
    setFeedback(null);
    setSafetyAlerts([]);

    try {
      const res = await fetch(`${API_BASE}/api/v1/doctor/safety-check`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_id: selectedAppt.patients.id,
          drug_name: drugInput.trim(),
        }),
      });
      const alerts: SafetyAlert[] = await res.json();
      setSafetyAlerts(alerts);

      const hasCritical = alerts.some((a) => a.severity === "critical");
      if (!hasCritical) {
        setPrescriptions((prev) => [
          ...prev,
          {
            drug_name: drugInput.trim(),
            dosage: dosageInput,
            frequency: freqInput,
            duration_days: daysInput,
          },
        ]);
        setDrugInput("");
      }
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Safety check failed",
      });
    }
  }

  async function handleSaveVisit() {
    if (!selectedAppt) return;
    setSaving(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/doctor/visits`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          appointment_id: selectedAppt.id,
          diagnosis,
          procedures_performed: procedures,
          clinical_notes: notes,
          prescriptions,
          total_amount: totalAmount,
          paid_amount: paidAmount,
          payment_method: paymentMethod,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      setFeedback({ type: "ok", msg: "Clinical visit, prescriptions & billing saved!" });
      setPrescriptions([]);
      setSafetyAlerts([]);
      await loadDashboard();
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to save visit",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleScheduleFollowUp() {
    if (!selectedAppt) return;
    setSchedulingPlan(true);
    setFeedback(null);
    try {
      const reminderTypes =
        followUpType === "Scaling" ? ["6_month_recall"] : ["24h_before", "2h_before"];
      const res = await fetch(`${API_BASE}/api/v1/follow-ups`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_id: selectedAppt.patients.id,
          appointment_id: selectedAppt.id,
          treatment_type: followUpType,
          total_sittings: totalSittings,
          completed_sittings: 1,
          reminder_types: reminderTypes,
        }),
      });
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      setFeedback({
        type: "ok",
        msg: `Scheduled ${followUpType} (${totalSittings} sittings) & Tamil WhatsApp reminders!`,
      });
      await loadDashboard();
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to schedule follow-up",
      });
    } finally {
      setSchedulingPlan(false);
    }
  }

  async function handleRunDueReminders() {
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/reminders/run-due?force=true`, { method: "POST" });
      const data = await res.json();
      setFeedback({
        type: "ok",
        msg: `Processed ${data.processed} due reminder(s): ${data.sent} sent, ${data.failed} failed.`,
      });
      await loadDashboard();
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to trigger reminders",
      });
    }
  }

  async function handleBlockSlot(e: React.FormEvent) {
    e.preventDefault();
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/clinic/blocked-slots`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          start_time: `${blockDate}T${blockStart}:00+05:30`,
          end_time: `${blockDate}T${blockEnd}:00+05:30`,
          reason: blockReason,
        }),
      });
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      setShowBlockModal(false);
      setFeedback({
        type: "ok",
        msg: `Blocked ${blockDate} (${blockStart}–${blockEnd}) from public self-booking.`,
      });
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to block slot",
      });
    }
  }

  const checkedInCount = appointments.filter((a) => a.status === "checked_in").length;
  const completedCount = appointments.filter((a) => a.status === "checked_out").length;

  return (
    <main className="min-h-screen bg-slate-100 p-4 md:p-6">
      <div className="mx-auto max-w-6xl space-y-5">
        {/* Doctor Workspace Section Tabs */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex rounded-xl bg-white border border-slate-200 p-1 text-sm font-bold shadow-xs">
            <button
              type="button"
              onClick={() => setDoctorTab("clinical")}
              className={`rounded-lg px-4 py-2 transition ${
                doctorTab === "clinical" ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              🩺 Clinical &amp; Calendar
            </button>
            {isDoctorOrAdmin && (
              <button
                type="button"
                onClick={() => setDoctorTab("finance")}
                className={`rounded-lg px-4 py-2 transition ${
                  doctorTab === "finance" ? "bg-emerald-600 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                💰 Finance &amp; Cash Flow (Tax PDF)
              </button>
            )}
          </div>
        </div>

        {isDoctorOrAdmin && doctorTab === "finance" ? (
          <FinancePanel />
        ) : (
          <>
        {/* Top KPI Cards */}
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
            <p className="text-xs font-semibold uppercase text-slate-500">Patients Today</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{appointments.length}</p>
            <p className="text-xs text-slate-600 mt-1">
              Checked In: {checkedInCount} • Done: {completedCount}
            </p>
          </div>
          {isDoctorOrAdmin && (
            <>
              <div className="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
                <p className="text-xs font-semibold uppercase text-slate-500">Total Billed</p>
                <p className="text-2xl font-bold text-slate-900 mt-1">
                  ₹{revenue.total_billed.toLocaleString("en-IN")}
                </p>
                <p className="text-xs text-slate-500 mt-1">All recorded visits</p>
              </div>
              <div className="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
                <p className="text-xs font-semibold uppercase text-emerald-700">Collected</p>
                <p className="text-2xl font-bold text-emerald-700 mt-1">
                  ₹{revenue.total_collected.toLocaleString("en-IN")}
                </p>
                <p className="text-xs text-slate-600 mt-1">
                  Cash ₹{revenue.by_method.cash} • UPI ₹{revenue.by_method.upi} • Card ₹{revenue.by_method.card}
                </p>
              </div>
              <div className="rounded-2xl bg-white p-4 shadow-sm border border-slate-200">
                <p className="text-xs font-semibold uppercase text-amber-700">Pending Balance</p>
                <p className="text-2xl font-bold text-amber-700 mt-1">
                  ₹{revenue.pending_balance.toLocaleString("en-IN")}
                </p>
                <p className="text-xs text-slate-500 mt-1">Unpaid / partial invoices</p>
              </div>
            </>
          )}
        </section>

        {/* Morning WhatsApp Digest Preview */}
        {digest && (
          <section className="rounded-2xl bg-emerald-950 text-emerald-50 p-4 shadow-sm flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-emerald-300 mb-1">
                📲 Automated Morning WhatsApp Digest Preview (8:00 AM IST)
              </p>
              <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">{digest}</pre>
            </div>
            <button
              type="button"
              onClick={() => setShowBlockModal(true)}
              className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-700"
            >
              🚫 Block Time / Holiday
            </button>
          </section>
        )}

        {showBlockModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
            <form
              onSubmit={handleBlockSlot}
              className="w-full max-w-md rounded-2xl bg-white p-6 shadow-lg space-y-4"
            >
              <h3 className="text-lg font-bold text-slate-900">🚫 Block Time / Holiday</h3>
              <input
                type="date"
                required
                value={blockDate}
                onChange={(e) => setBlockDate(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <div className="grid grid-cols-2 gap-3">
                <input
                  type="time"
                  required
                  value={blockStart}
                  onChange={(e) => setBlockStart(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="time"
                  required
                  value={blockEnd}
                  onChange={(e) => setBlockEnd(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <input
                value={blockReason}
                onChange={(e) => setBlockReason(e.target.value)}
                placeholder="Reason (e.g. Lunch / Leave / Emergency)"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowBlockModal(false)}
                  className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-rose-600 px-4 py-2 text-sm font-bold text-white hover:bg-rose-700"
                >
                  Save Block
                </button>
              </div>
            </form>
          </div>
        )}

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

        {/* Main 2-Column Workspace */}
        <section className="grid gap-5 lg:grid-cols-12">
          {/* Left: Date Navigation + Day-View Calendar / List Toggle */}
          <div className="lg:col-span-6 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white p-3 border border-slate-200 shadow-xs">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => shiftSelectedDate(-1)}
                  className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-bold hover:bg-slate-100"
                >
                  &lt; Prev
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setSelectedDate(new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }))
                  }
                  className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800"
                >
                  Today
                </button>
                <button
                  type="button"
                  onClick={() => shiftSelectedDate(1)}
                  className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-bold hover:bg-slate-100"
                >
                  Next &gt;
                </button>
                <input
                  type="date"
                  value={selectedDate}
                  onChange={(e) => setSelectedDate(e.target.value)}
                  className="rounded-lg border border-slate-200 px-2 py-1 text-xs font-semibold"
                />
              </div>

              <div className="flex rounded-lg bg-slate-100 p-0.5 text-xs font-bold">
                <button
                  type="button"
                  onClick={() => setViewMode("calendar")}
                  className={`rounded-md px-2.5 py-1 ${
                    viewMode === "calendar" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
                  }`}
                >
                  Calendar View
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("list")}
                  className={`rounded-md px-2.5 py-1 ${
                    viewMode === "list" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
                  }`}
                >
                  List View
                </button>
              </div>
            </div>

            {viewMode === "calendar" ? (
              <DayCalendar
                selectedDate={selectedDate}
                appointments={appointments}
                blockedSlots={blockedSlots}
                selectedAppointmentId={selectedAppt?.id}
                onSelectAppointment={(appt) => {
                  setSelectedAppt(appt);
                  setSafetyAlerts([]);
                  setPrescriptions([]);
                  setFeedback(null);
                }}
                onDataChanged={loadDashboard}
              />
            ) : appointments.length === 0 ? (
              <div className="rounded-2xl bg-white p-6 text-sm text-slate-500 border border-slate-200">
                No appointments scheduled for {selectedDate}.
              </div>
            ) : (
              appointments.map((appt) => {
                const isSelected = selectedAppt?.id === appt.id;
                const allergies = appt.patients?.patient_allergies || [];
                const conditions = appt.patients?.patient_conditions || [];
                return (
                  <button
                    key={appt.id}
                    onClick={() => {
                      setSelectedAppt(appt);
                      setSafetyAlerts([]);
                      setPrescriptions([]);
                      setFeedback(null);
                    }}
                    className={`w-full text-left rounded-2xl p-4 border transition shadow-sm ${
                      isSelected
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-white text-slate-900 border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-base">
                        {appt.patients?.full_name}
                        {appt.patients?.age ? ` (${appt.patients.age})` : ""}
                      </span>
                      <span
                        className={`text-xs font-semibold px-2.5 py-0.5 rounded-full ${
                          isSelected ? "bg-slate-700 text-slate-100" : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {appt.status}
                      </span>
                    </div>
                    <p className={`text-xs mt-1 ${isSelected ? "text-slate-300" : "text-slate-500"}`}>
                      🕒 {formatTimeIST(appt.scheduled_start)} • {appt.chief_complaint || "Routine checkup"}
                    </p>
                    {(allergies.length > 0 || conditions.length > 0) && (
                      <div className="flex flex-wrap gap-1.5 mt-2">
                        {allergies.map((a) => (
                          <span
                            key={a.allergen_name}
                            className="rounded bg-rose-600 px-2 py-0.5 text-xs font-bold text-white"
                          >
                            🚨 {a.allergen_name}
                          </span>
                        ))}
                        {conditions.map((c) => (
                          <span
                            key={c.condition_name}
                            className="rounded bg-amber-500 px-2 py-0.5 text-xs font-bold text-slate-950"
                          >
                            🩺 {c.condition_name}
                          </span>
                        ))}
                      </div>
                    )}
                  </button>
                );
              })
            )}
          </div>

          {/* Right: Clinical Notes, Safety-Checked Rx & Billing */}
          <div className="lg:col-span-6">
            {!selectedAppt ? (
              <div className="rounded-2xl bg-white p-8 text-center text-slate-500 border border-slate-200">
                Select a patient on the left to record diagnosis, prescriptions, and billing.
              </div>
            ) : (
              <div className="rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-5">
                <div className="border-b border-slate-100 pb-3">
                  <h2 className="text-xl font-bold text-slate-900">
                    🩺 {selectedAppt.patients?.full_name}
                  </h2>
                  <p className="text-sm text-slate-500">
                    Complaint: {selectedAppt.chief_complaint || "-"} • Phone: {selectedAppt.patients?.phone}
                  </p>
                </div>

                {/* Procedures */}
                <div>
                  <label className="block text-sm font-semibold text-slate-700 mb-2">
                    Procedures Performed
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {PROCEDURE_OPTIONS.map((proc) => (
                      <button
                        type="button"
                        key={proc}
                        onClick={() => toggleProcedure(proc)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold border transition ${
                          procedures.includes(proc)
                            ? "bg-slate-900 text-white border-slate-900"
                            : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                        }`}
                      >
                        {proc}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Diagnosis & Notes */}
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1">Diagnosis</label>
                    <input
                      value={diagnosis}
                      onChange={(e) => setDiagnosis(e.target.value)}
                      placeholder="e.g., Acute pulpitis #36"
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1">Clinical Notes</label>
                    <input
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="Follow-up in 5 days"
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                {/* Safety-Checked Prescription Builder */}
                <div className="rounded-xl bg-slate-50 p-4 border border-slate-200 space-y-3">
                  <label className="block text-sm font-bold text-slate-800">
                    💊 Prescription (Deterministic Drug Safety Check)
                  </label>
                  <div className="grid gap-2 sm:grid-cols-5">
                    <input
                      value={drugInput}
                      onChange={(e) => setDrugInput(e.target.value)}
                      placeholder="Medicine (e.g. Amoxicillin)"
                      className="sm:col-span-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <input
                      value={dosageInput}
                      onChange={(e) => setDosageInput(e.target.value)}
                      placeholder="500mg"
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <input
                      value={freqInput}
                      onChange={(e) => setFreqInput(e.target.value)}
                      placeholder="1-0-1"
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <button
                      type="button"
                      onClick={handleCheckAndAddDrug}
                      className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-bold text-white hover:bg-slate-800"
                    >
                      Check &amp; Add
                    </button>
                  </div>

                  {/* Deterministic Safety Alerts */}
                  {safetyAlerts.map((alert, idx) => (
                    <div
                      key={idx}
                      className={`rounded-xl p-3 border text-sm ${
                        alert.severity === "critical"
                          ? "bg-rose-100 border-rose-400 text-rose-900"
                          : "bg-amber-100 border-amber-400 text-amber-900"
                      }`}
                    >
                      <p className="font-bold">🚨 {alert.alert_message_en}</p>
                      <p className="mt-1">{alert.alert_message_ta}</p>
                      {alert.safe_alternative && (
                        <p className="mt-1 text-xs font-semibold">
                          ✅ Safe alternative: {alert.safe_alternative}
                        </p>
                      )}
                    </div>
                  ))}

                  {prescriptions.length > 0 && (
                    <ul className="space-y-1 text-sm">
                      {prescriptions.map((rx, i) => (
                        <li key={i} className="flex items-center justify-between bg-white px-3 py-1.5 rounded-lg border border-slate-200">
                          <span>
                            ✅ <strong>{rx.drug_name}</strong> — {rx.dosage} ({rx.frequency}) × {rx.duration_days}d
                          </span>
                          <button
                            type="button"
                            onClick={() => setPrescriptions((p) => p.filter((_, idx) => idx !== i))}
                            className="text-xs text-rose-600 font-semibold"
                          >
                            Remove
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Billing Section */}
                <div className="grid gap-3 sm:grid-cols-3 border-t border-slate-100 pt-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1">Total Bill (₹)</label>
                    <input
                      type="number"
                      min={0}
                      value={totalAmount}
                      onChange={(e) => setTotalAmount(Number(e.target.value))}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1">Paid Amount (₹)</label>
                    <input
                      type="number"
                      min={0}
                      value={paidAmount}
                      onChange={(e) => setPaidAmount(Number(e.target.value))}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 mb-1">Payment Method</label>
                    <select
                      value={paymentMethod}
                      onChange={(e) =>
                        setPaymentMethod(e.target.value as "cash" | "upi" | "card" | "pending")
                      }
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white"
                    >
                      <option value="upi">UPI (GPay / PhonePe)</option>
                      <option value="cash">Cash</option>
                      <option value="card">Card</option>
                      <option value="pending">Pending</option>
                    </select>
                  </div>
                </div>

                <button
                  type="button"
                  disabled={saving}
                  onClick={handleSaveVisit}
                  className="w-full rounded-xl bg-emerald-600 py-3.5 text-sm font-bold text-white hover:bg-emerald-700 active:scale-95 disabled:opacity-50 transition"
                >
                  {saving ? "Saving..." : "💾 Save Clinical Visit & Billing"}
                </button>

                {/* Multi-Sitting Follow-Up Reminders */}
                <div className="border-t border-slate-100 pt-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-slate-800">
                      🔄 Schedule Multi-Sitting Follow-Up (Tamil WhatsApp)
                    </h3>
                    <button
                      type="button"
                      onClick={handleRunDueReminders}
                      className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
                    >
                      📲 Send Due Reminders Now
                    </button>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-3">
                    <select
                      value={followUpType}
                      onChange={(e) => setFollowUpType(e.target.value)}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white"
                    >
                      <option value="Root Canal">Root Canal (RCT)</option>
                      <option value="Braces Adjustment">Braces Adjustment</option>
                      <option value="Scaling">Scaling (6-Month Recall)</option>
                      <option value="Crown Fitting">Crown Fitting</option>
                    </select>
                    <input
                      type="number"
                      min={1}
                      max={24}
                      value={totalSittings}
                      onChange={(e) => setTotalSittings(Number(e.target.value))}
                      placeholder="Total Sittings"
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                    <button
                      type="button"
                      disabled={schedulingPlan}
                      onClick={handleScheduleFollowUp}
                      className="rounded-xl bg-indigo-600 px-3 py-2 text-xs font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
                    >
                      {schedulingPlan ? "Scheduling..." : "➕ Schedule Reminders"}
                    </button>
                  </div>
                  {reminders.length > 0 && (
                    <div className="space-y-1.5 max-h-40 overflow-y-auto">
                      {reminders.slice(0, 6).map((r) => (
                        <div
                          key={r.id}
                          className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs border border-slate-200"
                        >
                          <span>
                            <strong>{r.patients?.full_name || "Patient"}</strong> •{" "}
                            {r.treatment_plans?.treatment_type || "Follow-Up"} ({r.reminder_type})
                          </span>
                          <span className="rounded-full bg-white border border-slate-300 px-2 py-0.5 font-semibold">
                            {r.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </section>
          </>
        )}
      </div>
    </main>
  );
}
