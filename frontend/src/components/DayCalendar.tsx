"use client";

import { useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface CalendarPatientInfo {
  id: string;
  full_name: string;
  phone: string;
  age?: number | null;
  patient_allergies?: { allergen_name: string }[];
  patient_conditions?: { condition_name: string }[];
}

export interface CalendarAppointment {
  id: string;
  scheduled_start: string;
  scheduled_end?: string;
  chief_complaint?: string | null;
  status: string;
  patients: CalendarPatientInfo;
}

export interface BlockedSlotItem {
  id: string;
  start_time: string;
  end_time: string;
  reason?: string | null;
}

interface DayCalendarProps {
  selectedDate: string; // YYYY-MM-DD
  appointments: CalendarAppointment[];
  blockedSlots: BlockedSlotItem[];
  selectedAppointmentId?: string | null;
  onSelectAppointment: (appt: CalendarAppointment) => void;
  onDataChanged: () => Promise<void> | void;
}

interface TimeSlotDef {
  minutes: number; // minutes since midnight IST
  hhmm: string;
  label: string;
  session: "morning" | "evening";
}

function buildClinicSlots(): TimeSlotDef[] {
  const slots: TimeSlotDef[] = [];
  const addRange = (startMins: number, endMins: number, session: "morning" | "evening") => {
    for (let m = startMins; m < endMins; m += 30) {
      const h24 = Math.floor(m / 60);
      const min = m % 60;
      const hhmm = `${String(h24).padStart(2, "0")}:${String(min).padStart(2, "0")}`;
      const period = h24 >= 12 ? "PM" : "AM";
      const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
      const label = `${String(h12).padStart(2, "0")}:${String(min).padStart(2, "0")} ${period}`;
      slots.push({ minutes: m, hhmm, label, session });
    }
  };
  // Morning: 09:30 (570) to 13:30 (810)
  addRange(9 * 60 + 30, 13 * 60 + 30, "morning");
  // Evening: 16:30 (990) to 20:30 (1230)
  addRange(16 * 60 + 30, 20 * 60 + 30, "evening");
  return slots;
}

const CLINIC_SLOTS = buildClinicSlots();

function getMinutesIST(iso: string): number {
  const d = new Date(iso);
  const istStr = d.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "Asia/Kolkata",
  });
  const [h, m] = istStr.split(":").map(Number);
  return h * 60 + m;
}

function getTodayIST(): string {
  return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
}

function getNowMinutesIST(): number {
  return getMinutesIST(new Date().toISOString());
}

const STATUS_STYLE: Record<string, { border: string; pill: string; label: string }> = {
  scheduled: {
    border: "border-l-blue-600",
    pill: "bg-blue-100 text-blue-800",
    label: "Scheduled",
  },
  checked_in: {
    border: "border-l-amber-500",
    pill: "bg-amber-100 text-amber-900",
    label: "Checked In",
  },
  in_chair: {
    border: "border-l-purple-600",
    pill: "bg-purple-100 text-purple-800",
    label: "In Chair",
  },
  billing: {
    border: "border-l-teal-600",
    pill: "bg-teal-100 text-teal-800",
    label: "Billing",
  },
  checked_out: {
    border: "border-l-emerald-600",
    pill: "bg-emerald-100 text-emerald-800",
    label: "Checked Out",
  },
};

export function DayCalendar({
  selectedDate,
  appointments,
  blockedSlots,
  selectedAppointmentId,
  onSelectAppointment,
  onDataChanged,
}: DayCalendarProps) {
  const [nowMins, setNowMins] = useState<number>(getNowMinutesIST);
  const isToday = selectedDate === getTodayIST();

  // Quick-slot modal state
  const [modalSlot, setModalSlot] = useState<TimeSlotDef | null>(null);
  const [modalTab, setModalTab] = useState<"book" | "block">("book");
  const [quickName, setQuickName] = useState("");
  const [quickPhone, setQuickPhone] = useState("");
  const [quickComplaint, setQuickComplaint] = useState("Toothache");
  const [blockReason, setBlockReason] = useState("Doctor Unavailable");
  const [submitting, setSubmitting] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setInterval(() => setNowMins(getNowMinutesIST()), 60000);
    return () => clearInterval(timer);
  }, []);

  async function handleQuickBook(e: React.FormEvent) {
    e.preventDefault();
    if (!modalSlot) return;
    setSubmitting(true);
    setModalError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/public/book`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_name: quickName.trim(),
          phone: quickPhone.trim(),
          start_iso: `${selectedDate}T${modalSlot.hhmm}:00+05:30`,
          symptoms: quickComplaint.trim() || "Checkup",
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      setQuickName("");
      setQuickPhone("");
      setModalSlot(null);
      await onDataChanged();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Quick book failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleQuickBlock(e: React.FormEvent) {
    e.preventDefault();
    if (!modalSlot) return;
    setSubmitting(true);
    setModalError(null);
    try {
      const endMins = modalSlot.minutes + 30;
      const endHh = String(Math.floor(endMins / 60)).padStart(2, "0");
      const endMm = String(endMins % 60).padStart(2, "0");
      const res = await fetch(`${API_BASE}/api/v1/clinic/blocked-slots`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          start_time: `${selectedDate}T${modalSlot.hhmm}:00+05:30`,
          end_time: `${selectedDate}T${endHh}:${endMm}:00+05:30`,
          reason: blockReason.trim() || "Blocked",
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      setModalSlot(null);
      await onDataChanged();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Block slot failed");
    } finally {
      setSubmitting(false);
    }
  }

  const morningRows = CLINIC_SLOTS.filter((s) => s.session === "morning");
  const eveningRows = CLINIC_SLOTS.filter((s) => s.session === "evening");

  function renderSlotRow(slot: TimeSlotDef) {
    const slotEnd = slot.minutes + 30;
    const matchingAppts = appointments.filter((a) => {
      const m = getMinutesIST(a.scheduled_start);
      return m >= slot.minutes && m < slotEnd;
    });
    const matchingBlocks = blockedSlots.filter((b) => {
      const bStart = getMinutesIST(b.start_time);
      const bEnd = getMinutesIST(b.end_time);
      return bStart < slotEnd && bEnd > slot.minutes;
    });
    const showNowLine = isToday && nowMins >= slot.minutes && nowMins < slotEnd;
    const isEmpty = matchingAppts.length === 0 && matchingBlocks.length === 0;

    return (
      <div
        key={slot.hhmm}
        className="relative grid grid-cols-12 border-b border-slate-100 min-h-[60px]"
      >
        {showNowLine && (
          <div
            className="pointer-events-none absolute left-0 right-0 z-10 flex items-center"
            style={{ top: `${((nowMins - slot.minutes) / 30) * 100}%` }}
          >
            <span className="h-2.5 w-2.5 rounded-full bg-rose-600 -ml-1" />
            <div className="h-0.5 flex-1 bg-rose-600" />
          </div>
        )}

        {/* Time Label */}
        <div className="col-span-3 sm:col-span-2 py-2.5 px-2 text-xs font-semibold text-slate-500 border-r border-slate-100 flex items-start">
          {slot.label}
        </div>

        {/* Slot Body */}
        <div className="col-span-9 sm:col-span-10 p-1.5 space-y-1.5">
          {matchingBlocks.map((blk) => (
            <div
              key={blk.id}
              className="rounded-xl border border-slate-300 bg-slate-200/70 px-3 py-2 text-xs font-semibold text-slate-700"
              style={{
                backgroundImage:
                  "repeating-linear-gradient(45deg, transparent, transparent 6px, rgba(148,163,184,0.2) 6px, rgba(148,163,184,0.2) 12px)",
              }}
            >
              🚫 Blocked: {blk.reason || "Unavailable"}
            </div>
          ))}

          {matchingAppts.map((appt) => {
            const st = STATUS_STYLE[appt.status] || STATUS_STYLE.scheduled;
            const isSelected = selectedAppointmentId === appt.id;
            const allergies = appt.patients?.patient_allergies || [];
            const conditions = appt.patients?.patient_conditions || [];
            const durationMins = appt.scheduled_end
              ? Math.max(30, getMinutesIST(appt.scheduled_end) - getMinutesIST(appt.scheduled_start))
              : 30;
            const spanExtra = durationMins > 30 ? "min-h-[84px]" : "";

            return (
              <button
                type="button"
                key={appt.id}
                onClick={() => onSelectAppointment(appt)}
                className={`w-full text-left rounded-xl border-l-4 ${st.border} ${spanExtra} p-2.5 transition shadow-xs border ${
                  isSelected
                    ? "bg-slate-900 text-white border-slate-900 ring-2 ring-slate-400"
                    : "bg-white text-slate-900 border-slate-200 hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-sm truncate">
                    {appt.patients?.full_name || "Patient"}
                    {appt.patients?.age ? ` (${appt.patients.age})` : ""}
                  </span>
                  <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${st.pill}`}>
                    {st.label}
                  </span>
                </div>
                <p className={`text-xs mt-0.5 truncate ${isSelected ? "text-slate-300" : "text-slate-600"}`}>
                  🦷 {appt.chief_complaint || "Consultation"}
                </p>
                {(allergies.length > 0 || conditions.length > 0) && (
                  <div className="flex flex-wrap gap-1 mt-1.5">
                    {allergies.map((a) => (
                      <span
                        key={a.allergen_name}
                        className="rounded bg-rose-600 px-1.5 py-0.5 text-[10px] font-bold text-white"
                      >
                        ⚠️ {a.allergen_name}
                      </span>
                    ))}
                    {conditions.map((c) => (
                      <span
                        key={c.condition_name}
                        className="rounded bg-amber-500 px-1.5 py-0.5 text-[10px] font-bold text-slate-950"
                      >
                        ⚠️ {c.condition_name}
                      </span>
                    ))}
                  </div>
                )}
              </button>
            );
          })}

          {isEmpty && (
            <button
              type="button"
              onClick={() => {
                setModalSlot(slot);
                setModalTab("book");
                setModalError(null);
              }}
              className="w-full h-full min-h-[44px] rounded-lg border border-dashed border-transparent hover:border-slate-300 hover:bg-slate-50 text-left px-3 text-xs text-transparent hover:text-slate-500 transition"
            >
              + Quick Book / Block {slot.label}
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-2xl bg-white border border-slate-200 shadow-sm overflow-hidden">
      <div className="bg-slate-50 px-3 py-2 border-b border-slate-200 text-xs font-bold text-slate-600 uppercase">
        ☀️ Morning Session (09:30 AM – 01:30 PM)
      </div>
      <div>{morningRows.map(renderSlotRow)}</div>

      {/* Lunch Break Divider */}
      <div className="bg-slate-100 border-y border-slate-200 px-3 py-2 text-center text-xs font-semibold text-slate-500">
        🍽️ 01:30 PM – 04:30 PM — Lunch Break
      </div>

      <div className="bg-slate-50 px-3 py-2 border-b border-slate-200 text-xs font-bold text-slate-600 uppercase">
        🌆 Evening Session (04:30 PM – 08:30 PM)
      </div>
      <div>{eveningRows.map(renderSlotRow)}</div>

      {/* Quick Book / Block Slot Modal */}
      {modalSlot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-lg space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">
                🕒 {selectedDate} • {modalSlot.label}
              </h3>
              <button
                type="button"
                onClick={() => setModalSlot(null)}
                className="text-slate-400 hover:text-slate-700 font-bold"
              >
                ✕
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2 rounded-xl bg-slate-100 p-1 text-xs font-bold">
              <button
                type="button"
                onClick={() => setModalTab("book")}
                className={`rounded-lg py-2 ${
                  modalTab === "book" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
                }`}
              >
                ➕ Quick Book
              </button>
              <button
                type="button"
                onClick={() => setModalTab("block")}
                className={`rounded-lg py-2 ${
                  modalTab === "block" ? "bg-white text-rose-700 shadow-xs" : "text-slate-600"
                }`}
              >
                🚫 Block Slot
              </button>
            </div>

            {modalError && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 p-2.5 text-xs text-rose-800">
                ⚠️ {modalError}
              </div>
            )}

            {modalTab === "book" ? (
              <form onSubmit={handleQuickBook} className="space-y-3">
                <input
                  required
                  value={quickName}
                  onChange={(e) => setQuickName(e.target.value)}
                  placeholder="Patient Name *"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  required
                  value={quickPhone}
                  onChange={(e) => setQuickPhone(e.target.value)}
                  placeholder="10-digit Phone *"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  value={quickComplaint}
                  onChange={(e) => setQuickComplaint(e.target.value)}
                  placeholder="Chief Complaint"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full rounded-xl bg-emerald-600 py-2.5 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  {submitting ? "Booking..." : "✅ Confirm Quick Book"}
                </button>
              </form>
            ) : (
              <form onSubmit={handleQuickBlock} className="space-y-3">
                <input
                  required
                  value={blockReason}
                  onChange={(e) => setBlockReason(e.target.value)}
                  placeholder="Reason (e.g. Emergency / Lunch / Leave)"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full rounded-xl bg-rose-600 py-2.5 text-sm font-bold text-white hover:bg-rose-700 disabled:opacity-50"
                >
                  {submitting ? "Blocking..." : "🚫 Block This 30-Min Slot"}
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
