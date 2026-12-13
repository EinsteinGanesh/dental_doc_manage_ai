-- ============================================================================
-- 006: Clinic Availability, Blocked Slots & Patient Self-Booking
-- Safe to run multiple times (idempotent)
-- ============================================================================

-- Allow 'patient_self_book' as an appointment intake_source
ALTER TYPE intake_source ADD VALUE IF NOT EXISTS 'patient_self_book';

CREATE TABLE IF NOT EXISTS clinic_hours (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    day_of_week INTEGER UNIQUE NOT NULL CHECK (day_of_week >= 0 AND day_of_week <= 6), -- 0=Sun .. 6=Sat
    is_open BOOLEAN NOT NULL DEFAULT TRUE,
    morning_start TIME NOT NULL DEFAULT '09:30',
    morning_end TIME NOT NULL DEFAULT '13:30',
    evening_start TIME NOT NULL DEFAULT '16:30',
    evening_end TIME NOT NULL DEFAULT '20:30',
    slot_duration_mins INTEGER NOT NULL DEFAULT 30 CHECK (slot_duration_mins >= 10 AND slot_duration_mins <= 120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS blocked_slots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (end_time > start_time)
);

CREATE INDEX IF NOT EXISTS idx_blocked_slots_range ON blocked_slots(start_time, end_time);

-- Pre-seed Mon (1) - Sat (6) open, Sun (0) closed
INSERT INTO clinic_hours (day_of_week, is_open, morning_start, morning_end, evening_start, evening_end, slot_duration_mins)
VALUES
    (0, FALSE, '09:30', '13:30', '16:30', '20:30', 30),
    (1, TRUE,  '09:30', '13:30', '16:30', '20:30', 30),
    (2, TRUE,  '09:30', '13:30', '16:30', '20:30', 30),
    (3, TRUE,  '09:30', '13:30', '16:30', '20:30', 30),
    (4, TRUE,  '09:30', '13:30', '16:30', '20:30', 30),
    (5, TRUE,  '09:30', '13:30', '16:30', '20:30', 30),
    (6, TRUE,  '09:30', '13:30', '16:30', '20:30', 30)
ON CONFLICT (day_of_week) DO NOTHING;

-- RLS & Service Role Grants
ALTER TABLE clinic_hours ENABLE ROW LEVEL SECURITY;
ALTER TABLE blocked_slots ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Anyone can read clinic hours" ON clinic_hours;
CREATE POLICY "Anyone can read clinic hours" ON clinic_hours
    FOR SELECT USING (TRUE);

DROP POLICY IF EXISTS "Active staff can manage clinic hours" ON clinic_hours;
CREATE POLICY "Active staff can manage clinic hours" ON clinic_hours
    FOR ALL USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Active staff can manage blocked slots" ON blocked_slots;
CREATE POLICY "Active staff can manage blocked slots" ON blocked_slots
    FOR ALL USING (get_staff_role() IS NOT NULL);

GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
