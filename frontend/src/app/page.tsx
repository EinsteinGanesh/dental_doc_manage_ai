"use client";

import { useCallback, useEffect, useState } from "react";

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
    badgeClass: "bg-amber-100 text-amber-800 border-amber-300",
  },
  checked_in: {
    labelTa: "உள்ளே",
    labelEn: "Checked In",
    badgeClass: "bg-emerald-100 text-emerald-800 border-emerald-300",
  },
  in_chair: {
    labelTa: "சிகிச்சையில்",
    labelEn: "In Chair",
    badgeClass: "bg-sky-100 text-sky-800 border-sky-300",
  },
  billing: {
    labelTa: "பில்லிங்",
    labelEn: "Billing",
    badgeClass: "bg-purple-100 text-purple-800 border-purple-300",
  },
  checked_out: {
    labelTa: "வெளியே",
    labelEn: "Checked Out",
    badgeClass: "bg-slate-200 text-slate-700 border-slate-300",
  },
  cancelled: {
    labelTa: "ரத்து",
    labelEn: "Cancelled",
    badgeClass: "bg-rose-100 text-rose-800 border-rose-300",
  },
  no_show: {
    labelTa: "வரவில்லை",
    labelEn: "No Show",
    badgeClass: "bg-rose-100 text-rose-800 border-rose-300",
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
  const [loading, setLoading] = useState(true);
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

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

  const filtered =
    filter === "all"
      ? appointments
      : appointments.filter((a) => a.status === filter);

  const counts = {
    all: appointments.length,
    scheduled: appointments.filter((a) => a.status === "scheduled").length,
    checked_in: appointments.filter((a) => a.status === "checked_in").length,
    in_chair: appointments.filter((a) => a.status === "in_chair").length,
    billing: appointments.filter((a) => a.status === "billing").length,
    checked_out: appointments.filter((a) => a.status === "checked_out").length,
  };

  return (
    <main className="min-h-screen bg-slate-100 p-4 md:p-6">
      <div className="mx-auto max-w-5xl space-y-5">
        {/* Header */}
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              🏥 வரவேற்பு — Front-Desk Check-In / Check-Out
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              நோயாளி வருகையை பதிவு செய்ய பெரிய பட்டன்களை அழுத்தவும் (Auto-refreshes every 10s)
            </p>
          </div>
          <button
            onClick={fetchAppointments}
            className="rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white hover:bg-slate-800 active:scale-95 transition"
          >
            🔄 புதுப்பி / Refresh
          </button>
        </header>

        {/* Filter Tabs */}
        <div className="flex flex-wrap gap-2">
          {(
            [
              ["all", `அனைத்தும் / All (${counts.all})`],
              ["scheduled", `வரவிருக்கும் / Scheduled (${counts.scheduled})`],
              ["checked_in", `உள்ளே / Checked In (${counts.checked_in})`],
              ["in_chair", `சிகிச்சை / In Chair (${counts.in_chair})`],
              ["billing", `பில்லிங் / Billing (${counts.billing})`],
              ["checked_out", `வெளியே / Checked Out (${counts.checked_out})`],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setFilter(key)}
              className={`rounded-xl px-4 py-2.5 text-sm font-semibold transition border ${
                filter === key
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Error Banner */}
        {error && (
          <div className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-rose-800 font-medium">
            ⚠️ {error} — Make sure FastAPI is running on {API_BASE}
          </div>
        )}

        {/* Queue Cards */}
        {loading ? (
          <div className="rounded-2xl bg-white p-10 text-center text-slate-500 shadow-sm">
            Loading patient queue...
          </div>
        ) : filtered.length === 0 ? (
          <div className="rounded-2xl bg-white p-10 text-center shadow-sm border border-slate-200 space-y-2">
            <p className="text-lg font-semibold text-slate-700">
              இந்த பிரிவில் நோயாளிகள் இல்லை (No patients in this view)
            </p>
            <p className="text-sm text-slate-500">
              New appointments confirmed via WhatsApp voice intake will appear here automatically.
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
                  className="flex flex-col justify-between rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-4"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h2 className="text-xl font-bold text-slate-900">
                          {appt.patients?.full_name || "Unknown Patient"}
                          {appt.patients?.age ? (
                            <span className="ml-2 text-base font-normal text-slate-500">
                              ({appt.patients.age} yrs)
                            </span>
                          ) : null}
                        </h2>
                        <p className="text-sm text-slate-600 mt-0.5">
                          🕒 {formatTimeIST(appt.scheduled_start)} • 📞 {appt.patients?.phone}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded-full border px-3 py-1 text-xs font-bold ${meta.badgeClass}`}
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
                          className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-bold text-slate-500 hover:bg-rose-100 hover:border-rose-300 hover:text-rose-700 disabled:opacity-40 transition"
                        >
                          ✕
                        </button>
                      </div>
                    </div>

                    {appt.chief_complaint && (
                      <p className="text-sm text-slate-700 bg-slate-50 rounded-lg px-3 py-2">
                        🦷 {appt.chief_complaint}
                      </p>
                    )}

                    {/* High-Risk Clinical Safety Badges */}
                    {(allergies.length > 0 || conditions.length > 0) && (
                      <div className="flex flex-wrap gap-1.5">
                        {allergies.map((al) => (
                          <span
                            key={al.allergen_name}
                            className="rounded-lg bg-rose-100 border border-rose-300 px-2.5 py-1 text-xs font-bold text-rose-800"
                          >
                            🚨 Allergy: {al.allergen_name}
                          </span>
                        ))}
                        {conditions.map((cond) => (
                          <span
                            key={cond.condition_name}
                            className="rounded-lg bg-amber-100 border border-amber-300 px-2.5 py-1 text-xs font-bold text-amber-900"
                          >
                            🩺 {cond.condition_name}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Big Touch-Friendly Tamil Action Buttons */}
                  <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-100">
                    <button
                      disabled={isBusy || appt.status === "checked_in"}
                      onClick={() => handleStatusChange(appt.id, "checked_in")}
                      className="rounded-xl bg-emerald-600 py-4 px-3 text-center text-white font-bold text-lg shadow-sm hover:bg-emerald-700 active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed transition"
                    >
                      உள்ளே
                      <span className="block text-xs font-medium opacity-90">
                        Check-In
                      </span>
                    </button>

                    <button
                      disabled={isBusy || appt.status === "checked_out"}
                      onClick={() => handleStatusChange(appt.id, "checked_out")}
                      className="rounded-xl bg-indigo-600 py-4 px-3 text-center text-white font-bold text-lg shadow-sm hover:bg-indigo-700 active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed transition"
                    >
                      வெளியே
                      <span className="block text-xs font-medium opacity-90">
                        Check-Out
                      </span>
                    </button>

                    {appt.status === "checked_in" && (
                      <button
                        disabled={isBusy}
                        onClick={() => handleStatusChange(appt.id, "in_chair")}
                        className="col-span-2 rounded-xl bg-sky-600 py-2.5 text-sm font-bold text-white hover:bg-sky-700 active:scale-95 transition"
                      >
                        🪑 சிகிச்சைக்கு அனுப்பு (Move to In Chair)
                      </button>
                    )}

                    {appt.status === "in_chair" && (
                      <button
                        disabled={isBusy}
                        onClick={() => handleStatusChange(appt.id, "billing")}
                        className="col-span-2 rounded-xl bg-purple-600 py-2.5 text-sm font-bold text-white hover:bg-purple-700 active:scale-95 transition"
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
      </div>
    </main>
  );
}
