from datetime import datetime
from typing import Optional
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel

from app.auth import CurrentStaff, require_doctor_role, verify_staff_token
from app.config import settings
from app.schemas import (
    AdjustStockRequest,
    ConfirmIntakeRequest,
    ConfirmIntakeResponse,
    CreateBlockedSlotRequest,
    CreateDentalLabRequest,
    CreateExpenseRequest,
    CreateFollowUpPlanRequest,
    CreateLabOrderRequest,
    CreateMedicineRequest,
    CreateSupplierRequest,
    DrugSafetyCheckRequest,
    IntakePipelineResult,
    LinkSupplierRequest,
    PublicBookRequest,
    RecordPatientTreatmentRequest,
    SafetyAlert,
    SaveClinicalVisitRequest,
    UpdateAppointmentStatusRequest,
    UpdateLabOrderStatusRequest,
    WhatsAppButtonSimulateRequest,
    WhatsAppSimulateRequest,
)
from app.services.extractor_gemini import (
    extract_intake_from_transcript,
    extract_whatsapp_intent,
)
from app.services.intake_pipeline import run_intake_pipeline
from app.services.stt_sarvam import transcribe_audio_sarvam
from app.services.whatsapp_service import (
    dispatch_whatsapp_intent,
    download_whatsapp_media,
    handle_whatsapp_button_reply,
    notify_lab_order_received,
    ping_lab_for_order,
    process_due_follow_up_reminders,
    send_doctor_morning_digest,
    send_public_booking_confirmation,
    send_whatsapp_reply,
    send_whatsapp_typing_indicator,
)
from app.services.finance_service import build_cashflow_pdf_bytes
from app.services.supabase_repo import (
    SlotConflictError,
    add_medicine_item,
    adjust_medicine_stock,
    book_public_appointment,
    check_doctor_slot_conflict,
    check_patient_drug_safety,
    confirm_intake_and_book,
    create_blocked_slot,
    create_clinic_expense,
    create_demo_appointment,
    create_dental_lab,
    create_lab_order,
    create_supplier,
    create_treatment_plan_with_reminders,
    delete_clinic_expense,
    get_available_slots_for_date,
    get_doctor_dashboard_data,
    get_finance_summary,
    get_patient_profile,
    get_supabase_client,
    is_staff_phone,
    link_medicine_supplier,
    list_appointments,
    list_blocked_slots,
    list_clinic_hours,
    list_dental_labs,
    list_lab_orders,
    list_medicine_inventory,
    list_patients_directory,
    list_suppliers,
    list_treatment_protocols,
    list_treatment_plans_and_reminders,
    load_safety_rules,
    log_voice_intake,
    record_patient_treatment,
    remove_appointment_from_queue,
    save_clinical_visit_and_billing,
    update_appointment_status,
    update_lab_order_status,
    update_restock_notification_status,
)

app = FastAPI(
    title="Dental Hospital AI - Voice Intake API",
    version="0.2.0",
    description="Tamil/Tanglish WhatsApp voice-to-JSON intake, deterministic safety engine, and Supabase booking.",
)

_raw_origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
_exact_origins = [o for o in _raw_origins if "*" not in o]
_has_vercel_wildcard = any("*.vercel.app" in o for o in _raw_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_exact_origins,
    allow_origin_regex=r"https://.*\.vercel\.app" if _has_vercel_wildcard else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TranscriptRequest(BaseModel):
    transcript: str
    nurse_phone: str = "+910000000000"
    doctor_id: Optional[str] = None
    language_code: str = "ta-IN"


@app.get("/health")
def health_check() -> dict[str, str | bool]:
    return {
        "status": "ok",
        "timezone": settings.clinic_timezone,
        "supabase_connected": get_supabase_client() is not None,
    }


@app.post("/api/v1/intake/voice", response_model=IntakePipelineResult)
async def intake_voice_note(
    audio: UploadFile = File(...),
    nurse_phone: str = Form(...),
    doctor_id: Optional[str] = Form(None),
    language_code: str = Form("ta-IN"),
) -> IntakePipelineResult:
    """Accept a Tamil/Tanglish voice note, transcribe via Sarvam AI, extract JSON via Gemini, and log to Supabase."""
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio file.")

    stt_result = await transcribe_audio_sarvam(
        audio_bytes=audio_bytes,
        filename=audio.filename or "voice_note.ogg",
        content_type=audio.content_type or "audio/ogg",
        language_code=language_code,
    )

    async def slot_checker(dt_iso: str) -> bool:
        return check_doctor_slot_conflict(doctor_id, dt_iso) if doctor_id else False

    result = await run_intake_pipeline(
        transcript=stt_result.transcript,
        detected_language=stt_result.language_code,
        extractor_fn=extract_intake_from_transcript,
        slot_conflict_checker=slot_checker,
        safety_rules=load_safety_rules(),
    )
    result.intake_log_id = log_voice_intake(nurse_phone, result, stt_provider="sarvam")
    return result


@app.post("/api/v1/intake/transcript", response_model=IntakePipelineResult)
async def intake_transcript(payload: TranscriptRequest) -> IntakePipelineResult:
    """Test Gemini extraction + clinical safety engine + Supabase logging from a Tamil/Tanglish transcript."""
    if not payload.transcript.strip():
        raise HTTPException(status_code=400, detail="Transcript cannot be empty.")

    async def slot_checker(dt_iso: str) -> bool:
        return check_doctor_slot_conflict(payload.doctor_id, dt_iso) if payload.doctor_id else False

    try:
        rules = load_safety_rules()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Supabase safety rules lookup failed: {exc}") from exc

    try:
        result = await run_intake_pipeline(
            transcript=payload.transcript,
            detected_language=payload.language_code,
            extractor_fn=extract_intake_from_transcript,
            slot_conflict_checker=slot_checker,
            safety_rules=rules,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini extraction failed: {exc}") from exc

    try:
        result.intake_log_id = log_voice_intake(payload.nurse_phone, result, stt_provider="text_test")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Supabase voice_intake_logs insert failed: {exc}") from exc

    return result


@app.post("/api/v1/intake/confirm", response_model=ConfirmIntakeResponse)
def confirm_intake(payload: ConfirmIntakeRequest) -> ConfirmIntakeResponse:
    """Confirm a logged intake (nurse clicked '✅ சரி / Confirm') and book patient + appointment in Supabase."""
    try:
        booking = confirm_intake_and_book(payload.intake_log_id, payload.doctor_id)
        return ConfirmIntakeResponse(**booking)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/appointments")
def get_appointments(date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$")) -> dict:
    """List appointments (optionally filtered by YYYY-MM-DD) and blocked slots for that day."""
    return {
        "appointments": list_appointments(date_str=date),
        "blocked_slots": list_blocked_slots(date_str=date),
    }


@app.post("/api/v1/appointments/demo")
def seed_demo_appointment() -> dict:
    """Create a sample patient + scheduled appointment for live Front-Desk demo."""
    try:
        appt = create_demo_appointment()
        return {"appointment": appt}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/auth/me")
def get_current_staff_me(staff: CurrentStaff = Depends(verify_staff_token)) -> dict:
    """Return the authenticated staff member's id, full_name, and role."""
    return staff.model_dump()


@app.get("/api/v1/doctor/dashboard")
def doctor_dashboard(staff: CurrentStaff = Depends(verify_staff_token)) -> dict:
    """Return daily appointment plan, revenue breakdown (for doctor/admin), and morning WhatsApp digest."""
    data = get_doctor_dashboard_data()
    if staff.role not in ("doctor", "admin"):
        data["revenue"] = None
        data["today_collection"] = None
        data["month_collection"] = None
        data["sales_breakdown"] = None
        data["morning_digest_ta"] = None
    return data


@app.post("/api/v1/doctor/safety-check", response_model=list[SafetyAlert])
def doctor_safety_check(payload: DrugSafetyCheckRequest) -> list[SafetyAlert]:
    """Deterministic drug-allergy/condition check before prescribing."""
    return check_patient_drug_safety(payload.patient_id, payload.drug_name)


@app.post("/api/v1/doctor/visits")
def doctor_save_visit(payload: SaveClinicalVisitRequest) -> dict:
    """Save diagnosis, procedures, safety-checked prescriptions, and billing invoice."""
    try:
        return save_clinical_visit_and_billing(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/inventory")
def get_inventory() -> dict:
    """List medicine stock and active low-stock supplier restock notifications."""
    return list_medicine_inventory()


@app.post("/api/v1/inventory")
def create_inventory_item(payload: CreateMedicineRequest) -> dict:
    """Add a new medicine to the stock list."""
    try:
        return {"medicine": add_medicine_item(payload)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/v1/inventory/{medicine_id}/adjust")
def patch_inventory_stock(medicine_id: str, payload: AdjustStockRequest) -> dict:
    """Restock (+delta) or dispense (-delta) medicine and sync low-stock notifications."""
    try:
        return {"medicine": adjust_medicine_stock(medicine_id, payload.delta, payload.reorder_level)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/inventory/notifications/{notification_id}/order")
def mark_restock_ordered(notification_id: str) -> dict:
    """Mark a low-stock notification as ordered from supplier."""
    try:
        return {"notification": update_restock_notification_status(notification_id, "ordered")}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/suppliers")
def get_suppliers() -> dict:
    """List all medicine suppliers."""
    return {"suppliers": list_suppliers()}


@app.post("/api/v1/suppliers")
def add_supplier(payload: CreateSupplierRequest) -> dict:
    """Add a new medicine supplier."""
    try:
        return {"supplier": create_supplier(payload)}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.patch("/api/v1/inventory/{medicine_id}/supplier")
def assign_medicine_supplier(medicine_id: str, payload: LinkSupplierRequest) -> dict:
    """Link a supplier to a medicine item."""
    try:
        return {"medicine": link_medicine_supplier(medicine_id, payload.supplier_id)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.patch("/api/v1/appointments/{appointment_id}/status")
def patch_appointment_status(
    appointment_id: str,
    payload: UpdateAppointmentStatusRequest,
) -> dict:
    """Update appointment status from Front-Desk Tablet UI (உள்ளே / வெளியே)."""
    try:
        updated = update_appointment_status(appointment_id, payload.status)
        return {"appointment": updated}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/api/v1/appointments/{appointment_id}")
def delete_appointment(appointment_id: str) -> dict:
    """Remove an appointment card from the Front-Desk queue (marks as cancelled)."""
    try:
        removed = remove_appointment_from_queue(appointment_id)
        return {"removed": True, "appointment": removed}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/webhooks/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: str = Query(..., alias="hub.mode"),
    hub_verify_token: str = Query(..., alias="hub.verify_token"),
    hub_challenge: str = Query(..., alias="hub.challenge"),
):
    """Meta / WhatsApp Business API webhook verification endpoint."""
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Invalid verification token.")


@app.post("/api/v1/whatsapp/simulate")
def simulate_whatsapp_message(payload: WhatsAppSimulateRequest) -> dict:
    """
    Test all WhatsApp intents (patient booking, payment received, medicine stock received/given,
    and doctor appointments/sales summary) directly without needing a live Meta webhook.
    """
    try:
        return dispatch_whatsapp_intent(
            transcript=payload.transcript,
            sender_phone=payload.sender_phone,
            intent_extractor=extract_whatsapp_intent,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"WhatsApp dispatch failed: {exc}") from exc


@app.post("/api/v1/whatsapp/button")
def simulate_whatsapp_button(payload: WhatsAppButtonSimulateRequest) -> dict:
    """Test nurse tapping '✅ சரி / Confirm' or '✏️ திருத்து / Edit' on WhatsApp."""
    try:
        return handle_whatsapp_button_reply(payload.button_id, payload.sender_phone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/doctor/send-morning-digest")
async def trigger_morning_digest() -> dict:
    """Send (or preview) the Doctor's 8:00 AM IST Morning WhatsApp Digest."""
    return await send_doctor_morning_digest()


@app.get("/api/v1/follow-ups")
def get_follow_ups() -> dict:
    """List active multi-sitting treatment plans and scheduled follow-up reminders."""
    return list_treatment_plans_and_reminders()


@app.post("/api/v1/follow-ups")
def create_follow_up(payload: CreateFollowUpPlanRequest) -> dict:
    """Create a multi-sitting treatment plan and schedule Tamil WhatsApp reminders."""
    try:
        return create_treatment_plan_with_reminders(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/reminders/run-due")
async def run_due_reminders(
    force: bool = Query(False),
    x_cron_secret: Optional[str] = Header(None, alias="X-Cron-Secret"),
) -> dict:
    """Cron endpoint (run every 15 mins) to send due Tamil WhatsApp follow-up reminders."""
    if settings.cron_secret and x_cron_secret != settings.cron_secret:
        raise HTTPException(status_code=401, detail="Invalid X-Cron-Secret header.")
    return await process_due_follow_up_reminders(force_all_pending=force)


@app.get("/api/v1/treatment-protocols")
def get_treatment_protocols() -> dict:
    """List standard dental treatment protocols and default sitting intervals."""
    return {"protocols": list_treatment_protocols()}


@app.get("/api/v1/patients")
def get_patients(search: Optional[str] = Query(None)) -> dict:
    """Searchable Patients Directory with allergies, conditions, and active treatment plans."""
    return {"patients": list_patients_directory(search)}


@app.get("/api/v1/patients/{patient_id}")
def get_patient_detail(patient_id: str) -> dict:
    """Full patient profile: personal details, medical history, visits, treatments, and reminders."""
    try:
        return get_patient_profile(patient_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/v1/patients/{patient_id}/treatments")
async def add_patient_treatment(
    patient_id: str,
    payload: RecordPatientTreatmentRequest,
) -> dict:
    """
    Record a treatment for a patient, auto-schedule the next sitting based on treatment_protocols,
    and optionally send the Tamil WhatsApp follow-up notification immediately.
    """
    try:
        res = record_patient_treatment(patient_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    whatsapp_sent = False
    if payload.send_whatsapp_now and settings.whatsapp_access_token and settings.whatsapp_phone_number_id:
        phone = (res["patient"].get("phone") or "").replace("+", "").strip()
        if phone:
            rem_id = res["reminder"]["id"] if res.get("reminder") else ""
            buttons = (
                [
                    {"id": f"reminder_confirm:{rem_id}", "title": "✅ நேரம் ஒதுக்கு / Book"},
                    {"id": f"reminder_reschedule:{rem_id}", "title": "🕒 வேறு நாள்"},
                ]
                if rem_id
                else None
            )
            await send_whatsapp_reply(
                phone_number_id=settings.whatsapp_phone_number_id,
                to_phone=phone,
                body_text=res["message_ta"],
                buttons=buttons,
            )
            whatsapp_sent = True

    res["whatsapp_sent"] = whatsapp_sent
    return res


@app.get("/api/v1/lab-orders")
def get_lab_orders() -> dict:
    """List all dental lab orders."""
    return {"lab_orders": list_lab_orders()}


@app.post("/api/v1/lab-orders")
def add_lab_order(payload: CreateLabOrderRequest) -> dict:
    """Create a new dental lab order."""
    try:
        return {"lab_order": create_lab_order(payload)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/v1/lab-orders/{order_id}/status")
async def patch_lab_order_status(
    order_id: str,
    payload: UpdateLabOrderStatusRequest,
) -> dict:
    """Update lab order status; when 'received', notify patient on WhatsApp with Book Fitting button."""
    try:
        order = update_lab_order_status(order_id, payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    whatsapp_sent = False
    if payload.status == "received":
        whatsapp_sent = await notify_lab_order_received(order)

    return {"lab_order": order, "whatsapp_sent": whatsapp_sent}


@app.get("/api/v1/dental-labs")
def get_dental_labs() -> dict:
    """List saved dental labs."""
    return {"labs": list_dental_labs()}


@app.post("/api/v1/dental-labs")
def add_dental_lab(payload: CreateDentalLabRequest) -> dict:
    """Save a new dental lab with its WhatsApp number."""
    try:
        return {"lab": create_dental_lab(payload)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/lab-orders/{order_id}/ping-lab")
async def ping_dental_lab(order_id: str) -> dict:
    """Send automated WhatsApp status check with Ready / +2 Days buttons to the lab."""
    try:
        return await ping_lab_for_order(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/public/available-slots")
def public_available_slots(date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$")) -> dict:
    """Public endpoint returning real-time available appointment slots for YYYY-MM-DD."""
    try:
        slots = get_available_slots_for_date(date)
        return {"date": date, "slots": slots}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/public/book")
async def public_book(payload: PublicBookRequest) -> dict:
    """Public patient self-booking endpoint with GIST 409 conflict handling & WhatsApp confirmation."""
    try:
        booked = book_public_appointment(payload)
    except SlotConflictError as exc:
        date_part = payload.start_iso[:10]
        refreshed = get_available_slots_for_date(date_part)
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc), "refreshed_slots": refreshed},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    whatsapp_sent = await send_public_booking_confirmation(
        phone_e164=booked["phone_e164"],
        patient_name=payload.patient_name,
        start_iso=payload.start_iso,
        appointment_id=booked["appointment"]["id"],
    )
    return {**booked, "whatsapp_sent": whatsapp_sent}


@app.get("/api/v1/clinic/hours")
def get_clinic_hours(_staff=Depends(verify_staff_token)) -> dict:
    """Return clinic_hours configuration."""
    return {"hours": list_clinic_hours()}


@app.post("/api/v1/clinic/blocked-slots")
def add_blocked_slot(
    payload: CreateBlockedSlotRequest,
    _staff=Depends(verify_staff_token),
) -> dict:
    """Block a time range (doctor leave / emergency / holiday)."""
    try:
        return {"blocked_slot": create_blocked_slot(payload)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/finance/summary")
def finance_summary(
    start_date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    end_date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    _staff: CurrentStaff = Depends(require_doctor_role),
) -> dict:
    """Return IST-aligned Today's Collection, Monthly Cash Flow, and range-filtered income/expenses."""
    return get_finance_summary(start_date, end_date)


@app.post("/api/v1/finance/expenses")
def add_clinic_expense(
    payload: CreateExpenseRequest,
    _staff: CurrentStaff = Depends(require_doctor_role),
) -> dict:
    """Record a clinic expense."""
    try:
        return {"expense": create_clinic_expense(payload)}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/v1/finance/expenses/{expense_id}")
def remove_clinic_expense(
    expense_id: str,
    _staff: CurrentStaff = Depends(require_doctor_role),
) -> dict:
    """Delete a clinic expense."""
    try:
        delete_clinic_expense(expense_id)
        return {"deleted": True}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/finance/statement/pdf")
def download_cashflow_pdf(
    start_date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    end_date: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    _staff: CurrentStaff = Depends(require_doctor_role),
) -> Response:
    """Generate and stream a printable Clinic Cash Flow & Tax Statement PDF."""
    summary = get_finance_summary(start_date, end_date)
    s_d = datetime.strptime(summary["range"]["start_date"], "%Y-%m-%d").date()
    e_d = datetime.strptime(summary["range"]["end_date"], "%Y-%m-%d").date()
    pdf_bytes = build_cashflow_pdf_bytes(summary, s_d, e_d)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="clinic-cashflow-statement.pdf"'},
    )


@app.post("/api/v1/webhooks/whatsapp")
async def receive_whatsapp_webhook(request: Request) -> dict[str, str]:
    """Receive live WhatsApp Cloud API voice notes, text messages, and button replies."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")
    print(f"[WhatsApp Webhook Received] {body}")
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for st in value.get("statuses", []):
                if st.get("status") == "failed":
                    for err in st.get("errors", []):
                        if err.get("code") == 131047:
                            print(
                                f"[WhatsApp Warning] 24h window closed for {st.get('recipient_id')} — use wa.me link or approved template"
                            )
            phone_number_id = value.get("metadata", {}).get("phone_number_id", "")
            for msg in value.get("messages", []):
                sender = msg.get("from", "")
                msg_id = msg.get("id", "")
                msg_type = msg.get("type")

                if phone_number_id and msg_id:
                    await send_whatsapp_typing_indicator(phone_number_id, msg_id)

                if msg_type == "interactive":
                    btn_id = msg.get("interactive", {}).get("button_reply", {}).get("id", "")
                    if btn_id:
                        btn_res = handle_whatsapp_button_reply(btn_id, sender)
                        if btn_res.get("notify_order"):
                            await notify_lab_order_received(btn_res["notify_order"])
                        if phone_number_id:
                            await send_whatsapp_reply(
                                phone_number_id=phone_number_id,
                                to_phone=sender,
                                body_text=btn_res["reply_ta"],
                            )
                    continue

                transcript = ""
                if msg_type == "text":
                    transcript = msg.get("text", {}).get("body", "")
                elif msg_type == "audio":
                    media_id = msg.get("audio", {}).get("id")
                    if media_id:
                        try:
                            audio_bytes = await download_whatsapp_media(media_id)
                            stt = await transcribe_audio_sarvam(audio_bytes)
                            transcript = stt.transcript
                            print(f"[WhatsApp Audio] bytes={len(audio_bytes)} transcript={transcript!r}")
                        except Exception as exc:
                            print(f"[WhatsApp Audio Error] {exc}")
                            if phone_number_id:
                                await send_whatsapp_reply(
                                    phone_number_id=phone_number_id,
                                    to_phone=sender,
                                    body_text="⚠️ குரல் பதிவைப் புரிந்துகொள்ள முடியவில்லை. தயவுசெய்து மீண்டும் முயற்சிக்கவும்.",
                                )
                            continue

                if transcript.strip():
                    try:
                        res = dispatch_whatsapp_intent(
                            transcript=transcript,
                            sender_phone=sender,
                            intent_extractor=extract_whatsapp_intent,
                        )
                        reply_text = res["reply_ta"]
                        reply_buttons = res.get("buttons")
                    except Exception as exc:
                        print(f"[WhatsApp Dispatch Error] {exc}")
                        reply_text = "⚠️ தகவலைப் பதிவு செய்வதில் பிழை ஏற்பட்டது. தயவுசெய்து மீண்டும் முயற்சிக்கவும்."
                        reply_buttons = None

                    if phone_number_id:
                        await send_whatsapp_reply(
                            phone_number_id=phone_number_id,
                            to_phone=sender,
                            body_text=reply_text,
                            buttons=reply_buttons,
                        )
    return {"status": "ok"}
