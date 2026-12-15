from app.schemas import WhatsAppIntentExtraction
from app.services import whatsapp_service


def test_whatsapp_dispatch_doctor_sales(monkeypatch):
    monkeypatch.setattr(whatsapp_service, "get_staff_role_by_phone", lambda _p: "doctor")
    monkeypatch.setattr(
        whatsapp_service,
        "get_doctor_dashboard_data",
        lambda: {
            "appointments": [{"id": "1", "status": "checked_in", "chief_complaint": "toothache", "patients": {"full_name": "Ramesh"}}],
            "revenue": {
                "total_billed": 1500.0,
                "total_collected": 1000.0,
                "pending_balance": 500.0,
                "by_method": {"cash": 400.0, "upi": 600.0, "card": 0.0},
            },
            "morning_digest_ta": "Digest",
        },
    )

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="இன்னைக்கு மொத்த வசூல் எவ்வளவு?",
        sender_phone="+919999900001",
        intent_extractor=lambda _: WhatsAppIntentExtraction(intent="doctor_sales"),
    )
    assert res["intent"] == "doctor_sales"
    assert "₹1,000" in res["reply_ta"]
    assert "UPI: ₹600" in res["reply_ta"]


def test_whatsapp_dispatch_nurse_denied_doctor_sales(monkeypatch):
    monkeypatch.setattr(whatsapp_service, "get_staff_role_by_phone", lambda _p: "nurse")

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="இன்னைக்கு மொத்த வசூல் எவ்வளவு?",
        sender_phone="+919876500001",
        intent_extractor=lambda _: WhatsAppIntentExtraction(intent="doctor_sales"),
    )
    assert res["intent"] == "doctor_sales"
    assert res["reply_ta"] == "மன்னிக்கவும், மொத்த வருமான விவரங்கள் டாக்டருக்கு மட்டுமே அணுக முடியும்."
    assert res["data"]["access_denied"] is True


def test_whatsapp_dispatch_medicine_given_low_stock_alert(monkeypatch):
    monkeypatch.setattr(
        whatsapp_service,
        "adjust_stock_by_name",
        lambda name, delta: {
            "id": "m1",
            "medicine_name": "Azithromycin 500mg",
            "unit": "tablets",
            "current_stock": 7,
            "reorder_level": 20,
        },
    )

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="ரமேஷ்க்கு Azithromycin 5 tablets கொடுத்தோம்",
        sender_phone="+919876500001",
        intent_extractor=lambda _: WhatsAppIntentExtraction(
            intent="medicine_given",
            medicine_name="Azithromycin",
            quantity=5,
            patient_name="Ramesh",
        ),
    )
    assert res["intent"] == "medicine_given"
    assert "எச்சரிக்கை" in res["reply_ta"]
    assert "7" in res["reply_ta"]


def test_whatsapp_dispatch_record_payment(monkeypatch):
    monkeypatch.setattr(
        whatsapp_service,
        "record_payment_by_patient",
        lambda patient_name, phone, amount, method: {
            "patient_name": "Ramesh K",
            "invoice": {"paid_amount": amount, "method": method},
        },
    )

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="ரமேஷ் 500 ரூபாய் UPI-ல கொடுத்தார்",
        sender_phone="+919876500001",
        intent_extractor=lambda _: WhatsAppIntentExtraction(
            intent="record_payment",
            patient_name="Ramesh",
            amount_received=500,
            payment_method="upi",
        ),
    )
    assert res["intent"] == "record_payment"
    assert "₹500" in res["reply_ta"]
    assert "UPI" in res["reply_ta"]


def test_whatsapp_button_confirm_books_appointment(monkeypatch):
    monkeypatch.setattr(whatsapp_service, "get_default_doctor_id", lambda: "doc-123")
    monkeypatch.setattr(
        whatsapp_service,
        "confirm_intake_and_book",
        lambda log_id, doc_id: {
            "status": "confirmed",
            "patient_id": "pat-1",
            "appointment_id": "appt-1",
            "intake_log_id": log_id,
        },
    )

    res = whatsapp_service.handle_whatsapp_button_reply(
        button_id="confirm_intake:log-abc",
        sender_phone="+919876500001",
    )
    assert res["status"] == "confirmed"
    assert res["booking"]["appointment_id"] == "appt-1"
    assert "உறுதி" in res["reply_ta"]


def test_whatsapp_button_edit_rejects_draft(monkeypatch):
    called = []
    monkeypatch.setattr(whatsapp_service, "reject_intake_log", lambda log_id: called.append(log_id))

    res = whatsapp_service.handle_whatsapp_button_reply(
        button_id="edit_intake:log-xyz",
        sender_phone="+919876500001",
    )
    assert res["status"] == "rejected"
    assert called == ["log-xyz"]


def test_whatsapp_dispatch_slot_conflict_suggests_next_hour(monkeypatch):
    monkeypatch.setattr(whatsapp_service, "get_default_doctor_id", lambda: "doc-1")
    monkeypatch.setattr(whatsapp_service, "check_doctor_slot_conflict", lambda d, dt: True)
    monkeypatch.setattr(
        whatsapp_service,
        "find_next_available_slot",
        lambda d, dt: "2026-12-11T11:00:00+05:30",
    )
    monkeypatch.setattr(whatsapp_service, "load_safety_rules", lambda: [])
    monkeypatch.setattr(whatsapp_service, "log_voice_intake", lambda *args, **kwargs: "log-999")

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="நாளை காலை 10 மணிக்கு ரமேஷ், போன் 9876543210, அலர்ஜி இல்ல",
        sender_phone="+919876500001",
        intent_extractor=lambda _: WhatsAppIntentExtraction(
            intent="book_appointment",
            patient_name="Ramesh",
            phone="9876543210",
            allergy_status_mentioned=True,
            appointment_datetime="2026-12-11T10:00:00+05:30",
        ),
    )
    assert res["intent"] == "book_appointment"
    assert "10:00 AM" in res["reply_ta"]
    assert "11:00 AM" in res["reply_ta"]
    assert any(b["id"] == "move_slot:log-999" for b in res["buttons"])


def test_format_tamil_reminder_and_button_confirm(monkeypatch):
    msg = whatsapp_service.format_tamil_reminder_message(
        patient_name="Ramesh",
        treatment_type="Root Canal",
        completed_sittings=1,
        total_sittings=3,
        appt_time_iso="2026-12-11T10:00:00+05:30",
        reminder_type="24h_before",
    )
    assert "Ramesh" in msg
    assert "Root Canal" in msg
    assert "Sitting 2/3" in msg

    updated = []
    monkeypatch.setattr(
        whatsapp_service,
        "update_follow_up_reminder_status",
        lambda rid, status: updated.append((rid, status)) or {"id": rid, "status": status},
    )
    res = whatsapp_service.handle_whatsapp_button_reply("reminder_confirm:rem-123", "+919876543210")
    assert res["status"] == "confirmed"
    assert updated == [("rem-123", "confirmed")]


def test_whatsapp_dispatch_record_expense(monkeypatch):
    monkeypatch.setattr(
        whatsapp_service,
        "create_clinic_expense",
        lambda payload: {"id": "exp-1", "category": payload.category, "amount": payload.amount},
    )
    monkeypatch.setattr(
        whatsapp_service,
        "get_finance_summary",
        lambda: {
            "month_collection": {"total": 50000.0},
            "month_expenses": 20000.0,
            "month_net_cashflow": 30000.0,
        },
    )

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="ஹாஸ்பிட்டல் ரெண்டு ஒரு இருபதாயிரம் ரூபா",
        sender_phone="+919876500001",
        intent_extractor=lambda _: WhatsAppIntentExtraction(
            intent="record_expense",
            expense_category="hospital_rent",
            expense_amount=20000.0,
            expense_payment_mode="Cash",
            expense_description="Hospital rent",
        ),
    )
    assert res["intent"] == "record_expense"
    assert "₹20,000" in res["reply_ta"]
    assert "₹30,000" in res["reply_ta"]


def test_whatsapp_dispatch_multiple_payments_in_one_voice_note(monkeypatch):
    from app.schemas import PaymentEntry

    def fake_record(patient_name, phone, amount, method):
        if patient_name == "Murugan":
            raise ValueError("Patient not found")
        return {"patient_name": patient_name, "invoice": {"paid_amount": amount}}

    monkeypatch.setattr(whatsapp_service, "record_payment_by_patient", fake_record)

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="இன்னைக்கு கணேசன் கொடுத்தது 8000, முருகன் கொடுத்தது 7000, அருண் கொடுத்தது 9000",
        sender_phone="+919876500001",
        intent_extractor=lambda _: WhatsAppIntentExtraction(
            intent="record_payment",
            payments=[
                PaymentEntry(patient_name="Ganesan", amount_received=8000, payment_method="cash"),
                PaymentEntry(patient_name="Murugan", amount_received=7000, payment_method="cash"),
                PaymentEntry(patient_name="Arun", amount_received=9000, payment_method="cash"),
            ],
        ),
    )
    assert res["intent"] == "record_payment"
    assert "Ganesan — ₹8,000" in res["reply_ta"]
    assert "Arun — ₹9,000" in res["reply_ta"]
    assert "Murugan (₹7,000)" in res["reply_ta"]


def test_whatsapp_dispatch_merges_pending_clarification(monkeypatch):
    updated_calls = []

    monkeypatch.setattr(
        whatsapp_service,
        "get_latest_pending_clarification_for_nurse",
        lambda _phone: {
            "id": "draft-log-123",
            "status": "pending_clarification",
            "raw_transcript": "Prabhu age 15 tomorrow 3pm no allergies",
            "extracted_json": {
                "patient_name": "Prabhu",
                "phone": None,
                "age": 15,
                "symptoms": ["toothache"],
                "medical_conditions": [],
                "allergies": [],
                "allergy_status_mentioned": True,
                "prescribed_medicines": [],
                "appointment_datetime": "2026-12-15T15:00:00+05:30",
            },
        },
    )
    monkeypatch.setattr(whatsapp_service, "get_default_doctor_id", lambda: "doc-1")
    monkeypatch.setattr(whatsapp_service, "check_doctor_slot_conflict", lambda _d, _dt: False)
    monkeypatch.setattr(whatsapp_service, "load_safety_rules", lambda: [])
    monkeypatch.setattr(
        whatsapp_service,
        "update_voice_intake_log",
        lambda log_id, result: updated_calls.append((log_id, result)),
    )

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="மொபைல் நம்பர் 9894638756.",
        sender_phone="918344163734",
        intent_extractor=lambda _: WhatsAppIntentExtraction(
            intent="book_appointment",
            phone="9894638756",
            allergy_status_mentioned=False,
        ),
    )

    assert res["intent"] == "book_appointment"
    assert len(updated_calls) == 1
    assert updated_calls[0][0] == "draft-log-123"
    assert res["data"]["extraction"]["patient_name"] == "Prabhu"
    assert res["data"]["extraction"]["phone"] == "9894638756"
    assert res["data"]["extraction"]["age"] == 15
    assert any(b["id"] == "confirm_intake:draft-log-123" for b in res["buttons"])


def test_whatsapp_dispatch_merges_after_edit_button(monkeypatch):
    updated_calls = []

    monkeypatch.setattr(
        whatsapp_service,
        "get_latest_pending_clarification_for_nurse",
        lambda _phone: {
            "id": "draft-edit-456",
            "status": "rejected",
            "raw_transcript": "ரகு வயசு 15 போன் 9894638756 நாளைக்கு 3 மணி அலர்ஜி இல்ல",
            "extracted_json": {
                "patient_name": "Raghu",
                "phone": "9894638756",
                "age": 15,
                "symptoms": ["toothache"],
                "medical_conditions": [],
                "allergies": [],
                "allergy_status_mentioned": True,
                "prescribed_medicines": [],
                "appointment_datetime": "2026-12-15T15:00:00+05:30",
            },
        },
    )
    monkeypatch.setattr(whatsapp_service, "get_default_doctor_id", lambda: "doc-1")
    monkeypatch.setattr(whatsapp_service, "check_doctor_slot_conflict", lambda _d, _dt: False)
    monkeypatch.setattr(whatsapp_service, "load_safety_rules", lambda: [])
    monkeypatch.setattr(
        whatsapp_service,
        "update_voice_intake_log",
        lambda log_id, result: updated_calls.append((log_id, result)),
    )

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="பேர் வந்து பிரபு. அதை மட்டும் மாத்திக்க.",
        sender_phone="918344163734",
        intent_extractor=lambda _: WhatsAppIntentExtraction(
            intent="book_appointment",
            patient_name="Prabhu",
            allergy_status_mentioned=False,
        ),
    )

    assert res["intent"] == "book_appointment"
    assert len(updated_calls) == 1
    assert updated_calls[0][0] == "draft-edit-456"
    assert res["data"]["extraction"]["patient_name"] == "Prabhu"
    assert res["data"]["extraction"]["phone"] == "9894638756"
    assert res["data"]["extraction"]["age"] == 15
    assert "விவரம் மாற்றப்பட்டது" in res["reply_ta"]
    assert any(b["id"] == "confirm_intake:draft-edit-456" for b in res["buttons"])


def test_whatsapp_dispatch_doctor_appointments_includes_time(monkeypatch):
    monkeypatch.setattr(
        whatsapp_service,
        "get_doctor_dashboard_data",
        lambda: {
            "appointments": [
                {
                    "id": "1",
                    "scheduled_start": "2026-12-15T10:30:00+05:30",
                    "status": "scheduled",
                    "chief_complaint": "toothache",
                    "patients": {"full_name": "Darshini"},
                }
            ],
            "revenue": {"total_billed": 0, "total_collected": 0, "pending_balance": 0, "by_method": {"cash": 0, "upi": 0, "card": 0}},
            "morning_digest_ta": "Digest",
        },
    )

    res = whatsapp_service.dispatch_whatsapp_intent(
        transcript="இன்னைக்கு என்ன அப்பாயின்ட்மென்ட் இருக்கு?",
        sender_phone="+919999900001",
        intent_extractor=lambda _: WhatsAppIntentExtraction(intent="doctor_appointments"),
    )
    assert res["intent"] == "doctor_appointments"
    assert "10:30 AM" in res["reply_ta"]
    assert "Darshini" in res["reply_ta"]



