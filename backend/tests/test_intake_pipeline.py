from app.schemas import VoiceIntakeExtraction
from app.services.intake_pipeline import evaluate_intake
from app.services.safety_engine import check_clinical_safety


def test_deterministic_safety_penicillin_allergy_blocks_augmentin():
    alerts = check_clinical_safety(
        prescribed_medicines=["Augmentin 625"],
        allergies=["penicillin"],
        medical_conditions=["diabetes"],
    )
    assert len(alerts) == 1
    assert alerts[0].severity == "critical"
    assert alerts[0].conflict_target == "penicillin"
    assert alerts[0].drug_name == "augmentin"


def test_deterministic_safety_diabetes_steroid_warning():
    alerts = check_clinical_safety(
        prescribed_medicines=["Prednisolone"],
        allergies=[],
        medical_conditions=["diabetes"],
    )
    assert len(alerts) == 1
    assert alerts[0].severity == "warning"
    assert alerts[0].conflict_target == "diabetes"


def test_pipeline_missing_phone_triggers_tamil_clarification():
    sample_transcript = "நாளையக்கு காலை 11 மணிக்கு ரமேஷ், வயசு 45, பல் வலி, சுகர் இருக்கு, பென்சிலின் அலர்ஜி"

    def mock_extractor(_: str) -> VoiceIntakeExtraction:
        return VoiceIntakeExtraction(
            patient_name="Ramesh",
            phone=None,
            age=45,
            symptoms=["toothache"],
            medical_conditions=["diabetes"],
            allergies=["penicillin"],
            allergy_status_mentioned=True,
            prescribed_medicines=[],
            appointment_datetime="2026-12-09T11:00:00+05:30",
            clarification_needed_ta="ரமேஷ் அவர்களின் மொபைல் எண் என்ன?",
        )

    result = evaluate_intake(
        transcript=sample_transcript,
        detected_language="ta-IN",
        extractor_fn=mock_extractor,
    )
    assert result.requires_clarification is True
    assert "phone" in result.missing_fields
    assert "மொபைல் எண்" in result.whatsapp_reply_ta


def test_pipeline_complete_intake_with_safety_alert_and_confirm_button():
    sample_transcript = "நாளை காலை 11 மணிக்கு ரமேஷ், போன் 9876543210, வயசு 45, பல் வலி, சுகர், பென்சிலின் அலர்ஜி, amoxicillin"

    def mock_extractor(_: str) -> VoiceIntakeExtraction:
        return VoiceIntakeExtraction(
            patient_name="Ramesh",
            phone="+919876543210",
            age=45,
            symptoms=["toothache"],
            medical_conditions=["diabetes"],
            allergies=["penicillin"],
            allergy_status_mentioned=True,
            prescribed_medicines=["amoxicillin"],
            appointment_datetime="2026-12-09T11:00:00+05:30",
        )

    result = evaluate_intake(
        transcript=sample_transcript,
        detected_language="ta-IN",
        extractor_fn=mock_extractor,
    )
    assert result.requires_clarification is False
    assert result.missing_fields == []
    assert len(result.safety_alerts) == 1
    assert result.safety_alerts[0].severity == "critical"
    assert any(btn.id == "confirm_intake" for btn in result.whatsapp_buttons)
