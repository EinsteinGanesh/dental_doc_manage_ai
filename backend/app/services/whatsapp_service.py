from datetime import datetime
from typing import Callable, Optional
import httpx

from app.config import settings
from app.services.availability import IST_TZ
from app.schemas import CreateExpenseRequest, VoiceIntakeExtraction, WhatsAppButton, WhatsAppIntentExtraction
from app.services.finance_service import CATEGORY_LABELS
from app.services.intake_pipeline import evaluate_intake
from app.services.supabase_repo import (
    adjust_stock_by_name,
    check_doctor_slot_conflict,
    confirm_intake_and_book,
    create_clinic_expense,
    delay_lab_order_expected_date,
    fetch_due_follow_up_reminders,
    find_next_available_slot,
    get_default_doctor_id,
    get_doctor_dashboard_data,
    get_finance_summary,
    get_lab_order_by_id,
    get_latest_pending_clarification_for_nurse,
    get_latest_pending_intake_for_nurse,
    get_staff_role_by_phone,
    get_supabase_client,
    list_medicine_inventory,
    load_safety_rules,
    log_voice_intake,
    record_payment_by_patient,
    reject_intake_log,
    update_follow_up_reminder_status,
    update_intake_log_slot,
    update_lab_order_status,
    update_voice_intake_log,
)


def _merge_extractions(prev: VoiceIntakeExtraction, curr: VoiceIntakeExtraction) -> VoiceIntakeExtraction:
    """Merge follow-up clarification fields into a previous partial intake without losing prior details."""
    def _merge_list(a: list[str], b: list[str]) -> list[str]:
        return list(dict.fromkeys([*a, *b]))

    return VoiceIntakeExtraction(
        patient_name=curr.patient_name or prev.patient_name,
        phone=curr.phone or prev.phone,
        age=curr.age if curr.age is not None else prev.age,
        symptoms=_merge_list(prev.symptoms, curr.symptoms),
        medical_conditions=_merge_list(prev.medical_conditions, curr.medical_conditions),
        allergies=_merge_list(prev.allergies, curr.allergies),
        allergy_status_mentioned=prev.allergy_status_mentioned or curr.allergy_status_mentioned,
        prescribed_medicines=_merge_list(prev.prescribed_medicines, curr.prescribed_medicines),
        appointment_datetime=curr.appointment_datetime or prev.appointment_datetime,
        clarification_needed_ta=None,
    )


def dispatch_whatsapp_intent(
    transcript: str,
    sender_phone: str,
    intent_extractor: Callable[[str], WhatsAppIntentExtraction],
    detected_language: str = "ta-IN",
) -> dict:
    """
    Route any Tamil/Tanglish WhatsApp message (nurse or doctor) to the right hospital action:
    - book_appointment
    - record_payment
    - stock_received
    - medicine_given
    - doctor_appointments / doctor_sales / doctor_summary
    """
    parsed = intent_extractor(transcript)

    if parsed.intent == "book_appointment":
        intake = VoiceIntakeExtraction(
            patient_name=parsed.patient_name,
            phone=parsed.phone,
            age=parsed.age,
            symptoms=parsed.symptoms,
            medical_conditions=parsed.medical_conditions,
            allergies=parsed.allergies,
            allergy_status_mentioned=parsed.allergy_status_mentioned,
            prescribed_medicines=parsed.prescribed_medicines,
            appointment_datetime=parsed.appointment_datetime,
            clarification_needed_ta=parsed.clarification_needed_ta,
        )
        pending_draft = get_latest_pending_clarification_for_nurse(sender_phone)
        merged_transcript = transcript
        was_edit = False
        if pending_draft and pending_draft.get("extracted_json"):
            try:
                prev_intake = VoiceIntakeExtraction.model_validate(pending_draft["extracted_json"])
                draft_status = pending_draft.get("status") or "pending_clarification"
                is_partial_update = (
                    (not intake.patient_name and bool(prev_intake.patient_name))
                    or (not intake.phone and bool(prev_intake.phone))
                    or (not intake.appointment_datetime and bool(prev_intake.appointment_datetime))
                )
                if draft_status in ("pending_clarification", "rejected") or (
                    draft_status == "pending_confirmation" and is_partial_update
                ):
                    was_edit = draft_status in ("rejected", "pending_confirmation")
                    intake = _merge_extractions(prev_intake, intake)
                    prev_raw = (pending_draft.get("raw_transcript") or "").strip()
                    if prev_raw:
                        merged_transcript = f"{prev_raw} | {transcript}"
                else:
                    pending_draft = None
            except Exception:
                pending_draft = None

        slot_conflict = False
        suggested_slot_iso: Optional[str] = None
        if intake.appointment_datetime:
            try:
                doc_id = get_default_doctor_id()
                slot_conflict = check_doctor_slot_conflict(doc_id, intake.appointment_datetime)
                if slot_conflict:
                    suggested_slot_iso = find_next_available_slot(doc_id, intake.appointment_datetime)
            except Exception:
                slot_conflict = False

        result = evaluate_intake(
            transcript=merged_transcript,
            detected_language=detected_language,
            extractor_fn=lambda _: intake,
            slot_conflict=slot_conflict,
            safety_rules=load_safety_rules(),
        )

        if slot_conflict and suggested_slot_iso and intake.appointment_datetime:
            req_time = datetime.fromisoformat(intake.appointment_datetime).strftime("%I:%M %p")
            sug_time = datetime.fromisoformat(suggested_slot_iso).strftime("%I:%M %p")
            result.whatsapp_reply_ta = (
                f"⚠️ {req_time} நேரத்தில் ஏற்கனவே வேறு நோயாளிக்கு அப்பாயின்ட்மென்ட் உள்ளது.\n"
                f"{sug_time}-க்கு (1 மணி நேரம் கழித்து) மாற்றலாமா?"
            )
            result.whatsapp_buttons = [
                WhatsAppButton(id="move_slot", title=f"✅ {sug_time} மாற்றவும்"),
                WhatsAppButton(id="edit_intake", title="🕒 வேறு நேரம்"),
            ]

        elif was_edit and not result.requires_clarification:
            result.whatsapp_reply_ta = f"✏️ விவரம் மாற்றப்பட்டது! இது சரியா என்று சரிபார்க்கவும்:\n\n{result.whatsapp_reply_ta}"

        if pending_draft and pending_draft.get("id"):
            update_voice_intake_log(pending_draft["id"], result)
            result.intake_log_id = pending_draft["id"]
        else:
            result.intake_log_id = log_voice_intake(sender_phone, result, stt_provider="whatsapp")
        buttons = []
        for b in result.whatsapp_buttons:
            btn_id = f"{b.id}:{result.intake_log_id}" if result.intake_log_id else b.id
            buttons.append({"id": btn_id, "title": b.title})
        return {
            "intent": parsed.intent,
            "reply_ta": result.whatsapp_reply_ta,
            "buttons": buttons,
            "data": result.model_dump(),
        }

    if parsed.intent == "record_payment":
        entries = list(parsed.payments)
        if not entries and parsed.amount_received and parsed.amount_received > 0:
            from app.schemas import PaymentEntry
            entries = [
                PaymentEntry(
                    patient_name=parsed.patient_name,
                    phone=parsed.phone,
                    amount_received=parsed.amount_received,
                    payment_method=parsed.payment_method,
                )
            ]

        if not entries:
            return {
                "intent": parsed.intent,
                "reply_ta": "❓ எவ்வளவு தொகை (₹) மற்றும் எந்த நோயாளி என்று சொல்லவும்?",
                "buttons": [],
                "data": parsed.model_dump(),
            }

        recorded = []
        not_found = []
        for entry in entries:
            method = entry.payment_method or "cash"
            try:
                rec = record_payment_by_patient(
                    patient_name=entry.patient_name,
                    phone=entry.phone,
                    amount=entry.amount_received,
                    method=method,
                )
                recorded.append(
                    f"✅ {rec['patient_name']} — ₹{entry.amount_received:,.0f} ({method.upper()})"
                )
            except ValueError:
                who = entry.patient_name or entry.phone or "Unknown"
                not_found.append(f"{who} (₹{entry.amount_received:,.0f})")

        lines = []
        if recorded:
            lines.append("💰 *கட்டணம் பதிவு செய்யப்பட்டது:*")
            lines.extend(recorded)
        if not_found:
            lines.append(
                f"❓ பதிவில் இல்லாத நோயாளிகள்: {', '.join(not_found)}. "
                f"முதலில் இவர்களைப் பதிவு செய்யவும்."
            )
        return {
            "intent": parsed.intent,
            "reply_ta": "\n".join(lines),
            "buttons": [],
            "data": {"recorded": recorded, "not_found": not_found},
        }

    if parsed.intent == "record_expense":
        amt = parsed.expense_amount or parsed.amount_received
        if not amt or amt <= 0:
            return {
                "intent": parsed.intent,
                "reply_ta": "❓ செலவுத் தொகை (₹) எவ்வளவு என்று சொல்லவும் (எ.கா: ஹாஸ்பிட்டல் ரென்ட் 20000).",
                "buttons": [],
                "data": parsed.model_dump(),
            }
        cat = parsed.expense_category or "other"
        mode = parsed.expense_payment_mode or "Cash"
        exp = create_clinic_expense(
            CreateExpenseRequest(
                category=cat,
                amount=amt,
                payment_mode=mode,
                description=parsed.expense_description or CATEGORY_LABELS.get(cat, "Clinic Expense"),
            )
        )
        fin = get_finance_summary()
        cat_label = CATEGORY_LABELS.get(cat, cat)
        reply = (
            f"✅ செலவு பதிவு செய்யப்பட்டது: {cat_label} — ₹{amt:,.0f} ({mode})\n"
            f"📊 இந்த மாத மொத்த வசூல்: ₹{fin['month_collection']['total']:,.0f}\n"
            f"💸 இந்த மாத மொத்த செலவு: ₹{fin['month_expenses']:,.0f}\n"
            f"💰 நிகர பணப்புழக்கம் (Net Cash Flow): ₹{fin['month_net_cashflow']:,.0f}"
        )
        return {"intent": parsed.intent, "reply_ta": reply, "buttons": [], "data": {"expense": exp, "finance": fin}}

    if parsed.intent in ("stock_received", "medicine_given"):
        if not parsed.medicine_name or not parsed.quantity:
            return {
                "intent": parsed.intent,
                "reply_ta": "❓ மருந்தின் பெயர் மற்றும் எண்ணிக்கையைச் சொல்லவும் (எ.கா: Amoxicillin 50 tablets).",
                "buttons": [],
                "data": parsed.model_dump(),
            }
        delta = parsed.quantity if parsed.intent == "stock_received" else -parsed.quantity
        try:
            med = adjust_stock_by_name(parsed.medicine_name, delta)
        except ValueError:
            return {
                "intent": parsed.intent,
                "reply_ta": f"❓ '{parsed.medicine_name}' என்ற மருந்து இருப்பு பட்டியலில் (Inventory) இல்லை. முதலில் Inventory பக்கத்தில் சேர்க்கவும்.",
                "buttons": [],
                "data": parsed.model_dump(),
            }
        action_ta = "இருப்பில் சேர்க்கப்பட்டது" if delta > 0 else "நோயாளிக்கு வழங்கப்பட்டது"
        low_note = ""
        if int(med["current_stock"]) <= int(med["reorder_level"]):
            low_note = f"\n🚨 எச்சரிக்கை: {med['medicine_name']} இருப்பு குறைவாக உள்ளது ({med['current_stock']} {med['unit']}). சப்ளையரிடம் ஆர்டர் செய்யவும்!"
        return {
            "intent": parsed.intent,
            "reply_ta": f"💊 {med['medicine_name']} ({abs(delta)} {med['unit']}) {action_ta}. தற்போதைய இருப்பு: {med['current_stock']}.{low_note}",
            "buttons": [],
            "data": med,
        }

    # Doctor intents: doctor_appointments, doctor_sales, doctor_summary
    if parsed.intent in ("doctor_sales", "doctor_summary"):
        sender_role = get_staff_role_by_phone(sender_phone)
        if sender_role not in ("doctor", "admin"):
            return {
                "intent": parsed.intent,
                "reply_ta": "மன்னிக்கவும், மொத்த வருமான விவரங்கள் டாக்டருக்கு மட்டுமே அணுக முடியும்.",
                "buttons": [],
                "data": {"access_denied": True},
            }

    dash = get_doctor_dashboard_data()
    rev = dash["revenue"]
    appts = dash["appointments"]

    if parsed.intent == "doctor_appointments":
        lines = [f"📅 *இன்றைய அப்பாயின்ட்மென்ட்கள் ({len(appts)}):*"]
        for a in appts[:10]:
            p = a.get("patients") or {}
            time_label = ""
            if a.get("scheduled_start"):
                try:
                    dt = datetime.fromisoformat(a["scheduled_start"].replace("Z", "+00:00"))
                    time_label = f"🕒 {dt.astimezone(IST_TZ).strftime('%I:%M %p')} — "
                except Exception:
                    time_label = ""
            lines.append(f"• {time_label}{p.get('full_name', 'Patient')} ({a.get('status')}) — {a.get('chief_complaint') or '-'}")
        if not appts:
            lines.append("இன்று அப்பாயின்ட்மென்ட்கள் இல்லை.")
        return {"intent": parsed.intent, "reply_ta": "\n".join(lines), "buttons": [], "data": dash}

    if parsed.intent == "doctor_sales":
        reply = (
            f"💰 *இன்றைய மொத்த வசூல் / Total Sales:*\n"
            f"• மொத்த பில்: ₹{rev['total_billed']:,.0f}\n"
            f"• வசூல்: ₹{rev['total_collected']:,.0f}\n"
            f"  - Cash: ₹{rev['by_method']['cash']:,.0f}\n"
            f"  - UPI: ₹{rev['by_method']['upi']:,.0f}\n"
            f"  - Card: ₹{rev['by_method']['card']:,.0f}\n"
            f"• நிலுவை: ₹{rev['pending_balance']:,.0f}"
        )
        return {"intent": parsed.intent, "reply_ta": reply, "buttons": [], "data": rev}

    # doctor_summary (all access: appointments + sales + low stock)
    inv = list_medicine_inventory()
    low_count = len(inv.get("notifications", []))
    reply = (
        f"{dash['morning_digest_ta']}\n\n"
        f"💰 Cash: ₹{rev['by_method']['cash']:,.0f} | UPI: ₹{rev['by_method']['upi']:,.0f} | Card: ₹{rev['by_method']['card']:,.0f}\n"
        f"💊 குறைந்த மருந்து எச்சரிக்கைகள் (Low Stock): {low_count}"
    )
    return {"intent": "doctor_summary", "reply_ta": reply, "buttons": [], "data": {"dashboard": dash, "low_stock_count": low_count}}


async def download_whatsapp_media(media_id: str) -> bytes:
    """Download voice note audio bytes from Meta WhatsApp Cloud API."""
    if not settings.whatsapp_access_token:
        raise RuntimeError("WHATSAPP_ACCESS_TOKEN is not configured.")
    headers = {"Authorization": f"Bearer {settings.whatsapp_access_token}"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        meta_resp = await client.get(f"https://graph.facebook.com/v21.0/{media_id}", headers=headers)
        meta_resp.raise_for_status()
        media_url = meta_resp.json()["url"]
        bin_resp = await client.get(media_url, headers=headers)
        bin_resp.raise_for_status()
        return bin_resp.content


async def send_whatsapp_reply(
    phone_number_id: str,
    to_phone: str,
    body_text: str,
    buttons: Optional[list[dict]] = None,
) -> None:
    """Send a Tamil text or interactive button reply via Meta WhatsApp Cloud API."""
    if not settings.whatsapp_access_token:
        return

    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }

    if buttons:
        payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": body_text},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": b["id"], "title": b["title"][:20]}}
                        for b in buttons[:3]
                    ]
                },
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "text",
            "text": {"body": body_text},
        }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            print(f"[WhatsApp Send Error] status={resp.status_code} body={resp.text}")
        else:
            print(f"[WhatsApp Sent] to={to_phone} status={resp.status_code}")


async def send_whatsapp_typing_indicator(phone_number_id: str, message_id: str) -> None:
    """Mark incoming message as read (blue ticks) and show 'typing...' while AI processes."""
    if not settings.whatsapp_access_token or not phone_number_id or not message_id:
        return

    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
        "typing_indicator": {"type": "text"},
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(url, headers=headers, json=payload)
    except Exception:
        pass


def handle_whatsapp_button_reply(button_id: str, sender_phone: str) -> dict:
    """
    Process nurse interactive button taps:
    - confirm_intake[:<log_id>] -> books patient + appointment in Supabase
    - edit_intake[:<log_id>]    -> marks draft rejected and asks nurse to re-send
    """
    action, _, explicit_id = button_id.partition(":")
    log_id = explicit_id or get_latest_pending_intake_for_nurse(sender_phone)

    if action == "confirm_intake":
        if not log_id:
            return {
                "status": "not_found",
                "reply_ta": "❓ உறுதிப்படுத்த நிலுவையில் உள்ள பதிவு எதுவும் இல்லை. தயவுசெய்து மீண்டும் அனுப்பவும்.",
            }
        doctor_id = get_default_doctor_id()
        booking = confirm_intake_and_book(log_id, doctor_id)
        return {
            "status": "confirmed",
            "reply_ta": "✅ முன்பதிவு உறுதி செய்யப்பட்டது! நோயாளி மற்றும் நேரம் பதிவு செய்யப்பட்டது.",
            "booking": booking,
        }

    if action == "move_slot":
        if not log_id:
            return {
                "status": "not_found",
                "reply_ta": "❓ நேரம் மாற்ற வேண்டிய பதிவு இல்லை. தயவுசெய்து மீண்டும் அனுப்பவும்.",
            }
        client = get_supabase_client()
        doctor_id = get_default_doctor_id()
        row = client.table("voice_intake_logs").select("*").eq("id", log_id).single().execute().data
        current_dt = row["extracted_json"]["appointment_datetime"]
        next_slot_iso = find_next_available_slot(doctor_id, current_dt)
        extracted = update_intake_log_slot(log_id, next_slot_iso)
        next_time_str = datetime.fromisoformat(next_slot_iso).strftime("%I:%M %p")

        if extracted.get("patient_name") and extracted.get("phone"):
            booking = confirm_intake_and_book(log_id, doctor_id)
            return {
                "status": "confirmed",
                "reply_ta": f"✅ நேரம் {next_time_str}-க்கு மாற்றப்பட்டு முன்பதிவு உறுதி செய்யப்பட்டது!",
                "booking": booking,
            }
        return {
            "status": "slot_moved",
            "reply_ta": f"✅ நேரம் {next_time_str}-க்கு மாற்றப்பட்டது. தயவுசெய்து நோயாளி பெயர் மற்றும் போன் எண்ணை அனுப்பவும்.",
        }

    if action == "edit_intake":
        if log_id:
            reject_intake_log(log_id)
        return {
            "status": "rejected",
            "reply_ta": "✏️ சரி. தயவுசெய்து சரியான விவரங்களை மீண்டும் குரல் பதிவாக (Voice Note) அனுப்பவும்.",
        }

    if action == "reminder_confirm":
        if log_id:
            update_follow_up_reminder_status(log_id, "confirmed")
        return {
            "status": "confirmed",
            "reply_ta": "✅ நன்றி! உங்கள் வருகை உறுதி செய்யப்பட்டது. மருத்துவமனையில் சந்திப்போம்!",
        }

    if action == "reminder_reschedule":
        if log_id:
            update_follow_up_reminder_status(log_id, "reschedule_requested")
        return {
            "status": "reschedule_requested",
            "reply_ta": "🕒 சரி! உங்களுக்கு வசதியான புதிய தேதி மற்றும் நேரத்தை அனுப்பவும், நாங்கள் மாற்றித் தருகிறோம்.",
        }

    if action == "book_fitting":
        return {
            "status": "book_fitting_requested",
            "reply_ta": "📅 சரி! உங்கள் பொருத்துதல் (Fitting) சிகிச்சைக்கு எந்த தேதி மற்றும் நேரம் வசதியாக இருக்கும் என்று சொல்லவும் (எ.கா: நாளை காலை 11 மணி).",
        }

    if action == "lab_ready":
        if not log_id:
            return {"status": "not_found", "reply_ta": "❓ Lab order ID missing."}
        updated_order = update_lab_order_status(log_id, "received")
        return {
            "status": "lab_received",
            "reply_ta": "✅ நன்றி! Lab order 'Received' என பதிவு செய்யப்பட்டது. நோயாளிக்கு தகவல் அனுப்பப்படுகிறது.",
            "notify_order": updated_order,
        }

    if action == "lab_delayed":
        if not log_id:
            return {"status": "not_found", "reply_ta": "❓ Lab order ID missing."}
        delayed = delay_lab_order_expected_date(log_id, extra_days=2)
        return {
            "status": "lab_delayed",
            "reply_ta": f"⏳ சரி! புதிய எதிர்பார்க்கப்படும் தேதி {delayed['expected_date']} என மாற்றப்பட்டது.",
        }

    if action == "cancel_self_book":
        if log_id:
            from app.services.supabase_repo import remove_appointment_from_queue
            remove_appointment_from_queue(log_id)
        return {
            "status": "cancelled",
            "reply_ta": "❌ உங்கள் அப்பாயின்ட்மென்ட் ரத்து செய்யப்பட்டது. புதிய நேரம் பதிவு செய்ய /book பக்கத்தைப் பார்க்கவும்.",
        }

    return {
        "status": "ignored",
        "reply_ta": "தயவுசெய்து நோயாளி விவரங்களை குரல் பதிவாக அனுப்பவும்.",
    }


def format_tamil_reminder_message(
    patient_name: str,
    treatment_type: str,
    completed_sittings: int,
    total_sittings: int,
    appt_time_iso: str,
    reminder_type: str,
) -> str:
    """Format a natural Tamil WhatsApp reminder for multi-sitting dental treatments."""
    try:
        dt = datetime.fromisoformat(appt_time_iso)
        time_str = dt.strftime("%d %b, %I:%M %p")
    except Exception:
        time_str = appt_time_iso

    next_sitting = min(completed_sittings + 1, total_sittings)
    sitting_info = f" (Sitting {next_sitting}/{total_sittings})" if total_sittings > 1 else ""

    if reminder_type == "6_month_recall":
        return (
            f"🦷 வணக்கம் {patient_name}! உங்கள் {treatment_type} பரிசோதனை செய்து 6 மாதங்கள் ஆகிறது. "
            f"வழக்கமான பல் பரிசோதனைக்கு நேரம் ஒதுக்க வேண்டுமா?"
        )
    if reminder_type == "2h_before":
        return (
            f"⏰ வணக்கம் {patient_name}! இன்னும் 2 மணி நேரத்தில் ({time_str}) உங்கள் {treatment_type}"
            f"{sitting_info} சிகிச்சைக்கான நேரம் உள்ளது. தவறாமல் வரவும்!"
        )
    return (
        f"📅 வணக்கம் {patient_name}! {time_str}-க்கு உங்கள் {treatment_type}"
        f"{sitting_info} சிகிச்சைக்கான நினைவூட்டல். நீங்கள் வர முடியுமா?"
    )


async def process_due_follow_up_reminders(force_all_pending: bool = False) -> dict:
    """Fetch all due pending reminders and send Tamil WhatsApp messages with Confirm/Reschedule buttons."""
    due = fetch_due_follow_up_reminders(force_all_pending=force_all_pending)
    sent_count = 0
    failed_count = 0
    results = []

    for rem in due:
        rem_id = rem["id"]
        patient = rem.get("patients") or {}
        plan = rem.get("treatment_plans") or {}
        appt = rem.get("appointments") or {}

        phone = (patient.get("phone") or "").replace("+", "").strip()
        msg_ta = format_tamil_reminder_message(
            patient_name=patient.get("full_name", "நோயாளி"),
            treatment_type=plan.get("treatment_type", "Dental Checkup"),
            completed_sittings=int(plan.get("completed_sittings") or 0),
            total_sittings=int(plan.get("total_sittings") or 1),
            appt_time_iso=appt.get("scheduled_start") or rem["scheduled_for"],
            reminder_type=rem["reminder_type"],
        )

        if not phone:
            update_follow_up_reminder_status(rem_id, "failed", msg_ta)
            failed_count += 1
            continue

        try:
            if settings.whatsapp_access_token and settings.whatsapp_phone_number_id:
                await send_whatsapp_reply(
                    phone_number_id=settings.whatsapp_phone_number_id,
                    to_phone=phone,
                    body_text=msg_ta,
                    buttons=[
                        {"id": f"reminder_confirm:{rem_id}", "title": "✅ வருகிறேன் / Yes"},
                        {"id": f"reminder_reschedule:{rem_id}", "title": "🕒 நேரம் மாற்று"},
                    ],
                )
            update_follow_up_reminder_status(rem_id, "sent", msg_ta)
            sent_count += 1
            results.append({"id": rem_id, "patient": patient.get("full_name"), "message_ta": msg_ta})
        except Exception:
            update_follow_up_reminder_status(rem_id, "failed", msg_ta)
            failed_count += 1

    return {
        "processed": len(due),
        "sent": sent_count,
        "failed": failed_count,
        "details": results,
    }


async def notify_lab_order_received(order: dict) -> bool:
    """Send Tamil WhatsApp notification with 'Book Fitting' button when a lab order is received."""
    patient = order.get("patients") or {}
    phone = (patient.get("phone") or "").replace("+", "").strip()
    if not phone or not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        return False

    patient_name = patient.get("full_name", "நோயாளி")
    item_type = order.get("item_type", "Crown/Denture")
    msg_ta = (
        f"🦷 வணக்கம் {patient_name}! உங்கள் {item_type} லேபில் இருந்து மருத்துவமனைக்கு வந்துவிட்டது. "
        f"பொருத்துவதற்கு (Fitting) நேரம் ஒதுக்க கீழே உள்ள பட்டனை அழுத்தவும்."
    )
    await send_whatsapp_reply(
        phone_number_id=settings.whatsapp_phone_number_id,
        to_phone=phone,
        body_text=msg_ta,
        buttons=[{"id": f"book_fitting:{order['id']}", "title": "📅 Book Fitting"}],
    )
    return True


async def ping_lab_for_order(order_id: str) -> dict:
    """Send an automated WhatsApp status check to the dental lab with Ready / +2 Days buttons."""
    order = get_lab_order_by_id(order_id)
    lab_info = order.get("dental_labs") or {}
    raw_phone = order.get("lab_whatsapp") or lab_info.get("whatsapp_number") or ""
    digits = "".join(c for c in raw_phone if c.isdigit())
    if len(digits) == 10:
        digits = f"91{digits}"

    if not digits:
        raise ValueError("No WhatsApp number found for this dental lab.")

    patient = order.get("patients") or {}
    msg = (
        f"🧪 *Dental Hospital Lab Status Check*\n"
        f"Patient: {patient.get('full_name', 'Patient')}\n"
        f"Item: {order.get('item_type')}\n"
        f"Sent Date: {order.get('sent_date')}\n"
        f"Is this ready for pickup? (தயாராகிவிட்டதா?)"
    )

    sent = False
    if settings.whatsapp_access_token and settings.whatsapp_phone_number_id:
        await send_whatsapp_reply(
            phone_number_id=settings.whatsapp_phone_number_id,
            to_phone=digits,
            body_text=msg,
            buttons=[
                {"id": f"lab_ready:{order_id}", "title": "✅ Ready"},
                {"id": f"lab_delayed:{order_id}", "title": "⏳ +2 Days"},
            ],
        )
        sent = True

    return {"sent": sent, "lab_phone": digits, "message": msg}


async def send_public_booking_confirmation(
    phone_e164: str,
    patient_name: str,
    start_iso: str,
    appointment_id: str,
) -> bool:
    """Send instant Tamil/English WhatsApp confirmation with Cancel button after public self-booking."""
    digits = "".join(c for c in phone_e164 if c.isdigit())
    if not digits or not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        return False

    dt = datetime.fromisoformat(start_iso)
    when_str = dt.strftime("%d %b %Y, %I:%M %p")
    msg = (
        f"✅ வணக்கம் {patient_name}! உங்கள் பல் மருத்துவமனை அப்பாயின்ட்மென்ட் உறுதி செய்யப்பட்டது.\n"
        f"📅 நேரம்: {when_str}\n"
        f"🏥 Dental Hospital — தயவுசெய்து 10 நிமிடம் முன்னதாக வரவும்."
    )
    await send_whatsapp_reply(
        phone_number_id=settings.whatsapp_phone_number_id,
        to_phone=digits,
        body_text=msg,
        buttons=[{"id": f"cancel_self_book:{appointment_id}", "title": "❌ Cancel"}],
    )
    return True


async def send_doctor_morning_digest() -> dict:
    """Build the doctor's morning Tamil digest and send it via WhatsApp if configured."""
    dash = get_doctor_dashboard_data()
    digest_ta = dash["morning_digest_ta"]
    sent = False
    if settings.whatsapp_access_token and settings.whatsapp_phone_number_id and settings.doctor_whatsapp_phone:
        await send_whatsapp_reply(
            phone_number_id=settings.whatsapp_phone_number_id,
            to_phone=settings.doctor_whatsapp_phone,
            body_text=digest_ta,
        )
        sent = True
    return {
        "sent": sent,
        "doctor_phone": settings.doctor_whatsapp_phone or None,
        "digest_ta": digest_ta,
    }
