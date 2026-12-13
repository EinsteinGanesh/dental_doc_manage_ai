-- ============================================================================
-- 005: Lightweight Dental Lab Tracker & Dental Labs Directory
-- Safe to run multiple times (idempotent)
-- ============================================================================

CREATE TABLE IF NOT EXISTS dental_labs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT UNIQUE NOT NULL,
    whatsapp_number TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lab_orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    lab_id UUID REFERENCES dental_labs(id) ON DELETE SET NULL,
    item_type TEXT NOT NULL, -- e.g., 'Crown', 'Bridge', 'Denture', 'Aligner'
    lab_name TEXT NOT NULL,
    lab_whatsapp TEXT,
    sent_date DATE NOT NULL DEFAULT CURRENT_DATE,
    expected_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'sent_to_lab' CHECK (status IN ('sent_to_lab', 'received', 'fitted')),
    received_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE lab_orders ADD COLUMN IF NOT EXISTS lab_id UUID REFERENCES dental_labs(id) ON DELETE SET NULL;
ALTER TABLE lab_orders ADD COLUMN IF NOT EXISTS lab_whatsapp TEXT;

CREATE INDEX IF NOT EXISTS idx_lab_orders_status ON lab_orders(status, expected_date);

-- RLS & Service Role Grants
ALTER TABLE dental_labs ENABLE ROW LEVEL SECURITY;
ALTER TABLE lab_orders ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Active staff can manage dental labs" ON dental_labs;
CREATE POLICY "Active staff can manage dental labs" ON dental_labs
    FOR ALL USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Active staff can manage lab orders" ON lab_orders;
CREATE POLICY "Active staff can manage lab orders" ON lab_orders
    FOR ALL USING (get_staff_role() IS NOT NULL);

GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
