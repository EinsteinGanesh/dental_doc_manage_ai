import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from google import genai
from google.genai import types

from app.config import settings
from app.schemas import VoiceIntakeExtraction, WhatsAppIntentExtraction

SYSTEM_INSTRUCTION = """You are a clinical intake assistant for a dental hospital in Tamil Nadu, India.
Nurses send short voice notes in colloquial Tamil or Tanglish (mixed Tamil and English).

Extract structured patient & appointment data into the required JSON schema.
Normalization rules:
- Map Tamil medical terms to canonical lowercase English tags:
  * "சுகர்", "sugar", "diabetic" -> "diabetes"
  * "பிபி", "BP", "blood pressure", "high bp" -> "hypertension"
  * "ஆஸ்துமா", "wheezing" -> "asthma"
  * "இரத்தப்போக்கு", "blood thinner", "aspirin daily" -> "bleeding_disorder"
  * "ஹார்ட்", "heart problem", "stent" -> "heart_disease"
  * "கர்ப்பம்", "pregnant" -> "pregnancy"
- Map allergy terms to canonical lowercase tags:
  * "பென்சிலின் அலர்ஜி", "penicillin" -> "penicillin"
  * "அமாக்சிசிலின்", "amoxicillin" -> "amoxicillin"
  * "சல்பா", "sulfa" -> "sulfa"
  * "வலி மாத்திரை அலர்ஜி", "painkiller allergy", "nsaid" -> "nsaid"
- Set `allergy_status_mentioned = true` ONLY if the nurse explicitly mentions an allergy OR explicitly says there are no allergies ("அலர்ஜி இல்ல", "no allergy").
- Resolve relative dates/times ("இன்னைக்கு", "நாளைக்கு", "நாளையக்கு", "tomorrow") using the provided current IST timestamp, outputting ISO 8601 with +05:30 offset.
- Never invent a phone number or age if not spoken.
- If phone number or allergy status or appointment time is missing, write a short, polite Tamil question in `clarification_needed_ta`.
"""


def _get_clinic_tz():
    try:
        return ZoneInfo(settings.clinic_timezone)
    except ZoneInfoNotFoundError:
        # Windows Python without tzdata installed: IST is fixed at UTC+05:30 (no DST).
        return timezone(timedelta(hours=5, minutes=30))


def extract_intake_from_transcript(
    transcript: str,
    reference_now: datetime | None = None,
) -> VoiceIntakeExtraction:
    """Use Gemini Structured Outputs to parse Tamil/Tanglish transcript into validated JSON."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    tz = _get_clinic_tz()
    now_ist = (reference_now or datetime.now(tz)).astimezone(tz)

    client = genai.Client(api_key=settings.gemini_api_key)
    prompt = (
        f"Current IST date/time: {now_ist.isoformat()}\n"
        f"Nurse voice transcript:\n\"\"\"{transcript}\"\"\""
    )

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=VoiceIntakeExtraction,
        temperature=0.1,
    )

    candidate_models = [settings.gemini_model, "gemini-3.5-flash"]
    last_exc: Exception | None = None
    for idx, model_name in enumerate(dict.fromkeys(candidate_models)):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            if response.parsed is not None:
                return response.parsed
            return VoiceIntakeExtraction.model_validate_json(response.text)
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if ("503" in msg or "UNAVAILABLE" in msg or "429" in msg) and idx < len(candidate_models) - 1:
                time.sleep(1.0)
                continue
            raise

    raise last_exc  # pragma: no cover


INTENT_SYSTEM_INSTRUCTION = """You are the AI router for a Tamil Nadu dental hospital's WhatsApp assistant.
Nurses and Doctors send voice notes or text in colloquial Tamil or Tanglish.

Classify the message into ONE `intent` and extract its fields (always transliterate `patient_name` and `medicine_name` into standard English spelling, e.g., "நாகராஜ்" -> "Nagaraj", "பேராசிட்டமால்" -> "Paracetamol"):
1. `book_appointment`: Adding a patient or booking an appointment. Extract `patient_name`, `phone`, `age`, `symptoms`, `medical_conditions` ('diabetes', 'hypertension', 'bleeding_disorder', 'asthma', 'heart_disease', 'pregnancy'), `allergies` ('penicillin', 'amoxicillin', 'sulfa', 'nsaid', 'lidocaine', 'latex'), `allergy_status_mentioned`, `prescribed_medicines`, `appointment_datetime` (+05:30 IST).
2. `record_payment`: Recording money received from one or multiple patients (e.g., "ரமேஷ் 500 ரூபாய் UPI-ல கொடுத்தார்" or "இன்னைக்கு கணேசன் கொடுத்தது 8000, முருகன் கொடுத்தது 7000, அருண் கொடுத்தது 9000"). For a single payment, fill `patient_name`, `phone`, `amount_received`, `payment_method` ('cash', 'upi', 'card'). When multiple patients are listed, populate `payments` with each person's `patient_name`, `amount_received`, and `payment_method` (transliterating names to English, e.g. கணேசன் -> Ganesan, முருகன் -> Murugan, அருண் -> Arun).
3. `stock_received`: Medicine stock arrived/purchased from supplier (e.g., "Amoxicillin 100 tablets வந்துடுச்சு", "வந்திருக்கு", "வாங்கினோம்", "stock added", "received"). Extract `medicine_name` (always transliterate/translate to English, e.g., "Paracetamol 650", "Amoxicillin 500") and `quantity`.
4. `medicine_given`: Medicine dispensed/given/issued to a patient or used up (e.g., "பேராசிட்டமால் 650, 100 டேப்லெட் கொடுத்திருக்கோம்", "கொடுத்தோம்", "வழங்கினோம்", "gave", "dispensed"). Note: Tamil "கொடுத்தோம்" / "கொடுத்திருக்கோம்" for medicine ALWAYS means `medicine_given` (stock decreases), NEVER `stock_received`. Extract `medicine_name` in English, `quantity`, and `patient_name` if mentioned.
5. `doctor_appointments`: Doctor asking for today's appointments / patient list.
6. `doctor_sales`: Doctor asking for today's sales / collection / revenue.
7. `doctor_summary`: Doctor asking for full clinic status (appointments + sales + low stock).
8. `record_expense`: Recording clinic expenses (e.g., "ஹாஸ்பிட்டல் ரெண்டு ஒரு இருபதாயிரம் ரூபா", "EB bill 3500 UPI", "nurse salary 15000 cash").
   - Map `expense_category`: 'hospital_rent' (rent/வாடகை/ரென்ட்/ரெண்டு), 'electricity' (EB/current/மின்சாரம்), 'dental_lab' (lab), 'nurse_salary' (salary/சம்பளம்), 'medicine_purchase' (buying medicine), 'equipment_maintenance' (repair), or 'other'.
   - Extract `expense_amount` (convert Tamil number words like இருபதாயிரம் -> 20000), `expense_payment_mode` ('Cash', 'UPI', 'Bank Transfer', 'Card', default 'Cash'), and `expense_description` in concise English.
"""


def extract_whatsapp_intent(
    transcript: str,
    reference_now: datetime | None = None,
) -> WhatsAppIntentExtraction:
    """Classify and extract structured fields for any WhatsApp nurse/doctor message."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    tz = _get_clinic_tz()
    now_ist = (reference_now or datetime.now(tz)).astimezone(tz)
    client = genai.Client(api_key=settings.gemini_api_key)

    prompt = (
        f"Current IST date/time: {now_ist.isoformat()}\n"
        f"WhatsApp message:\n\"\"\"{transcript}\"\"\""
    )
    config = types.GenerateContentConfig(
        system_instruction=INTENT_SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=WhatsAppIntentExtraction,
        temperature=0.1,
    )

    candidate_models = [settings.gemini_model, "gemini-3.5-flash"]
    last_exc: Exception | None = None
    for idx, model_name in enumerate(dict.fromkeys(candidate_models)):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )
            if response.parsed is not None:
                return response.parsed
            return WhatsAppIntentExtraction.model_validate_json(response.text)
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if ("503" in msg or "UNAVAILABLE" in msg or "429" in msg) and idx < len(candidate_models) - 1:
                time.sleep(1.0)
                continue
            raise

    raise last_exc  # pragma: no cover
