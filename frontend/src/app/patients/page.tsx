"use client";

import { useCallback, useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface ProtocolItem {
  treatment_name: string;
  default_sittings: number;
  next_sitting_days: number;
  tamil_label: string;
}

interface PatientDirectoryItem {
  id: string;
  mrn?: string;
  full_name: string;
  phone: string;
  age?: number | null;
  gender?: string | null;
  patient_allergies?: { allergen_name: string; severity: string }[];
  patient_conditions?: { condition_name: string; status: string }[];
  treatment_plans?: {
    id: string;
    treatment_type: string;
    completed_sittings: number;
    total_sittings: number;
    status: string;
    next_recommended_date?: string | null;
  }[];
  appointments?: { id: string; scheduled_start: string; status: string; chief_complaint?: string | null }[];
}

interface PatientProfileDetail {
  patient: PatientDirectoryItem;
  appointments: { id: string; scheduled_start: string; status: string; chief_complaint?: string | null }[];
  treatment_plans: {
    id: string;
    treatment_type: string;
    completed_sittings: number;
    total_sittings: number;
    status: string;
    clinical_notes?: string | null;
    next_recommended_date?: string | null;
  }[];
  reminders: {
    id: string;
    scheduled_for: string;
    reminder_type: string;
    status: string;
    message_payload?: string | null;
  }[];
}

function formatDateIST(iso?: string | null): string {
  if (!iso) return "-";
  try {
    return new Date(iso).toLocaleDateString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      timeZone: "Asia/Kolkata",
    });
  } catch {
    return iso;
  }
}

export default function PatientsDirectoryPage() {
  const [patients, setPatients] = useState<PatientDirectoryItem[]>([]);
  const [protocols, setProtocols] = useState<ProtocolItem[]>([]);
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [profile, setProfile] = useState<PatientProfileDetail | null>(null);
  const [loading, setLoading] = useState(true);

  // Record Treatment Form
  const [treatmentName, setTreatmentName] = useState("Root Canal");
  const [clinicalNotes, setClinicalNotes] = useState("");
  const [sendWhatsappNow, setSendWhatsappNow] = useState(true);
  const [recording, setRecording] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  const loadDirectory = useCallback(async (q: string) => {
    try {
      const url = q.trim()
        ? `${API_BASE}/api/v1/patients?search=${encodeURIComponent(q.trim())}`
        : `${API_BASE}/api/v1/patients`;
      const [patRes, protoRes] = await Promise.all([
        fetch(url, { cache: "no-store" }),
        fetch(`${API_BASE}/api/v1/treatment-protocols`, { cache: "no-store" }),
      ]);
      if (patRes.ok) {
        const data = await patRes.json();
        setPatients(data.patients || []);
      }
      if (protoRes.ok) {
        const pData = await protoRes.json();
        setProtocols(pData.protocols || []);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const loadProfile = useCallback(async (id: string) => {
    const res = await fetch(`${API_BASE}/api/v1/patients/${id}`, { cache: "no-store" });
    if (res.ok) {
      setProfile(await res.json());
    }
  }, []);

  useEffect(() => {
    loadDirectory(search);
  }, [loadDirectory, search]);

  useEffect(() => {
    if (selectedId) {
      loadProfile(selectedId);
    }
  }, [selectedId, loadProfile]);

  async function handleRecordTreatment(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedId) return;
    setRecording(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/patients/${selectedId}/treatments`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          treatment_name: treatmentName,
          clinical_notes: clinicalNotes,
          send_whatsapp_now: sendWhatsappNow,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      const data = await res.json();
      setClinicalNotes("");
      setFeedback({
        type: "ok",
        msg: `${data.message_ta}${data.whatsapp_sent ? " (WhatsApp sent!)" : ""}`,
      });
      await Promise.all([loadProfile(selectedId), loadDirectory(search)]);
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to record treatment",
      });
    } finally {
      setRecording(false);
    }
  }

  const selectedProtocol = protocols.find((p) => p.treatment_name === treatmentName);

  return (
    <main className="min-h-screen bg-slate-100 p-4 md:p-6">
      <div className="mx-auto max-w-6xl space-y-5">
        {/* Header & Search */}
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              👥 நோயாளிகள் — Patients Directory &amp; Treatment History
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              Total Registered Patients: {patients.length} • Auto-synced from WhatsApp &amp; Front Desk
            </p>
          </div>
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="🔍 Search by name or phone..."
            className="w-full sm:w-72 rounded-xl border border-slate-300 px-4 py-2.5 text-sm"
          />
        </header>

        {feedback && (
          <div
            className={`rounded-xl border p-3.5 text-sm font-medium ${
              feedback.type === "ok"
                ? "bg-emerald-50 border-emerald-300 text-emerald-900"
                : "bg-rose-50 border-rose-300 text-rose-900"
            }`}
          >
            {feedback.type === "ok" ? "✅" : "⚠️"} {feedback.msg}
          </div>
        )}

        <div className="grid gap-5 lg:grid-cols-12">
          {/* Left: Searchable Patient List */}
          <div className="lg:col-span-5 space-y-3">
            {loading ? (
              <div className="rounded-2xl bg-white p-6 text-center text-sm text-slate-500 border border-slate-200">
                Loading patients...
              </div>
            ) : patients.length === 0 ? (
              <div className="rounded-2xl bg-white p-6 text-center text-sm text-slate-500 border border-slate-200">
                No patients found.
              </div>
            ) : (
              patients.map((p) => {
                const isSelected = selectedId === p.id;
                const activePlans = (p.treatment_plans || []).filter((t) => t.status === "active");
                const allergies = p.patient_allergies || [];
                const conditions = p.patient_conditions || [];
                return (
                  <button
                    key={p.id}
                    onClick={() => {
                      setSelectedId(p.id);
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
                        {p.full_name} {p.age ? `(${p.age})` : ""}
                      </span>
                      <span className={`text-xs ${isSelected ? "text-slate-300" : "text-slate-500"}`}>
                        {p.mrn || ""}
                      </span>
                    </div>
                    <p className={`text-xs mt-1 ${isSelected ? "text-slate-300" : "text-slate-600"}`}>
                      📞 {p.phone}
                    </p>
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
                      {activePlans.map((tp) => (
                        <span
                          key={tp.id}
                          className="rounded bg-indigo-600 px-2 py-0.5 text-xs font-bold text-white"
                        >
                          🦷 {tp.treatment_type} ({tp.completed_sittings}/{tp.total_sittings})
                        </span>
                      ))}
                    </div>
                  </button>
                );
              })
            )}
          </div>

          {/* Right: Full Patient Profile & Treatment Automation */}
          <div className="lg:col-span-7">
            {!profile ? (
              <div className="rounded-2xl bg-white p-10 text-center text-slate-500 border border-slate-200">
                Select a patient on the left to view their complete medical history, treatments, and schedule their next sitting.
              </div>
            ) : (
              <div className="rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-5">
                <div className="border-b border-slate-100 pb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-xl font-bold text-slate-900">
                      {profile.patient.full_name}{" "}
                      {profile.patient.age ? `(${profile.patient.age} yrs)` : ""}
                    </h2>
                    <p className="text-sm text-slate-500">
                      📞 {profile.patient.phone} • MRN: {profile.patient.mrn || "-"}
                    </p>
                  </div>
                </div>

                {/* Record Treatment + Auto-Schedule Next Sitting */}
                <form
                  onSubmit={handleRecordTreatment}
                  className="rounded-xl bg-indigo-50/70 border border-indigo-200 p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-indigo-950">
                      🦷 Record Treatment &amp; Auto-Schedule Next Sitting
                    </h3>
                    {selectedProtocol && (
                      <span className="text-xs font-semibold text-indigo-700">
                        Protocol: {selectedProtocol.default_sittings} sitting(s) • Next in{" "}
                        {selectedProtocol.next_sitting_days} days
                      </span>
                    )}
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <select
                      value={treatmentName}
                      onChange={(e) => setTreatmentName(e.target.value)}
                      className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      {(protocols.length > 0
                        ? protocols
                        : [
                            { treatment_name: "Root Canal", tamil_label: "ரூட் கனால்" },
                            { treatment_name: "Braces Adjustment", tamil_label: "பல் கிளிப்" },
                            { treatment_name: "Scaling", tamil_label: "பல் சுத்தம்" },
                            { treatment_name: "Crown Fitting", tamil_label: "பல் கிரவுன்" },
                            { treatment_name: "Tooth Extraction", tamil_label: "பல் எடுத்தல்" },
                          ]
                      ).map((pr) => (
                        <option key={pr.treatment_name} value={pr.treatment_name}>
                          {pr.treatment_name} ({pr.tamil_label})
                        </option>
                      ))}
                    </select>
                    <input
                      value={clinicalNotes}
                      onChange={(e) => setClinicalNotes(e.target.value)}
                      placeholder="Clinical notes (e.g. Tooth #36 dressing done)"
                      className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <label className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                      <input
                        type="checkbox"
                        checked={sendWhatsappNow}
                        onChange={(e) => setSendWhatsappNow(e.target.checked)}
                        className="rounded"
                      />
                      Send Tamil WhatsApp next-sitting prompt immediately
                    </label>
                    <button
                      type="submit"
                      disabled={recording}
                      className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
                    >
                      {recording ? "Saving..." : "✅ Save Treatment & Schedule Next Sitting"}
                    </button>
                  </div>
                </form>

                {/* Treatment Plans */}
                <div className="space-y-2">
                  <h3 className="text-sm font-bold text-slate-800">📋 Treatment Plans</h3>
                  {profile.treatment_plans.length === 0 ? (
                    <p className="text-xs text-slate-500">No treatment plans recorded yet.</p>
                  ) : (
                    profile.treatment_plans.map((tp) => (
                      <div
                        key={tp.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 p-3 border border-slate-200 text-xs"
                      >
                        <div>
                          <span className="font-bold text-slate-900">{tp.treatment_type}</span> • Sitting{" "}
                          {tp.completed_sittings}/{tp.total_sittings}
                          {tp.clinical_notes && (
                            <p className="text-slate-600 mt-0.5">{tp.clinical_notes}</p>
                          )}
                        </div>
                        <div className="text-right">
                          <span className="rounded-full bg-white border border-slate-300 px-2.5 py-0.5 font-semibold capitalize">
                            {tp.status}
                          </span>
                          {tp.next_recommended_date && (
                            <p className="text-slate-500 mt-1">
                              Next: {formatDateIST(tp.next_recommended_date)}
                            </p>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>

                {/* Past Appointments */}
                <div className="space-y-2">
                  <h3 className="text-sm font-bold text-slate-800">🗓️ Appointment History</h3>
                  {profile.appointments.length === 0 ? (
                    <p className="text-xs text-slate-500">No appointments yet.</p>
                  ) : (
                    profile.appointments.map((a) => (
                      <div
                        key={a.id}
                        className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 border border-slate-200 text-xs"
                      >
                        <span>
                          {formatDateIST(a.scheduled_start)} — {a.chief_complaint || "Dental visit"}
                        </span>
                        <span className="font-semibold capitalize">{a.status}</span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </main>
  );
}
