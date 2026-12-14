import threading
from datetime import datetime, timedelta
from typing import Optional
from supabase import Client, create_client

from app.config import settings
from app.schemas import (
    CreateBlockedSlotRequest,
    CreateDentalLabRequest,
    CreateExpenseRequest,
    CreateFollowUpPlanRequest,
    CreateLabOrderRequest,
    CreateMedicineRequest,
    CreateSupplierRequest,
    IntakePipelineResult,
    PublicBookRequest,
    RecordPatientTreatmentRequest,
    SafetyAlert,
    SaveClinicalVisitRequest,
)
from app.services.availability import IST_TZ, generate_slots_for_date
from app.services.finance_service import compute_finance_summary
from app.services.safety_engine import DEFAULT_SAFETY_RULES, check_clinical_safety


_thread_local = threading.local()


def get_supabase_client() -> Optional[Client]:
    """Return a thread-local Supabase client when credentials are configured, else None."""
    if not settings.supabase_url or not settings.supabase_service_role_key:
        return None
    if "your-project" in settings.supabase_url or "your_service_role_key" in settings.supabase_service_role_key:
        return None
    client = getattr(_thread_local, "supabase_client", None)
    if client is None:
        client = create_client(settings.supabase_url, settings.supabase_service_role_key)
        _thread_local.supabase_client = client
    return client


def load_safety_rules() -> list[dict]:
    """Load deterministic drug safety rules from Supabase, falling back to built-in rules."""
    client = get_supabase_client()
    if client is None:
        return DEFAULT_SAFETY_RULES

    resp = client.table("drug_safety_rules").select(
        "drug_name, conflict_type, conflict_target, severity, alert_message_en, alert_message_ta, safe_alternative"
    ).execute()
    return resp.data or DEFAULT_SAFETY_RULES


def check_doctor_slot_conflict(
    doctor_id: str,
    scheduled_start_iso: str,
    duration_minutes: int | None = None,
) -> bool:
    """Return True if the doctor already has an active overlapping appointment."""
    client = get_supabase_client()
    if client is None or not doctor_id:
        return False

    slot_mins = duration_minutes or settings.default_slot_minutes
    start_dt = datetime.fromisoformat(scheduled_start_iso)
    end_dt = start_dt + timedelta(minutes=slot_mins)

    resp = (
        client.table("appointments")
        .select("id")
        .eq("doctor_id", doctor_id)
        .not_.in_("status", ["cancelled", "no_show", "checked_out"])
        .lt("scheduled_start", end_dt.isoformat())
        .gt("scheduled_end", start_dt.isoformat())
        .limit(1)
        .execute()
    )
    return bool(resp.data)


def find_next_available_slot(doctor_id: str, requested_start_iso: str) -> str:
    """Suggest the next free slot starting 1 hour after the requested time."""
    start_dt = datetime.fromisoformat(requested_start_iso)
    for hours_ahead in range(1, 9):
        candidate = start_dt + timedelta(hours=hours_ahead)
        if not check_doctor_slot_conflict(doctor_id, candidate.isoformat()):
            return candidate.isoformat()
    return (start_dt + timedelta(hours=1)).isoformat()


def update_intake_log_slot(intake_log_id: str, new_datetime_iso: str) -> dict:
    """Update the appointment_datetime inside a pending voice_intake_logs row."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    row = (
        client.table("voice_intake_logs")
        .select("*")
        .eq("id", intake_log_id)
        .single()
        .execute()
    ).data
    if not row:
        raise ValueError(f"Intake log '{intake_log_id}' not found.")
    extracted = dict(row["extracted_json"])
    extracted["appointment_datetime"] = new_datetime_iso
    client.table("voice_intake_logs").update(
        {"extracted_json": extracted, "slot_conflict": False}
    ).eq("id", intake_log_id).execute()
    return extracted


def log_voice_intake(
    nurse_phone: str,
    result: IntakePipelineResult,
    stt_provider: str = "sarvam",
) -> Optional[str]:
    """Persist an intake attempt into `voice_intake_logs` and return its UUID."""
    client = get_supabase_client()
    if client is None:
        return None

    status = "pending_clarification" if result.requires_clarification else "pending_confirmation"
    row = {
        "nurse_phone": nurse_phone,
        "stt_provider": stt_provider,
        "raw_transcript": result.raw_transcript,
        "detected_language": result.detected_language,
        "extracted_json": result.extraction.model_dump(),
        "missing_fields": result.missing_fields,
        "slot_conflict": result.slot_conflict,
        "safety_alerts": [a.model_dump() for a in result.safety_alerts],
        "status": status,
    }
    resp = client.table("voice_intake_logs").insert(row).execute()
    if resp.data:
        return resp.data[0]["id"]
    return None


def get_latest_pending_intake_for_nurse(nurse_phone: str) -> Optional[str]:
    """Return the most recent pending_confirmation intake_log_id for a nurse phone."""
    client = get_supabase_client()
    if client is None:
        return None
    resp = (
        client.table("voice_intake_logs")
        .select("id")
        .eq("nurse_phone", nurse_phone)
        .eq("status", "pending_confirmation")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if resp.data:
        return resp.data[0]["id"]
    return None


def get_latest_pending_clarification_for_nurse(
    nurse_phone: str,
    max_age_minutes: int = 30,
) -> Optional[dict]:
    """Return the most recent editable draft (pending_clarification, rejected, or pending_confirmation) for a nurse phone."""
    client = get_supabase_client()
    if client is None:
        return None
    cutoff = (datetime.now().astimezone() - timedelta(minutes=max_age_minutes)).isoformat()
    resp = (
        client.table("voice_intake_logs")
        .select("*")
        .eq("nurse_phone", nurse_phone)
        .gte("created_at", cutoff)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if resp.data and resp.data[0].get("status") in ("pending_clarification", "rejected", "pending_confirmation"):
        return resp.data[0]
    return None


def update_voice_intake_log(
    intake_log_id: str,
    result: IntakePipelineResult,
) -> None:
    """Update an existing voice_intake_logs row after merging follow-up clarification details."""
    client = get_supabase_client()
    if client is None:
        return
    status = "pending_clarification" if result.requires_clarification else "pending_confirmation"
    client.table("voice_intake_logs").update(
        {
            "raw_transcript": result.raw_transcript,
            "extracted_json": result.extraction.model_dump(),
            "missing_fields": result.missing_fields,
            "slot_conflict": result.slot_conflict,
            "safety_alerts": [a.model_dump() for a in result.safety_alerts],
            "status": status,
        }
    ).eq("id", intake_log_id).execute()


def reject_intake_log(intake_log_id: str) -> None:
    """Mark a pending intake log as rejected when nurse chooses Edit/Cancel."""
    client = get_supabase_client()
    if client is None:
        return
    client.table("voice_intake_logs").update({"status": "rejected"}).eq("id", intake_log_id).execute()


def get_default_doctor_id() -> str:
    """Return the first active doctor's UUID (creating a demo doctor if none exists)."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    return _get_or_create_demo_doctor(client)


def get_staff_role_by_phone(phone: str) -> Optional[str]:
    """Look up a staff member's role from staff_profiles by phone number (matching last 10 digits)."""
    client = get_supabase_client()
    if client is None:
        return None
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if not digits:
        return None
    last10 = digits[-10:]
    resp = client.table("staff_profiles").select("role, phone").execute()
    for row in resp.data or []:
        row_digits = "".join(ch for ch in (row.get("phone") or "") if ch.isdigit())
        if row_digits and (row_digits == digits or row_digits[-10:] == last10):
            return row.get("role")
    return None


def confirm_intake_and_book(intake_log_id: str, doctor_id: str) -> dict:
    """
    Confirm a pending voice intake: upsert patient by phone, record allergies/conditions,
    create the appointment, update the intake log, and write a DPDP audit log entry.
    """
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured. Check SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in .env.")

    log_resp = client.table("voice_intake_logs").select("*").eq("id", intake_log_id).single().execute()
    log_row = log_resp.data
    if not log_row:
        raise ValueError(f"Intake log '{intake_log_id}' not found.")

    extracted = log_row["extracted_json"]
    phone = extracted.get("phone")
    name = extracted.get("patient_name")
    scheduled_start = extracted.get("appointment_datetime")

    if not phone or not name or not scheduled_start:
        raise ValueError("Cannot confirm intake: patient_name, phone, and appointment_datetime are required.")

    # Normalize Indian mobile to +91... if 10 digits
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10:
        phone_e164 = f"+91{digits}"
    elif phone.startswith("+"):
        phone_e164 = phone
    else:
        phone_e164 = f"+{digits}"

    # 1. Upsert patient by phone
    patient_resp = (
        client.table("patients")
        .upsert(
            {
                "full_name": name,
                "phone": phone_e164,
                "age": extracted.get("age"),
                "consent_dpdp": True,
            },
            on_conflict="phone",
        )
        .execute()
    )
    patient_id = patient_resp.data[0]["id"]

    # 2. Upsert allergies
    for allergen in extracted.get("allergies", []):
        clean = allergen.strip().lower()
        if clean and clean != "none":
            client.table("patient_allergies").upsert(
                {"patient_id": patient_id, "allergen_name": clean, "severity": "severe"},
                on_conflict="patient_id,allergen_name",
            ).execute()

    # 3. Upsert medical conditions
    for condition in extracted.get("medical_conditions", []):
        clean = condition.strip().lower()
        if clean:
            client.table("patient_conditions").upsert(
                {"patient_id": patient_id, "condition_name": clean, "status": "active"},
                on_conflict="patient_id,condition_name",
            ).execute()

    # 4. Create appointment
    start_dt = datetime.fromisoformat(scheduled_start)
    end_dt = start_dt + timedelta(minutes=settings.default_slot_minutes)
    symptoms = extracted.get("symptoms") or []
    appt_resp = (
        client.table("appointments")
        .insert(
            {
                "patient_id": patient_id,
                "doctor_id": doctor_id,
                "scheduled_start": start_dt.isoformat(),
                "scheduled_end": end_dt.isoformat(),
                "chief_complaint": ", ".join(symptoms) if symptoms else None,
                "status": "scheduled",
                "source": "whatsapp_voice",
            }
        )
        .execute()
    )
    appointment_id = appt_resp.data[0]["id"]

    # 5. Mark intake log as confirmed
    client.table("voice_intake_logs").update(
        {"status": "confirmed", "appointment_id": appointment_id}
    ).eq("id", intake_log_id).execute()

    # 6. DPDP audit log
    client.table("audit_logs").insert(
        {
            "action": "INSERT",
            "table_name": "appointments",
            "record_id": appointment_id,
            "details": {"intake_log_id": intake_log_id, "patient_id": patient_id},
        }
    ).execute()

    return {
        "status": "confirmed",
        "patient_id": patient_id,
        "appointment_id": appointment_id,
        "intake_log_id": intake_log_id,
    }


def list_appointments(date_str: Optional[str] = None) -> list[dict]:
    """Return appointments (excluding cancelled), optionally filtered to a single IST date (YYYY-MM-DD)."""
    client = get_supabase_client()
    if client is None:
        return []

    query = (
        client.table("appointments")
        .select(
            "id, scheduled_start, scheduled_end, chief_complaint, status, "
            "checked_in_at, in_chair_at, checked_out_at, "
            "patients(id, full_name, phone, age, patient_allergies(allergen_name), patient_conditions(condition_name))"
        )
        .neq("status", "cancelled")
    )

    if date_str:
        target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        day_start = datetime.combine(target_date, datetime.min.time(), tzinfo=IST_TZ).isoformat()
        day_end = datetime.combine(target_date, datetime.max.time(), tzinfo=IST_TZ).isoformat()
        query = query.gte("scheduled_start", day_start).lte("scheduled_start", day_end)

    resp = query.order("scheduled_start", desc=False).limit(100).execute()
    return resp.data or []


def list_blocked_slots(date_str: Optional[str] = None) -> list[dict]:
    """Return blocked_slots, optionally filtered to a single IST date (YYYY-MM-DD)."""
    client = get_supabase_client()
    if client is None:
        return []

    query = client.table("blocked_slots").select("*")
    if date_str:
        target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        day_start = datetime.combine(target_date, datetime.min.time(), tzinfo=IST_TZ).isoformat()
        day_end = datetime.combine(target_date, datetime.max.time(), tzinfo=IST_TZ).isoformat()
        query = query.lt("start_time", day_end).gt("end_time", day_start)

    resp = query.order("start_time", desc=False).execute()
    return resp.data or []


def remove_appointment_from_queue(appointment_id: str) -> dict:
    """Soft-remove an appointment from the Front-Desk queue by marking it cancelled."""
    return update_appointment_status(appointment_id, "cancelled")


def update_appointment_status(appointment_id: str, new_status: str) -> dict:
    """Update appointment status (e.g. உள்ளே checked_in / வெளியே checked_out) with timestamps & audit log."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    now_iso = datetime.now().astimezone().isoformat()
    update_fields: dict[str, str] = {"status": new_status, "updated_at": now_iso}
    if new_status == "checked_in":
        update_fields["checked_in_at"] = now_iso
    elif new_status == "in_chair":
        update_fields["in_chair_at"] = now_iso
    elif new_status == "checked_out":
        update_fields["checked_out_at"] = now_iso

    resp = (
        client.table("appointments")
        .update(update_fields)
        .eq("id", appointment_id)
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Appointment '{appointment_id}' not found.")

    client.table("audit_logs").insert(
        {
            "action": "UPDATE",
            "table_name": "appointments",
            "record_id": appointment_id,
            "details": {"new_status": new_status},
        }
    ).execute()

    return resp.data[0]


def _get_or_create_demo_doctor(client: Client) -> str:
    """Return an existing doctor's UUID or create a demo doctor via Supabase Admin Auth."""
    existing = (
        client.table("staff_profiles")
        .select("id")
        .eq("role", "doctor")
        .limit(1)
        .execute()
    )
    if existing.data:
        return existing.data[0]["id"]

    demo_email = "demo.doctor@dentalhospital.local"
    user_id: Optional[str] = None
    users_resp = client.auth.admin.list_users()
    for u in users_resp:
        if getattr(u, "email", None) == demo_email:
            user_id = u.id
            break

    if not user_id:
        created = client.auth.admin.create_user(
            {
                "email": demo_email,
                "password": "DemoDoctor!2026",
                "email_confirm": True,
            }
        )
        user_id = created.user.id

    client.table("staff_profiles").upsert(
        {
            "id": user_id,
            "full_name": "Dr. Karthik (Demo)",
            "role": "doctor",
            "phone": "+919999900001",
            "preferred_language": "ta",
        },
        on_conflict="id",
    ).execute()
    return user_id


def create_demo_appointment() -> dict:
    """Create a realistic sample patient (Ramesh, Diabetes + Penicillin allergy) and scheduled appointment."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    doctor_id = _get_or_create_demo_doctor(client)

    patient_resp = (
        client.table("patients")
        .upsert(
            {
                "full_name": "Ramesh K",
                "phone": "+919876543210",
                "age": 45,
                "gender": "male",
                "consent_dpdp": True,
            },
            on_conflict="phone",
        )
        .execute()
    )
    patient_id = patient_resp.data[0]["id"]

    client.table("patient_allergies").upsert(
        {"patient_id": patient_id, "allergen_name": "penicillin", "severity": "severe"},
        on_conflict="patient_id,allergen_name",
    ).execute()

    client.table("patient_conditions").upsert(
        {"patient_id": patient_id, "condition_name": "diabetes", "status": "active"},
        on_conflict="patient_id,condition_name",
    ).execute()

    # Find next non-overlapping 30-minute slot for this doctor
    base_dt = datetime.now().astimezone().replace(second=0, microsecond=0) + timedelta(minutes=15)
    for step in range(20):
        candidate_start = base_dt + timedelta(minutes=30 * step)
        if not check_doctor_slot_conflict(doctor_id, candidate_start.isoformat()):
            start_dt = candidate_start
            break
    else:
        start_dt = base_dt + timedelta(hours=12)

    end_dt = start_dt + timedelta(minutes=settings.default_slot_minutes)
    appt_resp = (
        client.table("appointments")
        .insert(
            {
                "patient_id": patient_id,
                "doctor_id": doctor_id,
                "scheduled_start": start_dt.isoformat(),
                "scheduled_end": end_dt.isoformat(),
                "chief_complaint": "Toothache (பல் வலி)",
                "status": "scheduled",
                "source": "whatsapp_voice",
            }
        )
        .execute()
    )
    return appt_resp.data[0]


def check_patient_drug_safety(patient_id: str, drug_name: str) -> list[SafetyAlert]:
    """Run deterministic drug safety check against a patient's recorded allergies and conditions."""
    client = get_supabase_client()
    if client is None:
        return []

    allergies_resp = (
        client.table("patient_allergies")
        .select("allergen_name")
        .eq("patient_id", patient_id)
        .execute()
    )
    conditions_resp = (
        client.table("patient_conditions")
        .select("condition_name")
        .eq("patient_id", patient_id)
        .execute()
    )
    allergies = [r["allergen_name"] for r in (allergies_resp.data or [])]
    conditions = [r["condition_name"] for r in (conditions_resp.data or [])]

    return check_clinical_safety(
        prescribed_medicines=[drug_name],
        allergies=allergies,
        medical_conditions=conditions,
        rules=load_safety_rules(),
    )


def save_clinical_visit_and_billing(payload: SaveClinicalVisitRequest) -> dict:
    """Save doctor diagnosis, prescriptions (with safety verification), and invoice billing."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    appt_resp = (
        client.table("appointments")
        .select("id, patient_id, doctor_id")
        .eq("id", payload.appointment_id)
        .single()
        .execute()
    )
    appt = appt_resp.data
    if not appt:
        raise ValueError(f"Appointment '{payload.appointment_id}' not found.")

    patient_id = appt["patient_id"]
    doctor_id = appt["doctor_id"]

    # 1. Upsert clinical visit
    visit_resp = (
        client.table("clinical_visits")
        .upsert(
            {
                "appointment_id": payload.appointment_id,
                "patient_id": patient_id,
                "doctor_id": doctor_id,
                "diagnosis": payload.diagnosis,
                "procedures_performed": payload.procedures_performed,
                "clinical_notes": payload.clinical_notes,
            },
            on_conflict="appointment_id",
        )
        .execute()
    )
    visit_id = visit_resp.data[0]["id"]

    # 2. Validate & save prescriptions
    for rx in payload.prescriptions:
        alerts = check_patient_drug_safety(patient_id, rx.drug_name)
        has_critical = any(a.severity == "critical" for a in alerts)
        if has_critical and not rx.override_reason:
            raise ValueError(alerts[0].alert_message_en)

        client.table("prescriptions").insert(
            {
                "visit_id": visit_id,
                "patient_id": patient_id,
                "drug_name": rx.drug_name,
                "dosage": rx.dosage,
                "frequency": rx.frequency,
                "duration_days": rx.duration_days,
                "safety_check_passed": len(alerts) == 0,
                "safety_alerts_snapshot": [a.model_dump() for a in alerts],
                "overridden_by_doctor": bool(rx.override_reason),
                "override_reason": rx.override_reason,
            }
        ).execute()

    # 3. Upsert invoice
    if payload.total_amount > 0 and payload.paid_amount >= payload.total_amount:
        inv_status = "paid"
    elif payload.paid_amount > 0:
        inv_status = "partial"
    else:
        inv_status = "pending"

    client.table("invoices").upsert(
        {
            "visit_id": visit_id,
            "patient_id": patient_id,
            "total_amount": payload.total_amount,
            "paid_amount": payload.paid_amount,
            "method": payload.payment_method,
            "status": inv_status,
        },
        on_conflict="visit_id",
    ).execute()

    # 4. Advance appointment status
    next_appt_status = "checked_out" if inv_status == "paid" else "billing"
    update_appointment_status(payload.appointment_id, next_appt_status)

    return {
        "visit_id": visit_id,
        "appointment_status": next_appt_status,
        "invoice_status": inv_status,
    }


def get_doctor_dashboard_data() -> dict:
    """Aggregate appointments, revenue metrics (Cash/UPI/Card), and Morning WhatsApp Digest."""
    client = get_supabase_client()
    if client is None:
        return {
            "appointments": [],
            "revenue": {
                "total_billed": 0,
                "total_collected": 0,
                "pending_balance": 0,
                "by_method": {"cash": 0, "upi": 0, "card": 0},
            },
            "morning_digest_ta": "Supabase is not configured.",
        }

    appts = list_appointments()
    inv_resp = client.table("invoices").select("total_amount, paid_amount, method, status").execute()
    invoices = inv_resp.data or []

    total_billed = sum(float(i.get("total_amount") or 0) for i in invoices)
    total_collected = sum(float(i.get("paid_amount") or 0) for i in invoices)
    pending_balance = max(0.0, total_billed - total_collected)

    by_method = {"cash": 0.0, "upi": 0.0, "card": 0.0}
    for inv in invoices:
        m = inv.get("method")
        if m in by_method:
            by_method[m] += float(inv.get("paid_amount") or 0)

    high_risk_lines = []
    for a in appts:
        p = a.get("patients") or {}
        allergies = [x["allergen_name"] for x in (p.get("patient_allergies") or [])]
        conditions = [x["condition_name"] for x in (p.get("patient_conditions") or [])]
        if allergies or conditions:
            risk = ", ".join(allergies + conditions)
            high_risk_lines.append(f"• {p.get('full_name', 'Patient')}: ⚠️ {risk}")

    digest_lines = [
        f"🌅 *காலை வணக்கம் டாக்டர்! இன்றைய திட்டம் ({len(appts)} நோயாளிகள்):*",
        f"• காத்திருப்போர் / Checked In: {sum(1 for a in appts if a.get('status') == 'checked_in')}",
        f"• மொத்த வசூல்: ₹{total_collected:,.0f} (நிலுவை: ₹{pending_balance:,.0f})",
    ]
    if high_risk_lines:
        digest_lines.append("🚨 *கவனிக்க வேண்டிய நோயாளிகள் (Allergy/Condition):*")
        digest_lines.extend(high_risk_lines[:5])

    return {
        "appointments": appts,
        "revenue": {
            "total_billed": total_billed,
            "total_collected": total_collected,
            "pending_balance": pending_balance,
            "by_method": by_method,
        },
        "morning_digest_ta": "\n".join(digest_lines),
    }


def _sync_low_stock_notification(client: Client, med: dict) -> None:
    """Create or auto-resolve a supplier restock notification based on current_stock vs reorder_level."""
    med_id = med["id"]
    stock = int(med["current_stock"])
    reorder = int(med["reorder_level"])

    open_resp = (
        client.table("restock_notifications")
        .select("id")
        .eq("medicine_id", med_id)
        .in_("status", ["open", "ordered"])
        .execute()
    )
    open_ids = [r["id"] for r in (open_resp.data or [])]

    if stock <= reorder:
        if not open_ids:
            client.table("restock_notifications").insert(
                {
                    "medicine_id": med_id,
                    "supplier_id": med.get("supplier_id"),
                    "current_stock": stock,
                    "reorder_level": reorder,
                    "message_en": (
                        f"LOW STOCK: {med['medicine_name']} ({stock} {med['unit']} left, "
                        f"reorder at {reorder}). Restock from supplier."
                    ),
                    "message_ta": (
                        f"குறைந்த இருப்பு: {med['medicine_name']} ({stock} {med['unit']} மட்டுமே உள்ளது). "
                        f"சப்ளையரிடம் ஆர்டர் செய்யவும்."
                    ),
                    "status": "open",
                }
            ).execute()
    elif open_ids:
        now_iso = datetime.now().astimezone().isoformat()
        client.table("restock_notifications").update(
            {"status": "resolved", "resolved_at": now_iso}
        ).in_("id", open_ids).execute()


def list_medicine_inventory() -> dict:
    """Return all medicines and active low-stock/supplier restock notifications."""
    client = get_supabase_client()
    if client is None:
        return {"medicines": [], "notifications": []}

    meds_resp = (
        client.table("medicine_inventory")
        .select("*, suppliers(id, name, phone)")
        .order("medicine_name", desc=False)
        .execute()
    )
    notif_resp = (
        client.table("restock_notifications")
        .select("*, medicine_inventory(medicine_name, unit, current_stock), suppliers(name, phone)")
        .in_("status", ["open", "ordered"])
        .order("created_at", desc=True)
        .execute()
    )
    return {
        "medicines": meds_resp.data or [],
        "notifications": notif_resp.data or [],
    }


def add_medicine_item(payload: CreateMedicineRequest) -> dict:
    """Add a new medicine to inventory and trigger a low-stock alert if initial stock is low."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    resp = (
        client.table("medicine_inventory")
        .insert(
            {
                "medicine_name": payload.medicine_name.strip(),
                "category": payload.category,
                "unit": payload.unit,
                "current_stock": payload.current_stock,
                "reorder_level": payload.reorder_level,
            }
        )
        .execute()
    )
    med = resp.data[0]
    _sync_low_stock_notification(client, med)
    return med


def adjust_medicine_stock(medicine_id: str, delta: int, reorder_level: int | None = None) -> dict:
    """Adjust stock (+restock / -dispense) and update low-stock supplier notifications."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    existing = (
        client.table("medicine_inventory")
        .select("*")
        .eq("id", medicine_id)
        .single()
        .execute()
    )
    med = existing.data
    if not med:
        raise ValueError(f"Medicine '{medicine_id}' not found.")

    new_stock = max(0, int(med["current_stock"]) + delta)
    now_iso = datetime.now().astimezone().isoformat()
    update_fields: dict = {"current_stock": new_stock, "updated_at": now_iso}
    if delta > 0:
        update_fields["last_restocked_at"] = now_iso
    if reorder_level is not None:
        update_fields["reorder_level"] = reorder_level

    updated = (
        client.table("medicine_inventory")
        .update(update_fields)
        .eq("id", medicine_id)
        .execute()
    )
    med_updated = updated.data[0]
    _sync_low_stock_notification(client, med_updated)
    return med_updated


def update_restock_notification_status(notification_id: str, status: str) -> dict:
    """Mark a restock notification as 'ordered' (supplier notified) or 'resolved'."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    now_iso = datetime.now().astimezone().isoformat()
    fields: dict = {"status": status}
    if status == "resolved":
        fields["resolved_at"] = now_iso

    resp = (
        client.table("restock_notifications")
        .update(fields)
        .eq("id", notification_id)
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Notification '{notification_id}' not found.")
    return resp.data[0]


def adjust_stock_by_name(medicine_name: str, delta: int) -> dict:
    """Find a medicine by partial/case-insensitive name and adjust its stock."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    resp = (
        client.table("medicine_inventory")
        .select("*")
        .ilike("medicine_name", f"%{medicine_name.strip()}%")
        .limit(1)
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Medicine '{medicine_name}' not found in inventory.")

    med = resp.data[0]
    updated = adjust_medicine_stock(med["id"], delta)
    return updated


def record_payment_by_patient(
    patient_name: Optional[str],
    phone: Optional[str],
    amount: float,
    method: str = "cash",
) -> dict:
    """Record a payment received via WhatsApp against the patient's latest appointment/invoice."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    patient_row = None
    if phone:
        digits = "".join(c for c in phone if c.isdigit())
        p_resp = client.table("patients").select("id, full_name").ilike("phone", f"%{digits[-10:]}%").limit(1).execute()
        if p_resp.data:
            patient_row = p_resp.data[0]
    if not patient_row and patient_name:
        p_resp = client.table("patients").select("id, full_name").ilike("full_name", f"%{patient_name.strip()}%").limit(1).execute()
        if p_resp.data:
            patient_row = p_resp.data[0]

    if not patient_row:
        raise ValueError("Patient not found. Please include patient name or phone.")

    patient_id = patient_row["id"]
    appt_resp = (
        client.table("appointments")
        .select("id, doctor_id")
        .eq("patient_id", patient_id)
        .order("scheduled_start", desc=True)
        .limit(1)
        .execute()
    )
    if not appt_resp.data:
        raise ValueError(f"No appointment found for {patient_row['full_name']}.")

    appt = appt_resp.data[0]
    visit_resp = (
        client.table("clinical_visits")
        .upsert(
            {
                "appointment_id": appt["id"],
                "patient_id": patient_id,
                "doctor_id": appt["doctor_id"],
                "diagnosis": "WhatsApp Payment Entry",
            },
            on_conflict="appointment_id",
        )
        .execute()
    )
    visit_id = visit_resp.data[0]["id"]

    inv_resp = (
        client.table("invoices")
        .upsert(
            {
                "visit_id": visit_id,
                "patient_id": patient_id,
                "total_amount": amount,
                "paid_amount": amount,
                "method": method if method in {"cash", "upi", "card", "mixed"} else "cash",
                "status": "paid",
            },
            on_conflict="visit_id",
        )
        .execute()
    )
    return {
        "patient_name": patient_row["full_name"],
        "invoice": inv_resp.data[0],
    }


def list_suppliers() -> list[dict]:
    """Return all saved medicine suppliers."""
    client = get_supabase_client()
    if client is None:
        return []
    resp = client.table("suppliers").select("*").order("name", desc=False).execute()
    return resp.data or []


def create_supplier(payload: CreateSupplierRequest) -> dict:
    """Create a new medicine supplier."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    resp = (
        client.table("suppliers")
        .insert(
            {
                "name": payload.name.strip(),
                "phone": payload.phone,
                "email": payload.email,
                "notes": payload.notes,
            }
        )
        .execute()
    )
    return resp.data[0]


def link_medicine_supplier(medicine_id: str, supplier_id: Optional[str]) -> dict:
    """Assign or clear the preferred supplier for a medicine."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    now_iso = datetime.now().astimezone().isoformat()
    resp = (
        client.table("medicine_inventory")
        .update({"supplier_id": supplier_id, "updated_at": now_iso})
        .eq("id", medicine_id)
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Medicine '{medicine_id}' not found.")

    # Also update any open restock notifications for this medicine
    client.table("restock_notifications").update({"supplier_id": supplier_id}).eq(
        "medicine_id", medicine_id
    ).in_("status", ["open", "ordered"]).execute()

    return resp.data[0]


def create_treatment_plan_with_reminders(payload: CreateFollowUpPlanRequest) -> dict:
    """Create a multi-sitting treatment plan and schedule Tamil WhatsApp follow-up reminders."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    plan_status = "completed" if payload.completed_sittings >= payload.total_sittings else "active"
    plan_resp = (
        client.table("treatment_plans")
        .insert(
            {
                "patient_id": payload.patient_id,
                "treatment_type": payload.treatment_type.strip(),
                "total_sittings": payload.total_sittings,
                "completed_sittings": payload.completed_sittings,
                "status": plan_status,
            }
        )
        .execute()
    )
    plan = plan_resp.data[0]

    # Determine target visit time (either provided next_visit_datetime or appointment's scheduled_start)
    if payload.next_visit_datetime:
        target_dt = datetime.fromisoformat(payload.next_visit_datetime)
    else:
        appt_resp = (
            client.table("appointments")
            .select("scheduled_start")
            .eq("id", payload.appointment_id)
            .single()
            .execute()
        )
        target_dt = datetime.fromisoformat(appt_resp.data["scheduled_start"])

    now_dt = datetime.now().astimezone()
    reminders_to_insert = []
    for r_type in payload.reminder_types:
        if r_type == "24h_before":
            sched = target_dt - timedelta(hours=24)
        elif r_type == "2h_before":
            sched = target_dt - timedelta(hours=2)
        else:  # 6_month_recall
            sched = target_dt + timedelta(days=180)

        # If scheduled time is in the past (e.g. demo/immediate test), schedule for NOW so cron picks it up
        if sched < now_dt:
            sched = now_dt

        reminders_to_insert.append(
            {
                "treatment_plan_id": plan["id"],
                "appointment_id": payload.appointment_id,
                "patient_id": payload.patient_id,
                "scheduled_for": sched.isoformat(),
                "reminder_type": r_type,
                "status": "pending",
            }
        )

    created_reminders = []
    if reminders_to_insert:
        rem_resp = client.table("follow_up_reminders").insert(reminders_to_insert).execute()
        created_reminders = rem_resp.data or []

    return {"treatment_plan": plan, "reminders": created_reminders}


def list_treatment_plans_and_reminders() -> dict:
    """Return active treatment plans and recent/scheduled follow-up reminders."""
    client = get_supabase_client()
    if client is None:
        return {"treatment_plans": [], "reminders": []}

    plans = (
        client.table("treatment_plans")
        .select("*, patients(full_name, phone)")
        .order("created_at", desc=True)
        .limit(30)
        .execute()
    ).data or []

    reminders = (
        client.table("follow_up_reminders")
        .select("*, patients(full_name, phone), treatment_plans(treatment_type, completed_sittings, total_sittings)")
        .order("scheduled_for", desc=False)
        .limit(50)
        .execute()
    ).data or []

    return {"treatment_plans": plans, "reminders": reminders}


def fetch_due_follow_up_reminders(force_all_pending: bool = False) -> list[dict]:
    """Fetch pending follow-up reminders whose scheduled_for <= NOW() (or all pending if forced)."""
    client = get_supabase_client()
    if client is None:
        return []

    query = (
        client.table("follow_up_reminders")
        .select(
            "*, patients(full_name, phone), "
            "appointments(scheduled_start), "
            "treatment_plans(treatment_type, completed_sittings, total_sittings)"
        )
        .eq("status", "pending")
    )
    if not force_all_pending:
        now_iso = datetime.now().astimezone().isoformat()
        query = query.lte("scheduled_for", now_iso)

    resp = query.order("scheduled_for", desc=False).limit(50).execute()
    return resp.data or []


def update_follow_up_reminder_status(
    reminder_id: str,
    status: str,
    message_payload: Optional[str] = None,
) -> dict:
    """Update a follow_up_reminders row status and optionally sent_at / message_payload."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    fields: dict = {"status": status}
    if status == "sent":
        fields["sent_at"] = datetime.now().astimezone().isoformat()
    if message_payload is not None:
        fields["message_payload"] = message_payload

    resp = (
        client.table("follow_up_reminders")
        .update(fields)
        .eq("id", reminder_id)
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Reminder '{reminder_id}' not found.")
    return resp.data[0]


DEFAULT_TREATMENT_PROTOCOLS: list[dict] = [
    {"treatment_name": "Root Canal", "default_sittings": 3, "next_sitting_days": 5, "tamil_label": "ரூட் கனால்", "auto_schedule_next": True},
    {"treatment_name": "Braces Adjustment", "default_sittings": 12, "next_sitting_days": 30, "tamil_label": "பல் கிளிப்", "auto_schedule_next": True},
    {"treatment_name": "Scaling", "default_sittings": 1, "next_sitting_days": 180, "tamil_label": "பல் சுத்தம்", "auto_schedule_next": True},
    {"treatment_name": "Crown Fitting", "default_sittings": 2, "next_sitting_days": 7, "tamil_label": "பல் கிரவுன்", "auto_schedule_next": True},
    {"treatment_name": "Tooth Extraction", "default_sittings": 2, "next_sitting_days": 7, "tamil_label": "பல் எடுத்தல்", "auto_schedule_next": True},
]


def list_treatment_protocols() -> list[dict]:
    """Return standard dental treatment protocols from Supabase with built-in fallback."""
    client = get_supabase_client()
    if client is None:
        return DEFAULT_TREATMENT_PROTOCOLS
    try:
        resp = client.table("treatment_protocols").select("*").order("treatment_name", desc=False).execute()
        return resp.data or DEFAULT_TREATMENT_PROTOCOLS
    except Exception:
        return DEFAULT_TREATMENT_PROTOCOLS


def list_patients_directory(search: Optional[str] = None) -> list[dict]:
    """Return searchable list of all patients with allergies, conditions, active plans, and latest visit."""
    client = get_supabase_client()
    if client is None:
        return []

    query = client.table("patients").select(
        "id, mrn, full_name, phone, age, gender, created_at, "
        "patient_allergies(allergen_name, severity), "
        "patient_conditions(condition_name, status), "
        "treatment_plans(id, treatment_type, completed_sittings, total_sittings, status, next_recommended_date), "
        "appointments(id, scheduled_start, status, chief_complaint)"
    )

    if search and search.strip():
        q = search.strip()
        query = query.or_(f"full_name.ilike.%{q}%,phone.ilike.%{q}%")

    resp = query.order("created_at", desc=True).limit(100).execute()
    return resp.data or []


def get_patient_profile(patient_id: str) -> dict:
    """Return full patient profile: details, allergies, conditions, appointments, treatments, and reminders."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    patient_resp = (
        client.table("patients")
        .select(
            "*, patient_allergies(allergen_name, severity), "
            "patient_conditions(condition_name, status)"
        )
        .eq("id", patient_id)
        .single()
        .execute()
    )
    if not patient_resp.data:
        raise ValueError(f"Patient '{patient_id}' not found.")

    appointments = (
        client.table("appointments")
        .select("*")
        .eq("patient_id", patient_id)
        .order("scheduled_start", desc=True)
        .limit(20)
        .execute()
    ).data or []

    treatment_plans = (
        client.table("treatment_plans")
        .select("*")
        .eq("patient_id", patient_id)
        .order("created_at", desc=True)
        .execute()
    ).data or []

    reminders = (
        client.table("follow_up_reminders")
        .select("*")
        .eq("patient_id", patient_id)
        .order("scheduled_for", desc=True)
        .limit(20)
        .execute()
    ).data or []

    return {
        "patient": patient_resp.data,
        "appointments": appointments,
        "treatment_plans": treatment_plans,
        "reminders": reminders,
    }


def record_patient_treatment(patient_id: str, payload: RecordPatientTreatmentRequest) -> dict:
    """
    Record a treatment for a patient, increment or create their treatment_plan,
    calculate next_recommended_date from treatment_protocols, and schedule a Tamil WhatsApp reminder.
    """
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    patient_resp = client.table("patients").select("id, full_name, phone").eq("id", patient_id).single().execute()
    patient = patient_resp.data
    if not patient:
        raise ValueError(f"Patient '{patient_id}' not found.")

    # Look up protocol defaults
    protocols = {p["treatment_name"].lower(): p for p in list_treatment_protocols()}
    proto = protocols.get(payload.treatment_name.strip().lower(), {})
    total_sittings = payload.total_sittings or int(proto.get("default_sittings", 1))
    next_days = payload.next_sitting_days or int(proto.get("next_sitting_days", 7))
    tamil_label = proto.get("tamil_label") or payload.treatment_name
    auto_schedule = bool(proto.get("auto_schedule_next", True))

    now_dt = datetime.now().astimezone()
    next_dt = now_dt + timedelta(days=next_days)

    # Check if patient already has an active plan for this treatment
    existing_resp = (
        client.table("treatment_plans")
        .select("*")
        .eq("patient_id", patient_id)
        .eq("treatment_type", payload.treatment_name.strip())
        .eq("status", "active")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )

    if existing_resp.data:
        plan = existing_resp.data[0]
        completed = int(plan["completed_sittings"]) + 1
        total = int(plan["total_sittings"])
        new_status = "completed" if completed >= total else "active"
        updated_plan = (
            client.table("treatment_plans")
            .update(
                {
                    "completed_sittings": completed,
                    "status": new_status,
                    "clinical_notes": payload.clinical_notes or plan.get("clinical_notes"),
                    "next_recommended_date": next_dt.isoformat() if new_status == "active" else None,
                    "updated_at": now_dt.isoformat(),
                }
            )
            .eq("id", plan["id"])
            .execute()
        ).data[0]
    else:
        completed = 1
        new_status = "completed" if completed >= total_sittings else "active"
        updated_plan = (
            client.table("treatment_plans")
            .insert(
                {
                    "patient_id": patient_id,
                    "treatment_type": payload.treatment_name.strip(),
                    "total_sittings": total_sittings,
                    "completed_sittings": completed,
                    "status": new_status,
                    "clinical_notes": payload.clinical_notes,
                    "next_recommended_date": next_dt.isoformat() if (new_status == "active" or next_days >= 180) else None,
                }
            )
            .execute()
        ).data[0]

    # Resolve appointment_id (either provided or latest appointment for this patient)
    appt_id = payload.appointment_id
    if not appt_id:
        latest_appt = (
            client.table("appointments")
            .select("id")
            .eq("patient_id", patient_id)
            .order("scheduled_start", desc=True)
            .limit(1)
            .execute()
        )
        if latest_appt.data:
            appt_id = latest_appt.data[0]["id"]

    # Schedule follow-up reminder & prepare Tamil WhatsApp notification
    reminder = None
    should_schedule = auto_schedule and (new_status == "active" or next_days >= 180)
    next_date_str = next_dt.strftime("%d %b %Y")

    if should_schedule:
        r_type = "6_month_recall" if next_days >= 180 else "24h_before"
        sched_for = (next_dt - timedelta(hours=24)) if r_type == "24h_before" else next_dt
        next_sitting_num = min(completed + 1, total_sittings)
        if r_type == "6_month_recall":
            msg_ta = (
                f"🦷 வணக்கம் {patient['full_name']}! உங்கள் {tamil_label} ({payload.treatment_name}) "
                f"சிகிச்சை முடிந்தது. அடுத்த 6 மாதப் பரிசோதனை {next_date_str} அன்று பரிந்துரைக்கப்படுகிறது."
            )
        else:
            msg_ta = (
                f"🦷 வணக்கம் {patient['full_name']}! உங்கள் {tamil_label} ({payload.treatment_name} - "
                f"Sitting {completed}/{total_sittings}) இன்று முடிந்தது. அடுத்த Sitting ({next_sitting_num}/{total_sittings}) "
                f"{next_date_str} ({next_days} நாட்களில்) பரிந்துரைக்கப்படுகிறது. நேரம் ஒதுக்கலாமா?"
            )

        if appt_id:
            rem_resp = (
                client.table("follow_up_reminders")
                .insert(
                    {
                        "treatment_plan_id": updated_plan["id"],
                        "appointment_id": appt_id,
                        "patient_id": patient_id,
                        "scheduled_for": sched_for.isoformat(),
                        "reminder_type": r_type,
                        "status": "pending",
                        "message_payload": msg_ta,
                    }
                )
                .execute()
            )
            reminder = rem_resp.data[0]
    else:
        msg_ta = (
            f"🎉 வணக்கம் {patient['full_name']}! உங்கள் {tamil_label} ({payload.treatment_name}) "
            f"அனைத்து சிகிச்சைகளும் ({completed}/{total_sittings}) வெற்றிகரமாக முடிந்துவிட்டன!"
        )

    return {
        "patient": patient,
        "treatment_plan": updated_plan,
        "reminder": reminder,
        "message_ta": msg_ta,
        "next_recommended_date": next_dt.isoformat() if should_schedule else None,
    }


def list_dental_labs() -> list[dict]:
    """Return all saved dental labs."""
    client = get_supabase_client()
    if client is None:
        return []
    resp = client.table("dental_labs").select("*").order("name", desc=False).execute()
    return resp.data or []


def create_dental_lab(payload: CreateDentalLabRequest) -> dict:
    """Save a new dental lab with its WhatsApp number."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    resp = (
        client.table("dental_labs")
        .insert(
            {
                "name": payload.name.strip(),
                "whatsapp_number": payload.whatsapp_number.strip(),
            }
        )
        .execute()
    )
    return resp.data[0]


def list_lab_orders() -> list[dict]:
    """Return all dental lab orders joined with patient and dental lab details."""
    client = get_supabase_client()
    if client is None:
        return []
    resp = (
        client.table("lab_orders")
        .select("*, patients(id, full_name, phone), dental_labs(id, name, whatsapp_number)")
        .order("expected_date", desc=False)
        .limit(100)
        .execute()
    )
    return resp.data or []


def get_lab_order_by_id(order_id: str) -> dict:
    """Fetch a single lab order with patient and dental lab details."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    resp = (
        client.table("lab_orders")
        .select("*, patients(id, full_name, phone), dental_labs(id, name, whatsapp_number)")
        .eq("id", order_id)
        .single()
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Lab order '{order_id}' not found.")
    return resp.data


def create_lab_order(payload: CreateLabOrderRequest) -> dict:
    """Create a new lab order record."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    row: dict = {
        "patient_id": payload.patient_id,
        "item_type": payload.item_type.strip(),
        "lab_name": payload.lab_name.strip(),
        "expected_date": payload.expected_date,
        "status": "sent_to_lab",
    }
    if payload.lab_id:
        row["lab_id"] = payload.lab_id
    if payload.lab_whatsapp:
        row["lab_whatsapp"] = payload.lab_whatsapp.strip()
    if payload.sent_date:
        row["sent_date"] = payload.sent_date
    resp = client.table("lab_orders").insert(row).execute()
    return resp.data[0]


def delay_lab_order_expected_date(order_id: str, extra_days: int = 2) -> dict:
    """Push a lab order's expected_date forward by extra_days (e.g. +2 Days)."""
    order = get_lab_order_by_id(order_id)
    current_expected = datetime.fromisoformat(str(order["expected_date"]))
    new_expected = (current_expected + timedelta(days=extra_days)).date().isoformat()
    client = get_supabase_client()
    resp = (
        client.table("lab_orders")
        .update({"expected_date": new_expected})
        .eq("id", order_id)
        .execute()
    )
    return resp.data[0]


class SlotConflictError(Exception):
    """Raised when a public booking collides with an existing appointment or blocked slot."""


def list_clinic_hours() -> list[dict]:
    """Return configured clinic_hours (0=Sun..6=Sat)."""
    client = get_supabase_client()
    if client is None:
        return []
    resp = client.table("clinic_hours").select("*").order("day_of_week", desc=False).execute()
    return resp.data or []


def create_blocked_slot(payload: CreateBlockedSlotRequest) -> dict:
    """Block a time range for doctor leave, emergency, or holiday."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    resp = (
        client.table("blocked_slots")
        .insert(
            {
                "start_time": payload.start_time,
                "end_time": payload.end_time,
                "reason": payload.reason,
            }
        )
        .execute()
    )
    return resp.data[0]


def get_available_slots_for_date(date_str: str) -> list[dict]:
    """Compute real-time available slots for YYYY-MM-DD against clinic_hours, appointments, and blocked_slots."""
    target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    # Python weekday(): Mon=0..Sun=6 -> SQL day_of_week: Sun=0..Sat=6
    sql_dow = (target_date.weekday() + 1) % 7

    client = get_supabase_client()
    if client is None:
        default_hours = {
            "day_of_week": sql_dow,
            "is_open": sql_dow != 0,
            "morning_start": "09:30",
            "morning_end": "13:30",
            "evening_start": "16:30",
            "evening_end": "20:30",
            "slot_duration_mins": 30,
        }
        return generate_slots_for_date(target_date, default_hours, [], [])

    hours_resp = client.table("clinic_hours").select("*").eq("day_of_week", sql_dow).limit(1).execute()
    clinic_hours = hours_resp.data[0] if hours_resp.data else {
        "is_open": sql_dow != 0,
        "morning_start": "09:30",
        "morning_end": "13:30",
        "evening_start": "16:30",
        "evening_end": "20:30",
        "slot_duration_mins": 30,
    }

    day_start = datetime.combine(target_date, datetime.min.time(), tzinfo=IST_TZ).isoformat()
    day_end = datetime.combine(target_date, datetime.max.time(), tzinfo=IST_TZ).isoformat()

    appts_resp = (
        client.table("appointments")
        .select("scheduled_start, scheduled_end")
        .not_.in_("status", ["cancelled", "no_show", "checked_out"])
        .lt("scheduled_start", day_end)
        .gt("scheduled_end", day_start)
        .execute()
    )
    booked_ranges = [
        (datetime.fromisoformat(r["scheduled_start"]), datetime.fromisoformat(r["scheduled_end"]))
        for r in (appts_resp.data or [])
    ]

    blk_resp = (
        client.table("blocked_slots")
        .select("start_time, end_time")
        .lt("start_time", day_end)
        .gt("end_time", day_start)
        .execute()
    )
    blocked_ranges = [
        (datetime.fromisoformat(r["start_time"]), datetime.fromisoformat(r["end_time"]))
        for r in (blk_resp.data or [])
    ]

    return generate_slots_for_date(target_date, clinic_hours, booked_ranges, blocked_ranges)


def book_public_appointment(payload: PublicBookRequest) -> dict:
    """Upsert patient by phone and book appointment (raising SlotConflictError on GIST/overlap)."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    digits = "".join(c for c in payload.phone if c.isdigit())
    if len(digits) < 10:
        raise ValueError("Please provide a valid 10-digit mobile number.")
    phone_e164 = f"+91{digits[-10:]}"

    start_dt = datetime.fromisoformat(payload.start_iso)
    end_dt = start_dt + timedelta(minutes=settings.default_slot_minutes)
    doctor_id = _get_or_create_demo_doctor(client)

    # Check blocked_slots overlap
    blk_resp = (
        client.table("blocked_slots")
        .select("id")
        .lt("start_time", end_dt.isoformat())
        .gt("end_time", start_dt.isoformat())
        .limit(1)
        .execute()
    )
    if blk_resp.data:
        raise SlotConflictError("This time slot is blocked by the clinic. Please pick another slot.")

    # Upsert patient by phone
    patient_resp = (
        client.table("patients")
        .upsert(
            {
                "full_name": payload.patient_name.strip(),
                "phone": phone_e164,
                "age": payload.age,
                "consent_dpdp": True,
            },
            on_conflict="phone",
        )
        .execute()
    )
    patient_id = patient_resp.data[0]["id"]

    if payload.allergies and payload.allergies.strip().lower() not in {"none", "no", "nil", "இல்லை"}:
        for item in payload.allergies.split(","):
            clean = item.strip().lower()
            if clean:
                client.table("patient_allergies").upsert(
                    {"patient_id": patient_id, "allergen_name": clean, "severity": "severe"},
                    on_conflict="patient_id,allergen_name",
                ).execute()

    try:
        appt_resp = (
            client.table("appointments")
            .insert(
                {
                    "patient_id": patient_id,
                    "doctor_id": doctor_id,
                    "scheduled_start": start_dt.isoformat(),
                    "scheduled_end": end_dt.isoformat(),
                    "chief_complaint": payload.symptoms.strip() if payload.symptoms else "Self-booked checkup",
                    "status": "scheduled",
                    "source": "patient_self_book",
                }
            )
            .execute()
        )
    except Exception as exc:
        msg = str(exc).lower()
        if "no_overlapping_doctor_slots" in msg or "23p01" in msg or "exclusion" in msg or "conflict" in msg:
            raise SlotConflictError("Sorry, that slot was just booked by another patient.") from exc
        raise

    return {
        "appointment": appt_resp.data[0],
        "patient_id": patient_id,
        "phone_e164": phone_e164,
    }


def is_staff_phone(phone_digits: str) -> bool:
    """Return True if the WhatsApp sender belongs to active clinic staff."""
    client = get_supabase_client()
    if client is None:
        return True  # Safe default in offline/test mode
    tail = "".join(c for c in phone_digits if c.isdigit())[-10:]
    if not tail:
        return False
    resp = (
        client.table("staff_profiles")
        .select("id")
        .ilike("phone", f"%{tail}%")
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    return bool(resp.data)


def get_finance_summary(start_date_str: Optional[str] = None, end_date_str: Optional[str] = None) -> dict:
    """Load invoices & clinic_expenses from Supabase and compute IST-aligned cash flow summary."""
    today_ist = datetime.now(IST_TZ).date()
    start_d = datetime.strptime(start_date_str, "%Y-%m-%d").date() if start_date_str else today_ist.replace(day=1)
    end_d = datetime.strptime(end_date_str, "%Y-%m-%d").date() if end_date_str else today_ist

    client = get_supabase_client()
    if client is None:
        return compute_finance_summary([], [], start_d, end_d)

    inv_resp = client.table("invoices").select("total_amount, paid_amount, method, status, created_at").execute()
    try:
        exp_resp = client.table("clinic_expenses").select("*").order("expense_date", desc=True).execute()
        expenses = exp_resp.data or []
    except Exception:
        expenses = []

    return compute_finance_summary(inv_resp.data or [], expenses, start_d, end_d)


def create_clinic_expense(payload: CreateExpenseRequest) -> dict:
    """Insert a new clinic expense row."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    exp_date = payload.expense_date or datetime.now(IST_TZ).date().isoformat()
    resp = (
        client.table("clinic_expenses")
        .insert(
            {
                "expense_date": exp_date,
                "category": payload.category,
                "description": payload.description.strip(),
                "amount": payload.amount,
                "payment_mode": payload.payment_mode,
                "vendor_name": payload.vendor_name.strip() if payload.vendor_name else None,
            }
        )
        .execute()
    )
    return resp.data[0]


def delete_clinic_expense(expense_id: str) -> None:
    """Delete a clinic expense row."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")
    client.table("clinic_expenses").delete().eq("id", expense_id).execute()


def update_lab_order_status(order_id: str, new_status: str) -> dict:
    """Update lab order status (setting received_at when received) and return order + patient info."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase is not configured.")

    fields: dict = {"status": new_status}
    if new_status == "received":
        fields["received_at"] = datetime.now().astimezone().isoformat()

    resp = (
        client.table("lab_orders")
        .update(fields)
        .eq("id", order_id)
        .execute()
    )
    if not resp.data:
        raise ValueError(f"Lab order '{order_id}' not found.")

    full_resp = (
        client.table("lab_orders")
        .select("*, patients(id, full_name, phone)")
        .eq("id", order_id)
        .single()
        .execute()
    )
    return full_resp.data or resp.data[0]
