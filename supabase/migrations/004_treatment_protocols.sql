-- ============================================================================
-- 004: Treatment Protocols & Automated Next-Sitting Scheduling
-- Safe to run multiple times (idempotent)
-- ============================================================================

CREATE TABLE IF NOT EXISTS treatment_protocols (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    treatment_name TEXT UNIQUE NOT NULL,
    default_sittings INTEGER NOT NULL DEFAULT 1 CHECK (default_sittings >= 1),
    next_sitting_days INTEGER NOT NULL DEFAULT 7 CHECK (next_sitting_days >= 1),
    tamil_label TEXT NOT NULL,
    auto_schedule_next BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Extend treatment_plans with clinical_notes and next_recommended_date
ALTER TABLE treatment_plans ADD COLUMN IF NOT EXISTS clinical_notes TEXT;
ALTER TABLE treatment_plans ADD COLUMN IF NOT EXISTS next_recommended_date TIMESTAMPTZ;

-- Seed standard dental hospital treatment protocols
INSERT INTO treatment_protocols (treatment_name, default_sittings, next_sitting_days, tamil_label, auto_schedule_next)
VALUES
    ('Root Canal', 3, 5, 'ரூட் கனால்', TRUE),
    ('Braces Adjustment', 12, 30, 'பல் கிளிப்', TRUE),
    ('Scaling', 1, 180, 'பல் சுத்தம்', TRUE),
    ('Crown Fitting', 2, 7, 'பல் கிரவுன்', TRUE),
    ('Tooth Extraction', 2, 7, 'பல் எடுத்தல்', TRUE)
ON CONFLICT (treatment_name) DO NOTHING;

-- RLS & Service Role Grants
ALTER TABLE treatment_protocols ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Active staff can read treatment protocols" ON treatment_protocols;
CREATE POLICY "Active staff can read treatment protocols" ON treatment_protocols
    FOR SELECT USING (get_staff_role() IS NOT NULL);

GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
