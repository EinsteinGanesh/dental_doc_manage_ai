-- ============================================================================
-- 007: Clinic Expenses & Invoice Performance Index for Cash Flow / Tax Reports
-- Safe to run multiple times (idempotent)
-- ============================================================================

CREATE TABLE IF NOT EXISTS clinic_expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    expense_date DATE NOT NULL DEFAULT CURRENT_DATE,
    category TEXT NOT NULL CHECK (
        category IN (
            'hospital_rent',
            'electricity',
            'dental_lab',
            'nurse_salary',
            'medicine_purchase',
            'equipment_maintenance',
            'other'
        )
    ),
    description TEXT NOT NULL DEFAULT '',
    amount NUMERIC(12, 2) NOT NULL CHECK (amount >= 0),
    payment_mode TEXT NOT NULL DEFAULT 'UPI' CHECK (payment_mode IN ('Cash', 'UPI', 'Bank Transfer', 'Card')),
    vendor_name TEXT,
    recorded_by UUID REFERENCES staff_profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_clinic_expenses_date ON clinic_expenses(expense_date);
CREATE INDEX IF NOT EXISTS idx_invoices_created_at ON invoices(created_at);

-- RLS & Service Role Grants
ALTER TABLE clinic_expenses ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Doctors and admins manage clinic expenses" ON clinic_expenses;
CREATE POLICY "Doctors and admins manage clinic expenses" ON clinic_expenses
    FOR ALL USING (get_staff_role() IN ('admin', 'doctor'));

GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
