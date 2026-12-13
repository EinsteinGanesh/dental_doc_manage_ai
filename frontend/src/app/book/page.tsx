"use client";

import { useCallback, useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface SlotItem {
  time: string;
  label: string;
  session: "morning" | "evening";
  start_iso: string;
  available: boolean;
}

const COMPLAINT_CHIPS = [
  { en: "Tooth Pain", ta: "பல் வலி" },
  { en: "Cleaning / Scaling", ta: "பல் சுத்தம்" },
  { en: "Routine Checkup", ta: "பொதுப் பரிசோதனை" },
  { en: "Swelling / Bleeding", ta: "வீக்கம் / இரத்தம்" },
];

function toDateStr(offsetDays: number): string {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return d.toISOString().slice(0, 10);
}

export default function PublicBookPage() {
  const [lang, setLang] = useState<"en" | "ta">("en");
  const [dateStr, setDateStr] = useState<string>(() => toDateStr(0));
  const [slots, setSlots] = useState<SlotItem[]>([]);
  const [loadingSlots, setLoadingSlots] = useState(true);
  const [selectedSlot, setSelectedSlot] = useState<SlotItem | null>(null);

  // Form
  const [patientName, setPatientName] = useState("");
  const [phone, setPhone] = useState("");
  const [age, setAge] = useState("");
  const [symptoms, setSymptoms] = useState("Routine Checkup");
  const [allergies, setAllergies] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState<{
    appointment_id: string;
    when: string;
    name: string;
    whatsapp_sent: boolean;
  } | null>(null);

  const loadSlots = useCallback(async (targetDate: string) => {
    setLoadingSlots(true);
    setError(null);
    try {
      const res = await fetch(
        `${API_BASE}/api/v1/public/available-slots?date=${encodeURIComponent(targetDate)}`,
        { cache: "no-store" }
      );
      if (!res.ok) throw new Error(`Failed to load slots (${res.status})`);
      const data = await res.json();
      setSlots(data.slots || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load available slots");
    } finally {
      setLoadingSlots(false);
    }
  }, []);

  useEffect(() => {
    setSelectedSlot(null);
    loadSlots(dateStr);
  }, [dateStr, loadSlots]);

  async function handleBook(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedSlot) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/public/book`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_name: patientName.trim(),
          phone: phone.trim(),
          age: age ? Number(age) : null,
          start_iso: selectedSlot.start_iso,
          symptoms: symptoms.trim(),
          allergies: allergies.trim() || null,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (res.status === 409) {
        if (body.refreshed_slots) setSlots(body.refreshed_slots);
        setSelectedSlot(null);
        throw new Error(
          body.detail ||
            (lang === "ta"
              ? "இந்த நேரம் இப்போதுதான் முன்பதிவு செய்யப்பட்டது. வேறு நேரம் தேர்வு செய்யவும்."
              : "That slot was just booked. Please choose another available slot.")
        );
      }
      if (!res.ok) {
        throw new Error(body.detail || `Booking failed (${res.status})`);
      }

      setConfirmed({
        appointment_id: body.appointment.id,
        when: `${dateStr} • ${selectedSlot.label}`,
        name: patientName.trim(),
        whatsapp_sent: Boolean(body.whatsapp_sent),
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Booking failed");
    } finally {
      setSubmitting(false);
    }
  }

  const morningSlots = slots.filter((s) => s.session === "morning");
  const eveningSlots = slots.filter((s) => s.session === "evening");

  if (confirmed) {
    return (
      <main className="min-h-[85vh] bg-slate-100 p-4 flex items-center justify-center">
        <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-sm border border-emerald-300 text-center space-y-4">
          <div className="text-4xl">✅</div>
          <h1 className="text-xl font-bold text-slate-900">
            {lang === "ta" ? "முன்பதிவு உறுதி செய்யப்பட்டது!" : "Appointment Confirmed!"}
          </h1>
          <div className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-950 space-y-1">
            <p className="font-bold">{confirmed.name}</p>
            <p>📅 {confirmed.when}</p>
            <p className="text-xs text-emerald-700">Ref: {confirmed.appointment_id.slice(0, 8).toUpperCase()}</p>
          </div>
          {confirmed.whatsapp_sent && (
            <p className="text-xs text-slate-600">
              📲 {lang === "ta" ? "WhatsApp-க்கு உறுதிப்படுத்தல் அனுப்பப்பட்டது." : "Confirmation sent to your WhatsApp."}
            </p>
          )}
          <button
            onClick={() => {
              setConfirmed(null);
              setSelectedSlot(null);
              loadSlots(dateStr);
            }}
            className="w-full rounded-xl bg-slate-900 py-3 text-sm font-bold text-white"
          >
            {lang === "ta" ? "மற்றொரு நேரம் பதிவு செய்" : "Book Another Appointment"}
          </button>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-slate-100 p-4 pb-12">
      <div className="mx-auto max-w-2xl space-y-5">
        {/* Language Toggle */}
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-bold text-slate-900">
            {lang === "ta" ? "📅 நேரடி அப்பாயின்ட்மென்ட் முன்பதிவு" : "📅 Book Your Dental Appointment"}
          </h1>
          <div className="flex rounded-xl bg-white border border-slate-200 p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => setLang("en")}
              className={`px-3 py-1 rounded-lg ${lang === "en" ? "bg-emerald-600 text-white" : "text-slate-600"}`}
            >
              English
            </button>
            <button
              type="button"
              onClick={() => setLang("ta")}
              className={`px-3 py-1 rounded-lg ${lang === "ta" ? "bg-emerald-600 text-white" : "text-slate-600"}`}
            >
              தமிழ்
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-300 bg-rose-50 p-3.5 text-sm font-medium text-rose-900">
            ⚠️ {error}
          </div>
        )}

        {/* Step 1: Pick a Date */}
        <section className="rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-3">
          <h2 className="text-sm font-bold text-slate-800">
            {lang === "ta" ? "1. தேதி தேர்வு செய்யவும்" : "1. Select Date"}
          </h2>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setDateStr(toDateStr(0))}
              className={`rounded-xl px-4 py-2 text-sm font-semibold border ${
                dateStr === toDateStr(0)
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-slate-50 text-slate-700 border-slate-200"
              }`}
            >
              {lang === "ta" ? "இன்று / Today" : "Today"}
            </button>
            <button
              type="button"
              onClick={() => setDateStr(toDateStr(1))}
              className={`rounded-xl px-4 py-2 text-sm font-semibold border ${
                dateStr === toDateStr(1)
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-slate-50 text-slate-700 border-slate-200"
              }`}
            >
              {lang === "ta" ? "நாளை / Tomorrow" : "Tomorrow"}
            </button>
            <input
              type="date"
              min={toDateStr(0)}
              value={dateStr}
              onChange={(e) => setDateStr(e.target.value)}
              className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </section>

        {/* Step 2: Real-Time Slot Grid */}
        <section className="rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-4">
          <h2 className="text-sm font-bold text-slate-800">
            {lang === "ta" ? "2. காலி நேரத்தைத் தேர்ந்தெடுக்கவும்" : "2. Choose an Available Time"}
          </h2>

          {loadingSlots ? (
            <p className="text-sm text-slate-500">Loading available slots...</p>
          ) : slots.length === 0 ? (
            <p className="text-sm text-amber-800 bg-amber-50 p-3 rounded-xl border border-amber-200">
              {lang === "ta"
                ? "இந்த தேதியில் நேரம் இல்லை (ஞாயிறு விடுமுறை அல்லது அனைத்து நேரமும் முடிந்துவிட்டது)."
                : "No slots available on this date (clinic closed or all slots passed)."}
            </p>
          ) : (
            <div className="space-y-4">
              {morningSlots.length > 0 && (
                <div>
                  <p className="text-xs font-semibold uppercase text-slate-500 mb-2">
                    ☀️ {lang === "ta" ? "காலை / Morning" : "Morning"}
                  </p>
                  <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                    {morningSlots.map((s) => (
                      <button
                        type="button"
                        key={s.start_iso}
                        disabled={!s.available}
                        onClick={() => setSelectedSlot(s)}
                        className={`rounded-xl py-2.5 px-2 text-xs font-bold border transition ${
                          selectedSlot?.start_iso === s.start_iso
                            ? "bg-emerald-700 text-white border-emerald-700 ring-2 ring-emerald-300"
                            : s.available
                            ? "bg-emerald-50 text-emerald-900 border-emerald-300 hover:bg-emerald-100"
                            : "bg-slate-100 text-slate-400 border-slate-200 cursor-not-allowed line-through"
                        }`}
                      >
                        {s.label}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {eveningSlots.length > 0 && (
                <div>
                  <p className="text-xs font-semibold uppercase text-slate-500 mb-2">
                    🌆 {lang === "ta" ? "மாலை / Evening" : "Evening"}
                  </p>
                  <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                    {eveningSlots.map((s) => (
                      <button
                        type="button"
                        key={s.start_iso}
                        disabled={!s.available}
                        onClick={() => setSelectedSlot(s)}
                        className={`rounded-xl py-2.5 px-2 text-xs font-bold border transition ${
                          selectedSlot?.start_iso === s.start_iso
                            ? "bg-emerald-700 text-white border-emerald-700 ring-2 ring-emerald-300"
                            : s.available
                            ? "bg-emerald-50 text-emerald-900 border-emerald-300 hover:bg-emerald-100"
                            : "bg-slate-100 text-slate-400 border-slate-200 cursor-not-allowed line-through"
                        }`}
                      >
                        {s.label}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>

        {/* Step 3: Patient Details */}
        {selectedSlot && (
          <form
            onSubmit={handleBook}
            className="rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-4"
          >
            <h2 className="text-sm font-bold text-slate-800">
              {lang === "ta"
                ? `3. உங்கள் விவரங்கள் (${selectedSlot.label})`
                : `3. Your Details (${selectedSlot.label})`}
            </h2>

            <div className="grid gap-3 sm:grid-cols-3">
              <input
                required
                value={patientName}
                onChange={(e) => setPatientName(e.target.value)}
                placeholder={lang === "ta" ? "பெயர் / Full Name *" : "Full Name *"}
                className="rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
              />
              <input
                required
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder={lang === "ta" ? "WhatsApp எண் (10 இலக்கம்) *" : "10-digit WhatsApp Phone *"}
                className="rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
              />
              <input
                type="number"
                min={1}
                max={120}
                value={age}
                onChange={(e) => setAge(e.target.value)}
                placeholder={lang === "ta" ? "வயது / Age" : "Age"}
                className="rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
              />
            </div>

            <div>
              <p className="text-xs font-semibold text-slate-600 mb-1.5">
                {lang === "ta" ? "பிரச்சனை / Chief Complaint" : "Chief Complaint"}
              </p>
              <div className="flex flex-wrap gap-2">
                {COMPLAINT_CHIPS.map((c) => (
                  <button
                    type="button"
                    key={c.en}
                    onClick={() => setSymptoms(c.en)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold border ${
                      symptoms === c.en
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-slate-50 text-slate-700 border-slate-200"
                    }`}
                  >
                    {lang === "ta" ? c.ta : c.en}
                  </button>
                ))}
              </div>
            </div>

            <input
              value={allergies}
              onChange={(e) => setAllergies(e.target.value)}
              placeholder={
                lang === "ta"
                  ? "மருந்து அலர்ஜி உள்ளதா? (எ.கா: Penicillin, இல்லையெனில் காலியாக விடவும்)"
                  : "Any Drug Allergy? (e.g. Penicillin, or leave blank if none)"
              }
              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
            />

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-emerald-600 py-3.5 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {submitting
                ? "Booking..."
                : lang === "ta"
                ? "✅ அப்பாயின்ட்மென்ட் உறுதி செய்"
                : "✅ Confirm Appointment"}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
