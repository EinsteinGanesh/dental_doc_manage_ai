from typing import Callable, Awaitable
from app.schemas import (
    IntakePipelineResult,
    VoiceIntakeExtraction,
    WhatsAppButton,
)
from app.services.safety_engine import check_clinical_safety


def find_missing_fields(extraction: VoiceIntakeExtraction) -> list[str]:
    missing: list[str] = []
    if not extraction.patient_name:
        missing.append("patient_name")
    if not extraction.phone:
        missing.append("phone")
    if not extraction.appointment_datetime:
        missing.append("appointment_datetime")
    if not extraction.allergy_status_mentioned and not extraction.allergies:
        missing.append("allergy_status")
    return missing


def build_tamil_whatsapp_reply(
    extraction: VoiceIntakeExtraction,
    missing_fields: list[str],
    slot_conflict: bool,
    safety_alerts_count: int,
) -> tuple[str, list[WhatsAppButton]]:
    """Build a concise, nurse-friendly Tamil WhatsApp reply with quick-action buttons."""
    lines: list[str] = []

    if slot_conflict:
        lines.append("⚠️ இந்த நேரத்தில் (Slot) ஏற்கனவே வேறு நோயாளிக்கு நேரம் ஒதுக்கப்பட்டுள்ளது. தயவுசெய்து வேறு நேரம் சொல்லுங்கள்.")
        return "\n".join(lines), [
            WhatsAppButton(id="change_slot", title="🕒 நேரம் மாற்று"),
            WhatsAppButton(id="cancel", title="❌ ரத்து செய்"),
        ]

    if missing_fields:
        if extraction.clarification_needed_ta:
            lines.append(f"❓ {extraction.clarification_needed_ta}")
        else:
            field_labels_ta = {
                "patient_name": "நோயாளி பெயர்",
                "phone": "மொபைல் எண்",
                "appointment_datetime": "நேரம் / தேதி",
                "allergy_status": "மருந்து அலர்ஜி விவரம் (உள்ளதா / இல்லையா)",
            }
            missing_ta = ", ".join(field_labels_ta.get(f, f) for f in missing_fields)
            lines.append(f"❓ தயவுசெய்து இந்த விவரங்களை அனுப்பவும்: {missing_ta}")
        return "\n".join(lines), []

    name = extraction.patient_name or "நோயாளி"
    dt = extraction.appointment_datetime or "-"
    lines.append(f"📋 *பதிவு சரிபார்க்கவும்:*")
    lines.append(f"• பெயர்: {name} ({extraction.age or '-'} வயது)")
    lines.append(f"• போன்: {extraction.phone}")
    lines.append(f"• நேரம்: {dt}")
    if extraction.symptoms:
        lines.append(f"• பிரச்சனை: {', '.join(extraction.symptoms)}")
    if extraction.medical_conditions:
        lines.append(f"• மருத்துவ நிலை: {', '.join(extraction.medical_conditions)}")
    if extraction.allergies:
        lines.append(f"• அலர்ஜி: {', '.join(extraction.allergies)}")
    if safety_alerts_count > 0:
        lines.append(f"🚨 *மருந்து எச்சரிக்கை ({safety_alerts_count}):* டாக்டர் கவனத்திற்கு அனுப்பப்படும்.")

    buttons = [
        WhatsAppButton(id="confirm_intake", title="✅ சரி / Confirm"),
        WhatsAppButton(id="edit_intake", title="✏️ திருத்து / Edit"),
    ]
    return "\n".join(lines), buttons


def evaluate_intake(
    transcript: str,
    detected_language: str,
    extractor_fn: Callable[[str], VoiceIntakeExtraction],
    slot_conflict: bool = False,
    safety_rules: list[dict] | None = None,
) -> IntakePipelineResult:
    """
    Synchronous core: structured extraction -> missing-field guardrail ->
    deterministic safety check -> Tamil WhatsApp reply generation.
    """
    extraction = extractor_fn(transcript)
    missing_fields = find_missing_fields(extraction)

    safety_alerts = check_clinical_safety(
        prescribed_medicines=extraction.prescribed_medicines,
        allergies=extraction.allergies,
        medical_conditions=extraction.medical_conditions,
        rules=safety_rules,
    )

    requires_clarification = bool(missing_fields) or slot_conflict
    reply_ta, buttons = build_tamil_whatsapp_reply(
        extraction=extraction,
        missing_fields=missing_fields,
        slot_conflict=slot_conflict,
        safety_alerts_count=len(safety_alerts),
    )

    return IntakePipelineResult(
        raw_transcript=transcript,
        detected_language=detected_language,
        extraction=extraction,
        missing_fields=missing_fields,
        slot_conflict=slot_conflict,
        safety_alerts=safety_alerts,
        requires_clarification=requires_clarification,
        whatsapp_reply_ta=reply_ta,
        whatsapp_buttons=buttons,
    )


async def run_intake_pipeline(
    transcript: str,
    detected_language: str,
    extractor_fn: Callable[[str], VoiceIntakeExtraction],
    slot_conflict_checker: Callable[[str], Awaitable[bool]] | None = None,
    safety_rules: list[dict] | None = None,
) -> IntakePipelineResult:
    """
    Async orchestrator that checks slot conflicts (if configured) and delegates to evaluate_intake.
    """
    extraction = extractor_fn(transcript)
    slot_conflict = False
    if extraction.appointment_datetime and slot_conflict_checker is not None:
        slot_conflict = await slot_conflict_checker(extraction.appointment_datetime)

    return evaluate_intake(
        transcript=transcript,
        detected_language=detected_language,
        extractor_fn=lambda _: extraction,
        slot_conflict=slot_conflict,
        safety_rules=safety_rules,
    )
