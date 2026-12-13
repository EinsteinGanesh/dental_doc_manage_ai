from app.schemas import SafetyAlert

# Deterministic clinical safety rules mirroring `drug_safety_rules` in Supabase.
# In production, load/sync from Supabase `drug_safety_rules` table; never rely on an LLM.
DEFAULT_SAFETY_RULES: list[dict] = [
    {
        "drug_name": "amoxicillin",
        "conflict_type": "allergy",
        "conflict_target": "penicillin",
        "severity": "critical",
        "alert_message_en": "CRITICAL: Patient has Penicillin allergy. Amoxicillin is contraindicated.",
        "alert_message_ta": "அபாயம்: நோயாளிக்கு பென்சிலின் அலர்ஜி உள்ளது. Amoxicillin கொடுக்கக் கூடாது.",
        "safe_alternative": "Azithromycin or Clindamycin",
    },
    {
        "drug_name": "augmentin",
        "conflict_type": "allergy",
        "conflict_target": "penicillin",
        "severity": "critical",
        "alert_message_en": "CRITICAL: Augmentin contains Amoxicillin (Penicillin). Contraindicated.",
        "alert_message_ta": "அபாயம்: Augmentin-ல் பென்சிலின் உள்ளது. கொடுக்கக் கூடாது.",
        "safe_alternative": "Azithromycin or Clindamycin",
    },
    {
        "drug_name": "ampicillin",
        "conflict_type": "allergy",
        "conflict_target": "penicillin",
        "severity": "critical",
        "alert_message_en": "CRITICAL: Patient has Penicillin allergy. Ampicillin is contraindicated.",
        "alert_message_ta": "அபாயம்: நோயாளிக்கு பென்சிலின் அலர்ஜி உள்ளது. Ampicillin கொடுக்கக் கூடாது.",
        "safe_alternative": "Azithromycin or Clindamycin",
    },
    {
        "drug_name": "ibuprofen",
        "conflict_type": "condition",
        "conflict_target": "bleeding_disorder",
        "severity": "critical",
        "alert_message_en": "CRITICAL: NSAID (Ibuprofen) increases bleeding risk in patients with bleeding disorders.",
        "alert_message_ta": "அபாயம்: இரத்தப்போக்கு பிரச்சனை உள்ளவர்களுக்கு Ibuprofen கொடுக்கக் கூடாது.",
        "safe_alternative": "Paracetamol (Acetaminophen)",
    },
    {
        "drug_name": "ketorolac",
        "conflict_type": "condition",
        "conflict_target": "bleeding_disorder",
        "severity": "critical",
        "alert_message_en": "CRITICAL: Ketorolac is contraindicated in patients with bleeding disorders.",
        "alert_message_ta": "அபாயம்: இரத்தப்போக்கு பிரச்சனை உள்ளவர்களுக்கு Ketorolac கொடுக்கக் கூடாது.",
        "safe_alternative": "Paracetamol (Acetaminophen)",
    },
    {
        "drug_name": "aspirin",
        "conflict_type": "condition",
        "conflict_target": "asthma",
        "severity": "warning",
        "alert_message_en": "WARNING: Aspirin/NSAIDs may trigger bronchospasm in asthmatic patients.",
        "alert_message_ta": "எச்சரிக்கை: ஆஸ்துமா நோயாளிகளுக்கு Aspirin மூச்சுத்திணறலை ஏற்படுத்தலாம்.",
        "safe_alternative": "Paracetamol (Acetaminophen)",
    },
    {
        "drug_name": "lidocaine_epinephrine",
        "conflict_type": "condition",
        "conflict_target": "hypertension",
        "severity": "warning",
        "alert_message_en": "WARNING: Epinephrine-containing anesthetic requires BP check & dose limit in hypertensive patients.",
        "alert_message_ta": "எச்சரிக்கை: BP அதிகம் உள்ளவர்களுக்கு Epinephrine ஊசி அளவு கவனமாக இருக்க வேண்டும்.",
        "safe_alternative": "Plain Lidocaine / Mepivacaine without vasoconstrictor",
    },
    {
        "drug_name": "prednisolone",
        "conflict_type": "condition",
        "conflict_target": "diabetes",
        "severity": "warning",
        "alert_message_en": "WARNING: Corticosteroids can spike blood sugar in diabetic patients.",
        "alert_message_ta": "எச்சரிக்கை: சர்க்கரை நோய் (Sugar) உள்ளவர்களுக்கு Prednisolone சர்க்கரை அளவை அதிகரிக்கலாம்.",
        "safe_alternative": "Monitor blood glucose closely or avoid systemic steroid",
    },
]

DRUG_ALIASES: dict[str, str] = {
    "amoxil": "amoxicillin",
    "mox": "amoxicillin",
    "augmentin_625": "augmentin",
    "clavam": "augmentin",
    "brufen": "ibuprofen",
    "combiflam": "ibuprofen",
    "ketorol": "ketorolac",
    "ecosprin": "aspirin",
    "wysolone": "prednisolone",
}


def normalize_token(value: str) -> str:
    cleaned = value.strip().lower().replace(" ", "_")
    return DRUG_ALIASES.get(cleaned, cleaned)


def check_clinical_safety(
    prescribed_medicines: list[str],
    allergies: list[str],
    medical_conditions: list[str],
    rules: list[dict] | None = None,
) -> list[SafetyAlert]:
    """
    Deterministic lookup checking prescribed medicines against recorded allergies & conditions.
    """
    active_rules = rules if rules is not None else DEFAULT_SAFETY_RULES
    norm_drugs = {normalize_token(d) for d in prescribed_medicines if d.strip()}
    norm_allergies = {normalize_token(a) for a in allergies if a.strip() and a.strip().lower() != "none"}
    norm_conditions = {normalize_token(c) for c in medical_conditions if c.strip()}

    alerts: list[SafetyAlert] = []
    for rule in active_rules:
        drug = rule["drug_name"]
        if drug not in norm_drugs:
            continue

        target = rule["conflict_target"]
        if rule["conflict_type"] == "allergy" and target in norm_allergies:
            alerts.append(SafetyAlert(**rule))
        elif rule["conflict_type"] == "condition" and target in norm_conditions:
            alerts.append(SafetyAlert(**rule))

    return alerts
