"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type AppointmentStatus =
  | "scheduled"
  | "checked_in"
  | "in_chair"
  | "billing"
  | "checked_out"
  | "cancelled"
  | "no_show";

interface PatientInfo {
  id: string;
  full_name: string;
  phone: string;
  age?: number | null;
  patient_allergies?: { allergen_name: string }[];
  patient_conditions?: { condition_name: string }[];
}

interface AppointmentItem {
  id: string;
  scheduled_start: string;
  scheduled_end: string;
  chief_complaint?: string | null;
  status: AppointmentStatus;
  checked_in_at?: string | null;
  checked_out_at?: string | null;
  patients: PatientInfo;
}

const STATUS_META: Record<
  AppointmentStatus,
  { labelTa: string; labelEn: string; badgeClass: string }
> = {
  scheduled: {
    labelTa: "திட்டமிட்டது",
    labelEn: "Scheduled",
    badgeClass: "bg-amber-50 text-amber-700 border-amber-200",
  },
  checked_in: {
    labelTa: "உள்ளே",
    labelEn: "Checked In",
    badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
  },
  in_chair: {
    labelTa: "சிகிச்சையில்",
    labelEn: "In Chair",
    badgeClass: "bg-sky-50 text-sky-700 border-sky-200",
  },
  billing: {
    labelTa: "பில்லிங்",
    labelEn: "Billing",
    badgeClass: "bg-indigo-50 text-indigo-700 border-indigo-200",
  },
  checked_out: {
    labelTa: "வெளியே",
    labelEn: "Checked Out",
    badgeClass: "bg-slate-100 text-slate-600 border-slate-200",
  },
  cancelled: {
    labelTa: "ரத்து",
    labelEn: "Cancelled",
    badgeClass: "bg-rose-50 text-rose-700 border-rose-200",
  },
  no_show: {
    labelTa: "வரவில்லை",
    labelEn: "No Show",
    badgeClass: "bg-rose-50 text-rose-700 border-rose-200",
  },
};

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

export default function FrontDeskPage() {
  const [appointments, setAppointments] = useState<AppointmentItem[]>([]);
  const [filter, setFilter] = useState<"all" | AppointmentStatus>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const todayIST = useMemo(
    () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }),
    []
  );

  const fetchAppointments = useCallback(async () => {
    try {
      setError(null);
      const res = await fetch(`${API_BASE}/api/v1/appointments`, { cache: "no-store" });
      if (!res.ok) {
        throw new Error(`API error ${res.status}`);
      }
      const data = await res.json();
      setAppointments(data.appointments || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load appointments");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAppointments();
    const timer = setInterval(fetchAppointments, 10000);
    return () => clearInterval(timer);
  }, [fetchAppointments]);

  async function handleStatusChange(appointmentId: string, status: AppointmentStatus) {
    setUpdatingId(appointmentId);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/appointments/${appointmentId}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      await fetchAppointments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status update failed");
    } finally {
      setUpdatingId(null);
    }
  }

  async function handleRemoveAppointment(appointmentId: string, patientName: string) {
    if (!window.confirm(`Remove ${patientName} from the Front-Desk queue?`)) {
      return;
    }
    setUpdatingId(appointmentId);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/appointments/${appointmentId}`, {
        method: "DELETE",
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      await fetchAppointments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove patient");
    } finally {
      setUpdatingId(null);
    }
  }

  const counts = {
    all: appointments.length,
    scheduled: appointments.filter((a) => a.status === "scheduled").length,
    checked_in: appointments.filter((a) => a.status === "checked_in").length,
    in_chair: appointments.filter((a) => a.status === "in_chair").length,
    billing: appointments.filter((a) => a.status === "billing").length,
    checked_out: appointments.filter((a) => a.status === "checked_out").length,
  };

  const filtered = appointments.filter((a) => {
    const matchesStatus = filter === "all" || a.status === filter;
    if (!matchesStatus) return false;
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    const name = (a.patients?.full_name || "").toLowerCase();
    const phone = (a.patients?.phone || "").toLowerCase();
    const complaint = (a.chief_complaint || "").toLowerCase();
    return name.includes(q) || phone.includes(q) || complaint.includes(q);
  });

  const statusCards: {
    key: AppointmentStatus;
    label: string;
    sub: string;
    count: number;
    icon: string;
  }[] = [
    { key: "scheduled", label: "Scheduled", sub: "வரவிருக்கும்", count: counts.scheduled, icon: "🕒" },
    { key: "checked_in", label: "Checked In", sub: "உள்ளே", count: counts.checked_in, icon: "✅" },
    { key: "in_chair", label: "In Chair", sub: "சிகிச்சையில்", count: counts.in_chair, icon: "🪑" },
    { key: "checked_out", label: "Checked Out", sub: "வெளியே", count: counts.checked_out, icon: "🏁" },
  ];

  return (
    <main className="min-h-screen bg-[#f8fafc] p-4 md:p-7">
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Top Search & Today's Date Bar (eDoc Style) */}
        <header className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-1 min-w-[260px] max-w-xl items-center gap-2">
            <div className="relative flex-1">
              <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 text-sm">
                🔍
              </span>
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search Patient name, Phone, or Complaint..."
                className="w-full rounded-lg border border-slate-200 bg-white pl-9 pr-3 py-2.5 text-sm text-slate-800 placeholder:text-slate-400 focus:border-[#1d6ce0] focus:outline-none focus:ring-2 focus:ring-[#1d6ce0]/15"
              />
            </div>
            {searchQuery ? (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="rounded-lg bg-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-300 transition"
              >
                Clear
              </button>
            ) : (
              <button
                type="button"
                onClick={fetchAppointments}
                className="rounded-lg bg-[#e8f1ff] px-5 py-2.5 text-sm font-bold text-[#1d6ce0] hover:bg-[#dceaff] transition"
              >
                🔄 Refresh
              </button>
            )}
          </div>

          <div className="flex items-center gap-3">
            <div className="text-right">
              <p className="text-[11px] font-medium text-slate-400">Today&apos;s Date</p>
              <p className="text-sm font-bold text-slate-800">{todayIST}</p>
            </div>
            <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 shadow-2xs">
              📅
            </div>
          </div>
        </header>

        {/* Status Section (4 Clean Cards) */}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-800">Status</h2>
            <p className="text-xs text-slate-400">Tap a card to filter • Auto-refreshes every 10s</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {statusCards.map((card) => {
              const active = filter === card.key;
              return (
                <button
                  key={card.key}
                  type="button"
                  onClick={() => setFilter(active ? "all" : card.key)}
                  className={`flex items-center justify-between rounded-xl border bg-white p-4 text-left transition shadow-2xs ${
                    active
                      ? "border-[#1d6ce0] ring-2 ring-[#1d6ce0]/15"
                      : "border-slate-200 hover:border-slate-300"
                  }`}
                >
                  <div>
                    <p className="text-2xl font-extrabold text-[#1d6ce0]">{card.count}</p>
                    <p className="text-sm font-bold text-slate-800 mt-0.5">{card.label}</p>
                    <p className="text-xs text-slate-400">{card.sub}</p>
                  </div>
                  <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-[#eef4ff] text-xl">
                    {card.icon}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Queue Filter Header */}
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-lg font-bold text-[#1d6ce0]">
                🏥 வரவேற்பு — Front-Desk Patient Queue ({filtered.length})
              </h1>
              <p className="text-xs text-slate-500">
                நோயாளி வருகையை பதிவு செய்ய பெரிய பட்டன்களை அழுத்தவும்
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ["all", `All (${counts.all})`],
                  ["scheduled", `Scheduled (${counts.scheduled})`],
                  ["checked_in", `Checked In (${counts.checked_in})`],
                  ["in_chair", `In Chair (${counts.in_chair})`],
                  ["billing", `Billing (${counts.billing})`],
                  ["checked_out", `Checked Out (${counts.checked_out})`],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setFilter(key)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-bold transition border ${
                    filter === key
                      ? "bg-[#1d6ce0] text-white border-[#1d6ce0]"
                      : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* Error Banner */}
          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 font-medium">
              ⚠️ {error} — Make sure FastAPI is running on {API_BASE}
            </div>
          )}

          {/* Queue Cards */}
          {loading ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
              Loading patient queue...
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center space-y-2">
              <p className="text-base font-bold text-slate-700">
                இந்த பிரிவில் நோயாளிகள் இல்லை (No patients in this view)
              </p>
              <p className="text-xs text-slate-400">
                New appointments confirmed via WhatsApp voice intake or online self-booking will appear here automatically.
              </p>
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {filtered.map((appt) => {
                const meta = STATUS_META[appt.status];
                const allergies = appt.patients?.patient_allergies || [];
                const conditions = appt.patients?.patient_conditions || [];
                const isBusy = updatingId === appt.id;

                return (
                  <div
                    key={appt.id}
                    className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-2xs space-y-4"
                  >
                    <div className="space-y-3">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <h2 className="text-lg font-bold text-slate-900">
                            {appt.patients?.full_name || "Unknown Patient"}
                            {appt.patients?.age ? (
                              <span className="ml-2 text-sm font-normal text-slate-400">
                                ({appt.patients.age} yrs)
                              </span>
                            ) : null}
                          </h2>
                          <p className="text-xs font-medium text-slate-500 mt-0.5">
                            🕒 {formatTimeIST(appt.scheduled_start)} • 📞 {appt.patients?.phone}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <span
                            className={`rounded-full border px-2.5 py-1 text-[11px] font-bold ${meta.badgeClass}`}
                          >
                            {meta.labelTa} / {meta.labelEn}
                          </span>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              handleRemoveAppointment(
                                appt.id,
                                appt.patients?.full_name || "this patient"
                              )
                            }
                            title="Remove from Front Desk"
                            aria-label="Remove from Front Desk"
                            className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-bold text-slate-400 hover:bg-rose-50 hover:border-rose-200 hover:text-rose-600 disabled:opacity-40 transition"
                          >
                            ✕
                          </button>
                        </div>
                      </div>

                      {appt.chief_complaint && (
                        <p className="text-xs font-medium text-slate-700 bg-slate-50 border border-slate-100 rounded-lg px-3 py-2">
                          🦷 {appt.chief_complaint}
                        </p>
                      )}

                      {/* High-Risk Clinical Safety Badges */}
                      {(allergies.length > 0 || conditions.length > 0) && (
                        <div className="flex flex-wrap gap-1.5">
                          {allergies.map((al) => (
                            <span
                              key={al.allergen_name}
                              className="rounded-lg bg-rose-50 border border-rose-200 px-2.5 py-1 text-[11px] font-bold text-rose-700"
                            >
                              🚨 Allergy: {al.allergen_name}
                            </span>
                          ))}
                          {conditions.map((cond) => (
                            <span
                              key={cond.condition_name}
                              className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1 text-[11px] font-bold text-amber-800"
                            >
                              🩺 {cond.condition_name}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Big Touch-Friendly Tamil Action Buttons */}
                    <div className="grid grid-cols-2 gap-2.5 pt-3 border-t border-slate-100">
                      <button
                        type="button"
                        disabled={isBusy || appt.status === "checked_in"}
                        onClick={() => handleStatusChange(appt.id, "checked_in")}
                        className="rounded-lg bg-emerald-600 py-3 px-3 text-center text-white font-bold text-base shadow-2xs hover:bg-emerald-700 active:scale-95 disabled:opacity-35 disabled:cursor-not-allowed transition"
                      >
                        உள்ளே
                        <span className="block text-[11px] font-medium opacity-90">
                          Check-In
                        </span>
                      </button>

                      <button
                        type="button"
                        disabled={isBusy || appt.status === "checked_out"}
                        onClick={() => handleStatusChange(appt.id, "checked_out")}
                        className="rounded-lg bg-[#1d6ce0] py-3 px-3 text-center text-white font-bold text-base shadow-2xs hover:bg-[#1759bd] active:scale-95 disabled:opacity-35 disabled:cursor-not-allowed transition"
                      >
                        வெளியே
                        <span className="block text-[11px] font-medium opacity-90">
                          Check-Out
                        </span>
                      </button>

                      {appt.status === "checked_in" && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleStatusChange(appt.id, "in_chair")}
                          className="col-span-2 rounded-lg bg-[#eef4ff] border border-[#cde0ff] py-2 text-xs font-bold text-[#1d6ce0] hover:bg-[#e0ecff] active:scale-95 transition"
                        >
                          🪑 சிகிச்சைக்கு அனுப்பு (Move to In Chair)
                        </button>
                      )}

                      {appt.status === "in_chair" && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleStatusChange(appt.id, "billing")}
                          className="col-span-2 rounded-lg bg-indigo-50 border border-indigo-200 py-2 text-xs font-bold text-indigo-700 hover:bg-indigo-100 active:scale-95 transition"
                        >
                          💳 பில்லிங் (Move to Billing)
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
