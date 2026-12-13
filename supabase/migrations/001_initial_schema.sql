-- ============================================================================
-- Voice-First AI Dental Hospital Management System
-- Initial Supabase (PostgreSQL) Schema
-- Region Recommendation: ap-south-1 (Mumbai) for India DPDP Act Compliance
-- ============================================================================

-- Extensions
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "btree_gist";

-- ============================================================================
-- 1. STAFF & ROLE-BASED ACCESS CONTROL
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE staff_role AS ENUM ('admin', 'doctor', 'nurse', 'front_desk');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS staff_profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL,
    role staff_role NOT NULL,
    phone TEXT UNIQUE NOT NULL,
    preferred_language TEXT NOT NULL DEFAULT 'ta' CHECK (preferred_language IN ('ta', 'en')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 2. PATIENTS & CLINICAL SAFETY PROFILES
-- ============================================================================

CREATE TABLE IF NOT EXISTS patients (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mrn TEXT UNIQUE NOT NULL DEFAULT ('DH-' || TO_CHAR(NOW(), 'YYYY') || '-' || LPAD(FLOOR(RANDOM() * 999999)::TEXT, 6, '0')),
    full_name TEXT NOT NULL,
    phone TEXT UNIQUE NOT NULL, -- Normalized E.164 format, e.g. +919876543210
    age INTEGER CHECK (age >= 0 AND age <= 130),
    gender TEXT CHECK (gender IN ('male', 'female', 'other', 'unknown')) DEFAULT 'unknown',
    consent_dpdp BOOLEAN NOT NULL DEFAULT FALSE,
    consent_recorded_at TIMESTAMPTZ,
    created_by UUID REFERENCES staff_profiles(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_patients_phone ON patients(phone);
CREATE INDEX IF NOT EXISTS idx_patients_name ON patients USING gin (to_tsvector('simple', full_name));

-- Canonical allergy records (used by deterministic safety engine)
CREATE TABLE IF NOT EXISTS patient_allergies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    allergen_name TEXT NOT NULL, -- Canonical lowercase: 'penicillin', 'nsaid', 'lidocaine', 'latex', 'sulfa'
    severity TEXT NOT NULL DEFAULT 'severe' CHECK (severity IN ('mild', 'moderate', 'severe', 'anaphylaxis')),
    notes TEXT,
    recorded_by UUID REFERENCES staff_profiles(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (patient_id, allergen_name)
);

CREATE INDEX IF NOT EXISTS idx_patient_allergies_patient ON patient_allergies(patient_id);

-- Canonical medical conditions (used by deterministic safety engine)
CREATE TABLE IF NOT EXISTS patient_conditions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    condition_name TEXT NOT NULL, -- Canonical lowercase: 'diabetes', 'hypertension', 'bleeding_disorder', 'asthma', 'heart_disease', 'pregnancy'
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'managed', 'resolved')),
    current_medications TEXT[] NOT NULL DEFAULT '{}',
    notes TEXT,
    recorded_by UUID REFERENCES staff_profiles(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (patient_id, condition_name)
);

CREATE INDEX IF NOT EXISTS idx_patient_conditions_patient ON patient_conditions(patient_id);

-- ============================================================================
-- 3. DETERMINISTIC CLINICAL SAFETY ENGINE (NO LLM GUESSWORK)
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE conflict_type AS ENUM ('allergy', 'condition');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE alert_severity AS ENUM ('warning', 'critical');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS drug_safety_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    drug_name TEXT NOT NULL,           -- Canonical lowercase generic/brand: 'amoxicillin', 'augmentin', 'ibuprofen'
    drug_class TEXT NOT NULL,          -- e.g. 'penicillin', 'nsaid', 'vasoconstrictor_anesthetic', 'corticosteroid'
    conflict_type conflict_type NOT NULL,
    conflict_target TEXT NOT NULL,     -- Matches patient_allergies.allergen_name or patient_conditions.condition_name
    severity alert_severity NOT NULL,
    alert_message_en TEXT NOT NULL,
    alert_message_ta TEXT NOT NULL,
    safe_alternative TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (drug_name, conflict_type, conflict_target)
);

CREATE INDEX IF NOT EXISTS idx_drug_safety_drug ON drug_safety_rules(drug_name);

-- Seed core dental hospital safety rules
INSERT INTO drug_safety_rules (drug_name, drug_class, conflict_type, conflict_target, severity, alert_message_en, alert_message_ta, safe_alternative)
VALUES
    ('amoxicillin', 'penicillin', 'allergy', 'penicillin', 'critical',
     'CRITICAL: Patient has Penicillin allergy. Amoxicillin is contraindicated.',
     'அபாயம்: நோயாளிக்கு பென்சிலின் அலர்ஜி உள்ளது. Amoxicillin கொடுக்கக் கூடாது.',
     'Azithromycin or Clindamycin (verify patient tolerance)'),
    ('augmentin', 'penicillin', 'allergy', 'penicillin', 'critical',
     'CRITICAL: Augmentin contains Amoxicillin (Penicillin). Contraindicated.',
     'அபாயம்: Augmentin-ல் பென்சிலின் உள்ளது. கொடுக்கக் கூடாது.',
     'Azithromycin or Clindamycin'),
    ('ampicillin', 'penicillin', 'allergy', 'penicillin', 'critical',
     'CRITICAL: Patient has Penicillin allergy. Ampicillin is contraindicated.',
     'அபாயம்: நோயாளிக்கு பென்சிலின் அலர்ஜி உள்ளது. Ampicillin கொடுக்கக் கூடாது.',
     'Azithromycin or Clindamycin'),
    ('ibuprofen', 'nsaid', 'condition', 'bleeding_disorder', 'critical',
     'CRITICAL: NSAID (Ibuprofen) increases bleeding risk in patients with bleeding disorders.',
     'அபாயம்: இரத்தப்போக்கு பிரச்சனை உள்ளவர்களுக்கு Ibuprofen கொடுக்கக் கூடாது.',
     'Paracetamol (Acetaminophen)'),
    ('ketorolac', 'nsaid', 'condition', 'bleeding_disorder', 'critical',
     'CRITICAL: Ketorolac is contraindicated in patients with bleeding disorders.',
     'அபாயம்: இரத்தப்போக்கு பிரச்சனை உள்ளவர்களுக்கு Ketorolac கொடுக்கக் கூடாது.',
     'Paracetamol (Acetaminophen)'),
    ('aspirin', 'nsaid', 'condition', 'asthma', 'warning',
     'WARNING: Aspirin/NSAIDs may trigger bronchospasm in asthmatic patients.',
     'எச்சரிக்கை: ஆஸ்துமா நோயாளிகளுக்கு Aspirin மூச்சுத்திணறலை ஏற்படுத்தலாம்.',
     'Paracetamol (Acetaminophen)'),
    ('lidocaine_epinephrine', 'vasoconstrictor_anesthetic', 'condition', 'hypertension', 'warning',
     'WARNING: Epinephrine-containing anesthetic requires BP check & dose limit in hypertensive patients.',
     'எச்சரிக்கை: BP அதிகம் உள்ளவர்களுக்கு Epinephrine ஊசி அளவு கவனமாக இருக்க வேண்டும்.',
     'Plain Lidocaine / Mepivacaine without vasoconstrictor (if severe hypertension)'),
    ('prednisolone', 'corticosteroid', 'condition', 'diabetes', 'warning',
     'WARNING: Corticosteroids can spike blood sugar in diabetic patients.',
     'எச்சரிக்கை: சர்க்கரை நோய் (Sugar) உள்ளவர்களுக்கு Prednisolone சர்க்கரை அளவை அதிகரிக்கலாம்.',
     'Monitor blood glucose closely or use non-steroidal anti-inflammatory if safe')
ON CONFLICT (drug_name, conflict_type, conflict_target) DO NOTHING;

-- ============================================================================
-- 4. APPOINTMENTS & LIVE QUEUE TRACKING
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE appointment_status AS ENUM (
        'scheduled',
        'checked_in',   -- உள்ளே (Front desk check-in)
        'in_chair',     -- Doctor attending
        'billing',      -- Treatment done, at billing counter
        'checked_out',  -- வெளியே (Completed)
        'cancelled',
        'no_show'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE intake_source AS ENUM ('whatsapp_voice', 'whatsapp_text', 'front_desk');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS appointments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    doctor_id UUID NOT NULL REFERENCES staff_profiles(id),
    scheduled_start TIMESTAMPTZ NOT NULL,
    scheduled_end TIMESTAMPTZ NOT NULL,
    chief_complaint TEXT,
    expected_procedure TEXT,
    status appointment_status NOT NULL DEFAULT 'scheduled',
    source intake_source NOT NULL DEFAULT 'whatsapp_voice',
    checked_in_at TIMESTAMPTZ,
    in_chair_at TIMESTAMPTZ,
    checked_out_at TIMESTAMPTZ,
    created_by UUID REFERENCES staff_profiles(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (scheduled_end > scheduled_start),
    -- Prevent double-booking the same doctor for overlapping active slots
    CONSTRAINT no_overlapping_doctor_slots EXCLUDE USING gist (
        doctor_id WITH =,
        tstzrange(scheduled_start, scheduled_end) WITH &&
    ) WHERE (status NOT IN ('cancelled', 'no_show', 'checked_out'))
);

CREATE INDEX IF NOT EXISTS idx_appointments_start ON appointments(scheduled_start);
CREATE INDEX IF NOT EXISTS idx_appointments_doctor_status ON appointments(doctor_id, status);

-- ============================================================================
-- 5. WHATSAPP VOICE INTAKE LOGS & CONFIRMATION STATE
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE confirmation_status AS ENUM (
        'pending_clarification',
        'pending_confirmation',
        'confirmed',
        'rejected'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS voice_intake_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    whatsapp_message_id TEXT UNIQUE,
    nurse_phone TEXT NOT NULL,
    audio_storage_path TEXT,
    stt_provider TEXT NOT NULL DEFAULT 'sarvam',
    raw_transcript TEXT NOT NULL,
    detected_language TEXT DEFAULT 'ta-IN',
    extracted_json JSONB NOT NULL,
    missing_fields TEXT[] NOT NULL DEFAULT '{}',
    slot_conflict BOOLEAN NOT NULL DEFAULT FALSE,
    safety_alerts JSONB NOT NULL DEFAULT '[]'::JSONB,
    status confirmation_status NOT NULL DEFAULT 'pending_confirmation',
    appointment_id UUID REFERENCES appointments(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 6. CLINICAL VISITS, PRESCRIPTIONS & BILLING
-- ============================================================================

CREATE TABLE IF NOT EXISTS clinical_visits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    appointment_id UUID UNIQUE NOT NULL REFERENCES appointments(id) ON DELETE CASCADE,
    patient_id UUID NOT NULL REFERENCES patients(id),
    doctor_id UUID NOT NULL REFERENCES staff_profiles(id),
    diagnosis TEXT,
    procedures_performed TEXT[] NOT NULL DEFAULT '{}',
    clinical_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS prescriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    visit_id UUID NOT NULL REFERENCES clinical_visits(id) ON DELETE CASCADE,
    patient_id UUID NOT NULL REFERENCES patients(id),
    drug_name TEXT NOT NULL,
    dosage TEXT NOT NULL,
    frequency TEXT NOT NULL,
    duration_days INTEGER NOT NULL CHECK (duration_days > 0),
    safety_check_passed BOOLEAN NOT NULL,
    safety_alerts_snapshot JSONB NOT NULL DEFAULT '[]'::JSONB,
    overridden_by_doctor BOOLEAN NOT NULL DEFAULT FALSE,
    override_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

DO $$ BEGIN
    CREATE TYPE payment_method AS ENUM ('cash', 'upi', 'card', 'mixed', 'pending');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE payment_status AS ENUM ('pending', 'partial', 'paid');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    visit_id UUID UNIQUE NOT NULL REFERENCES clinical_visits(id) ON DELETE CASCADE,
    patient_id UUID NOT NULL REFERENCES patients(id),
    total_amount NUMERIC(10, 2) NOT NULL CHECK (total_amount >= 0),
    paid_amount NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (paid_amount >= 0),
    method payment_method NOT NULL DEFAULT 'pending',
    status payment_status NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 7. DPDP ACT COMPLIANCE: IMMUTABLE AUDIT LOGS & ROW-LEVEL SECURITY
-- ============================================================================

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    actor_id UUID REFERENCES staff_profiles(id),
    action TEXT NOT NULL, -- 'INSERT', 'UPDATE', 'READ_EXPORT', 'SAFETY_OVERRIDE'
    table_name TEXT NOT NULL,
    record_id UUID,
    details JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Helper function for RLS
CREATE OR REPLACE FUNCTION get_staff_role()
RETURNS staff_role
LANGUAGE sql
STABLE
SECURITY DEFINER
AS $$
    SELECT role FROM staff_profiles WHERE id = auth.uid() AND is_active = TRUE;
$$;

-- Enable RLS on all clinical tables
ALTER TABLE staff_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE patients ENABLE ROW LEVEL SECURITY;
ALTER TABLE patient_allergies ENABLE ROW LEVEL SECURITY;
ALTER TABLE patient_conditions ENABLE ROW LEVEL SECURITY;
ALTER TABLE drug_safety_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE appointments ENABLE ROW LEVEL SECURITY;
ALTER TABLE voice_intake_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE clinical_visits ENABLE ROW LEVEL SECURITY;
ALTER TABLE prescriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Active clinical staff can read/insert/update core operational tables
DROP POLICY IF EXISTS "Active staff can read patients" ON patients;
CREATE POLICY "Active staff can read patients" ON patients
    FOR SELECT USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Active staff can manage patients" ON patients;
CREATE POLICY "Active staff can manage patients" ON patients
    FOR ALL USING (get_staff_role() IN ('admin', 'doctor', 'nurse', 'front_desk'));

DROP POLICY IF EXISTS "Active staff can read allergies" ON patient_allergies;
CREATE POLICY "Active staff can read allergies" ON patient_allergies
    FOR SELECT USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Clinical staff can manage allergies" ON patient_allergies;
CREATE POLICY "Clinical staff can manage allergies" ON patient_allergies
    FOR ALL USING (get_staff_role() IN ('admin', 'doctor', 'nurse'));

DROP POLICY IF EXISTS "Active staff can read conditions" ON patient_conditions;
CREATE POLICY "Active staff can read conditions" ON patient_conditions
    FOR SELECT USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Clinical staff can manage conditions" ON patient_conditions;
CREATE POLICY "Clinical staff can manage conditions" ON patient_conditions
    FOR ALL USING (get_staff_role() IN ('admin', 'doctor', 'nurse'));

DROP POLICY IF EXISTS "All staff can read drug safety rules" ON drug_safety_rules;
CREATE POLICY "All staff can read drug safety rules" ON drug_safety_rules
    FOR SELECT USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Active staff can manage appointments" ON appointments;
CREATE POLICY "Active staff can manage appointments" ON appointments
    FOR ALL USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Doctors and admins manage clinical visits" ON clinical_visits;
CREATE POLICY "Doctors and admins manage clinical visits" ON clinical_visits
    FOR ALL USING (get_staff_role() IN ('admin', 'doctor'));

DROP POLICY IF EXISTS "Doctors and admins manage prescriptions" ON prescriptions;
CREATE POLICY "Doctors and admins manage prescriptions" ON prescriptions
    FOR ALL USING (get_staff_role() IN ('admin', 'doctor'));

DROP POLICY IF EXISTS "Front desk, doctors, admins manage invoices" ON invoices;
CREATE POLICY "Front desk, doctors, admins manage invoices" ON invoices
    FOR ALL USING (get_staff_role() IN ('admin', 'doctor', 'front_desk'));

DROP POLICY IF EXISTS "Admins only read audit logs" ON audit_logs;
CREATE POLICY "Admins only read audit logs" ON audit_logs
    FOR SELECT USING (get_staff_role() = 'admin');
