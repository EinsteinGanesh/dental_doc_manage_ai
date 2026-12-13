-- ============================================================================
-- 003: Multi-Sitting Treatment Plans & Automated Tamil WhatsApp Reminders
-- Safe to run multiple times (idempotent)
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE treatment_plan_status AS ENUM ('active', 'completed', 'dropped');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE reminder_type AS ENUM ('24h_before', '2h_before', '6_month_recall');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE reminder_status AS ENUM ('pending', 'sent', 'confirmed', 'reschedule_requested', 'failed');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS treatment_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    treatment_type TEXT NOT NULL, -- e.g., 'Root Canal', 'Braces Adjustment', 'Scaling', 'Crown Fitting'
    total_sittings INTEGER NOT NULL DEFAULT 1 CHECK (total_sittings >= 1),
    completed_sittings INTEGER NOT NULL DEFAULT 1 CHECK (completed_sittings >= 0),
    status treatment_plan_status NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_treatment_plans_patient ON treatment_plans(patient_id);

CREATE TABLE IF NOT EXISTS follow_up_reminders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    treatment_plan_id UUID REFERENCES treatment_plans(id) ON DELETE SET NULL,
    appointment_id UUID NOT NULL REFERENCES appointments(id) ON DELETE CASCADE,
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    scheduled_for TIMESTAMPTZ NOT NULL,
    reminder_type reminder_type NOT NULL,
    status reminder_status NOT NULL DEFAULT 'pending',
    message_payload TEXT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_follow_up_due ON follow_up_reminders(status, scheduled_for);

-- RLS & Service Role Grants
ALTER TABLE treatment_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE follow_up_reminders ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Active staff can manage treatment plans" ON treatment_plans;
CREATE POLICY "Active staff can manage treatment plans" ON treatment_plans
    FOR ALL USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Active staff can manage follow up reminders" ON follow_up_reminders;
CREATE POLICY "Active staff can manage follow up reminders" ON follow_up_reminders
    FOR ALL USING (get_staff_role() IS NOT NULL);

GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
