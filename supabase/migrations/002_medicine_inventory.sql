-- ============================================================================
-- 002: Medicine Stock List, Inventory & Low-Stock Supplier Notifications
-- Safe to run multiple times (idempotent)
-- ============================================================================

CREATE TABLE IF NOT EXISTS suppliers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    phone TEXT,
    email TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS medicine_inventory (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    medicine_name TEXT UNIQUE NOT NULL,
    category TEXT NOT NULL DEFAULT 'antibiotic', -- antibiotic, analgesic, anesthetic, antiseptic, consumable
    unit TEXT NOT NULL DEFAULT 'tablets',        -- tablets, vials, bottles, boxes
    current_stock INTEGER NOT NULL DEFAULT 0 CHECK (current_stock >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 20 CHECK (reorder_level >= 0),
    supplier_id UUID REFERENCES suppliers(id) ON DELETE SET NULL,
    last_restocked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

DO $$ BEGIN
    CREATE TYPE restock_status AS ENUM ('open', 'ordered', 'resolved');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS restock_notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    medicine_id UUID NOT NULL REFERENCES medicine_inventory(id) ON DELETE CASCADE,
    supplier_id UUID REFERENCES suppliers(id) ON DELETE SET NULL,
    current_stock INTEGER NOT NULL,
    reorder_level INTEGER NOT NULL,
    message_en TEXT NOT NULL,
    message_ta TEXT NOT NULL,
    status restock_status NOT NULL DEFAULT 'open',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_restock_notifications_status ON restock_notifications(status);

-- Seed initial dental hospital medicine stock
INSERT INTO medicine_inventory (medicine_name, category, unit, current_stock, reorder_level)
VALUES
    ('Amoxicillin 500mg', 'antibiotic', 'tablets', 120, 30),
    ('Azithromycin 500mg', 'antibiotic', 'tablets', 12, 20),
    ('Paracetamol 650mg', 'analgesic', 'tablets', 200, 40),
    ('Ibuprofen 400mg', 'analgesic', 'tablets', 85, 25),
    ('Lidocaine 2% + Epinephrine', 'anesthetic', 'vials', 8, 15),
    ('Chlorhexidine Mouthwash', 'antiseptic', 'bottles', 30, 10)
ON CONFLICT (medicine_name) DO NOTHING;

-- Seed initial low-stock notifications for items already at or below reorder_level
INSERT INTO restock_notifications (medicine_id, current_stock, reorder_level, message_en, message_ta, status)
SELECT
    m.id,
    m.current_stock,
    m.reorder_level,
    'LOW STOCK: ' || m.medicine_name || ' (' || m.current_stock || ' ' || m.unit || ' left, reorder at ' || m.reorder_level || '). Restock from supplier.',
    'குறைந்த இருப்பு: ' || m.medicine_name || ' (' || m.current_stock || ' ' || m.unit || ' மட்டுமே உள்ளது). சப்ளையரிடம் ஆர்டர் செய்யவும்.',
    'open'
FROM medicine_inventory m
WHERE m.current_stock <= m.reorder_level
  AND NOT EXISTS (
      SELECT 1 FROM restock_notifications n
      WHERE n.medicine_id = m.id AND n.status IN ('open', 'ordered')
  );

-- RLS & Service Role Grants
ALTER TABLE suppliers ENABLE ROW LEVEL SECURITY;
ALTER TABLE medicine_inventory ENABLE ROW LEVEL SECURITY;
ALTER TABLE restock_notifications ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Active staff can manage suppliers" ON suppliers;
CREATE POLICY "Active staff can manage suppliers" ON suppliers
    FOR ALL USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Active staff can manage medicine inventory" ON medicine_inventory;
CREATE POLICY "Active staff can manage medicine inventory" ON medicine_inventory
    FOR ALL USING (get_staff_role() IS NOT NULL);

DROP POLICY IF EXISTS "Active staff can manage restock notifications" ON restock_notifications;
CREATE POLICY "Active staff can manage restock notifications" ON restock_notifications
    FOR ALL USING (get_staff_role() IS NOT NULL);

GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
