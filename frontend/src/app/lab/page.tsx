"use client";

import { useCallback, useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface PatientOption {
  id: string;
  full_name: string;
  phone: string;
}

interface DentalLabOption {
  id: string;
  name: string;
  whatsapp_number: string;
}

interface LabOrderItem {
  id: string;
  patient_id: string;
  lab_id?: string | null;
  item_type: string;
  lab_name: string;
  lab_whatsapp?: string | null;
  sent_date: string;
  expected_date: string;
  status: "sent_to_lab" | "received" | "fitted";
  received_at?: string | null;
  patients?: { id: string; full_name: string; phone: string } | null;
  dental_labs?: { id: string; name: string; whatsapp_number: string } | null;
}

function normalizeIndianWaDigits(raw?: string | null): string {
  const digits = (raw || "").replace(/\D/g, "");
  if (!digits) return "";
  if (digits.length === 10) return `91${digits}`;
  return digits;
}

export default function LabTrackerPage() {
  const [orders, setOrders] = useState<LabOrderItem[]>([]);
  const [patients, setPatients] = useState<PatientOption[]>([]);
  const [labs, setLabs] = useState<DentalLabOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  // Send to Lab form
  const [patientId, setPatientId] = useState("");
  const [selectedLabId, setSelectedLabId] = useState("");
  const [itemType, setItemType] = useState("Crown");
  const [labName, setLabName] = useState("");
  const [labWhatsapp, setLabWhatsapp] = useState("");
  const [expectedDate, setExpectedDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 4);
    return d.toISOString().slice(0, 10);
  });
  const [submitting, setSubmitting] = useState(false);

  // Add Dental Lab form
  const [newLabName, setNewLabName] = useState("");
  const [newLabWa, setNewLabWa] = useState("");
  const [savingLab, setSavingLab] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [ordRes, patRes, labRes] = await Promise.all([
        fetch(`${API_BASE}/api/v1/lab-orders`, { cache: "no-store" }),
        fetch(`${API_BASE}/api/v1/patients`, { cache: "no-store" }),
        fetch(`${API_BASE}/api/v1/dental-labs`, { cache: "no-store" }),
      ]);
      if (ordRes.ok) {
        const data = await ordRes.json();
        setOrders(data.lab_orders || []);
      }
      if (patRes.ok) {
        const pData = await patRes.json();
        const list: PatientOption[] = pData.patients || [];
        setPatients(list);
        if (!patientId && list.length > 0) {
          setPatientId(list[0].id);
        }
      }
      if (labRes.ok) {
        const lData = await labRes.json();
        setLabs(lData.labs || []);
      }
    } finally {
      setLoading(false);
    }
  }, [patientId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  function handleSelectSavedLab(id: string) {
    setSelectedLabId(id);
    const found = labs.find((l) => l.id === id);
    if (found) {
      setLabName(found.name);
      setLabWhatsapp(found.whatsapp_number);
    } else {
      setLabName("");
      setLabWhatsapp("");
    }
  }

  async function handleSaveNewLab(e: React.FormEvent) {
    e.preventDefault();
    if (!newLabName.trim() || !newLabWa.trim()) return;
    setSavingLab(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/dental-labs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: newLabName.trim(),
          whatsapp_number: newLabWa.trim(),
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      const data = await res.json();
      setNewLabName("");
      setNewLabWa("");
      setFeedback({ type: "ok", msg: `Saved lab '${data.lab.name}'!` });
      await loadData();
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to save dental lab",
      });
    } finally {
      setSavingLab(false);
    }
  }

  async function handleSendToLab(e: React.FormEvent) {
    e.preventDefault();
    if (!patientId || !labName.trim() || !expectedDate) return;
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/lab-orders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_id: patientId,
          lab_id: selectedLabId || null,
          item_type: itemType,
          lab_name: labName.trim(),
          lab_whatsapp: labWhatsapp.trim() || null,
          expected_date: expectedDate,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      setFeedback({ type: "ok", msg: "Lab order recorded!" });
      await loadData();
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to create lab order",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handlePingLabBot(orderId: string) {
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/lab-orders/${orderId}/ping-lab`, {
        method: "POST",
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      const data = await res.json();
      setFeedback({
        type: "ok",
        msg: data.sent
          ? `Automated WhatsApp status ping sent to ${data.lab_phone} (with Ready / +2 Days buttons)!`
          : `Lab ping prepared for ${data.lab_phone}.`,
      });
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Failed to ping lab",
      });
    }
  }

  async function handleStatusChange(orderId: string, status: "received" | "fitted") {
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/lab-orders/${orderId}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      const data = await res.json();
      if (status === "received") {
        setFeedback({
          type: "ok",
          msg: data.whatsapp_sent
            ? "Marked Received & Tamil WhatsApp 'Book Fitting' message sent to patient!"
            : "Marked Received! (WhatsApp notification skipped — check patient phone/token)",
        });
      } else {
        setFeedback({ type: "ok", msg: "Marked as Fitted!" });
      }
      await loadData();
    } catch (err) {
      setFeedback({
        type: "err",
        msg: err instanceof Error ? err.message : "Status update failed",
      });
    }
  }

  const todayStr = new Date().toISOString().slice(0, 10);

  return (
    <main className="min-h-screen bg-slate-100 p-4 md:p-6">
      <div className="mx-auto max-w-6xl space-y-5">
        {/* Header */}
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              🧪 Dental Lab Tracker — Crown / Denture Orders
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              Track lab work, ping labs via WhatsApp, and notify patients in Tamil when ready
            </p>
          </div>
          <button
            onClick={loadData}
            className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"
          >
            🔄 Refresh
          </button>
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

        {/* Quick Send to Lab + Save New Lab */}
        <div className="grid gap-5 lg:grid-cols-12">
          <section className="lg:col-span-8 rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
            <h2 className="text-base font-bold text-slate-900 mb-3">➕ Send to Lab</h2>
            <form onSubmit={handleSendToLab} className="grid gap-3 sm:grid-cols-3">
              <select
                required
                value={patientId}
                onChange={(e) => setPatientId(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">-- Select Patient --</option>
                {patients.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.full_name} ({p.phone})
                  </option>
                ))}
              </select>
              <select
                value={itemType}
                onChange={(e) => setItemType(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="Crown">Crown</option>
                <option value="Bridge">Bridge</option>
                <option value="Denture">Denture</option>
                <option value="Aligner">Aligner</option>
                <option value="Implant Crown">Implant Crown</option>
              </select>
              <select
                value={selectedLabId}
                onChange={(e) => handleSelectSavedLab(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">-- Saved Lab (or type below) --</option>
                {labs.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name} ({l.whatsapp_number})
                  </option>
                ))}
              </select>
              <input
                required
                value={labName}
                onChange={(e) => setLabName(e.target.value)}
                placeholder="Lab Name (e.g. Pearl Dental Lab)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                value={labWhatsapp}
                onChange={(e) => setLabWhatsapp(e.target.value)}
                placeholder="Lab WhatsApp (+91...)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <div className="flex gap-2">
                <input
                  required
                  type="date"
                  value={expectedDate}
                  onChange={(e) => setExpectedDate(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  disabled={submitting}
                  className="shrink-0 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  {submitting ? "..." : "Send"}
                </button>
              </div>
            </form>
          </section>

          <section className="lg:col-span-4 rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
            <h2 className="text-base font-bold text-slate-900 mb-3">🏥 Save New Dental Lab</h2>
            <form onSubmit={handleSaveNewLab} className="space-y-2.5">
              <input
                required
                value={newLabName}
                onChange={(e) => setNewLabName(e.target.value)}
                placeholder="Lab Name (e.g. Sri Sai Dental Lab)"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                required
                value={newLabWa}
                onChange={(e) => setNewLabWa(e.target.value)}
                placeholder="WhatsApp Number (+919876543210)"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={savingLab}
                className="w-full rounded-xl bg-slate-900 py-2 text-sm font-bold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                {savingLab ? "Saving..." : "➕ Save Lab"}
              </button>
            </form>
          </section>
        </div>

        {/* Lab Orders Table */}
        <section className="rounded-2xl bg-white shadow-sm border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Patient</th>
                  <th className="px-4 py-3">Item &amp; Lab</th>
                  <th className="px-4 py-3">Sent / Expected</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                      Loading lab orders...
                    </td>
                  </tr>
                ) : orders.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                      No lab orders yet. Use the form above to send an order to the lab.
                    </td>
                  </tr>
                ) : (
                  orders.map((o) => {
                    const isOverdue = o.status === "sent_to_lab" && o.expected_date < todayStr;
                    const labPhoneRaw = o.lab_whatsapp || o.dental_labs?.whatsapp_number;
                    const waDigits = normalizeIndianWaDigits(labPhoneRaw);
                    const patientName = o.patients?.full_name || "Patient";
                    const waStatusText = encodeURIComponent(
                      `வணக்கம் ${o.lab_name}! Dental Hospital-ல் இருந்து அனுப்பிய ${patientName} அவர்களின் ${o.item_type} (Sent: ${o.sent_date}) தயாராகிவிட்டதா? Please share status.`
                    );

                    return (
                      <tr key={o.id} className={isOverdue ? "bg-rose-50/70" : ""}>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{patientName}</div>
                          <div className="text-xs text-slate-500">{o.patients?.phone}</div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{o.item_type}</div>
                          <div className="text-xs text-slate-500">
                            {o.lab_name} {labPhoneRaw ? `(${labPhoneRaw})` : ""}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-xs">
                          <div>Sent: {o.sent_date}</div>
                          <div className={isOverdue ? "font-bold text-rose-700" : "text-slate-600"}>
                            Due: {o.expected_date} {isOverdue ? "⚠️ OVERDUE" : ""}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          {o.status === "sent_to_lab" && (
                            <span className="rounded-full bg-amber-100 border border-amber-300 px-2.5 py-0.5 text-xs font-bold text-amber-900">
                              Sent to Lab
                            </span>
                          )}
                          {o.status === "received" && (
                            <span className="rounded-full bg-sky-100 border border-sky-300 px-2.5 py-0.5 text-xs font-bold text-sky-900">
                              Received
                            </span>
                          )}
                          {o.status === "fitted" && (
                            <span className="rounded-full bg-emerald-100 border border-emerald-300 px-2.5 py-0.5 text-xs font-bold text-emerald-800">
                              ✅ Fitted
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap space-x-1.5">
                          {o.status === "sent_to_lab" && (
                            <>
                              {waDigits && (
                                <a
                                  href={`https://wa.me/${waDigits}?text=${waStatusText}`}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-block rounded-lg bg-sky-600 px-2.5 py-1.5 text-xs font-bold text-white hover:bg-sky-700"
                                >
                                  📲 Ask Lab Status (WhatsApp)
                                </a>
                              )}
                              {waDigits && (
                                <button
                                  onClick={() => handlePingLabBot(o.id)}
                                  className="rounded-lg bg-indigo-600 px-2.5 py-1.5 text-xs font-bold text-white hover:bg-indigo-700"
                                >
                                  🤖 Ping Lab
                                </button>
                              )}
                              <button
                                onClick={() => handleStatusChange(o.id, "received")}
                                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-700"
                              >
                                📦 Received &amp; Notify
                              </button>
                            </>
                          )}
                          {o.status === "received" && (
                            <button
                              onClick={() => handleStatusChange(o.id, "fitted")}
                              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800"
                            >
                              ✅ Mark Fitted
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </main>
  );
}
