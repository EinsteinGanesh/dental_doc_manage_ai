# ₹0 Free 15-Day Cloud Pilot Deployment Guide
*(Render Free + Vercel Hobby + Supabase Free + cron-job.org)*

---

## 1. Supabase Free (`ap-south-1` Mumbai — DPDP Act Compliance)
1. Ensure your Supabase project is in **Mumbai (`ap-south-1`)**.
2. In **SQL Editor → New query**, run migrations **`001` through `007`** in order:
   - `supabase/migrations/001_initial_schema.sql`
   - `supabase/migrations/002_medicine_inventory.sql`
   - `supabase/migrations/003_follow_up_reminders.sql`
   - `supabase/migrations/004_treatment_protocols.sql`
   - `supabase/migrations/005_lab_orders.sql`
   - `supabase/migrations/006_clinic_availability.sql`
   - `supabase/migrations/007_clinic_expenses.sql`
3. Create **Doctor & Nurse accounts** in **Authentication → Users → Add user**, then insert their matching rows in **Table Editor → `staff_profiles`** (`id`, `full_name`, `role` = `doctor` or `nurse`, `phone`).

---

## 2. Backend on Render Free (`backend/` via `render.yaml`)
1. Go to [dashboard.render.com](https://dashboard.render.com) → **New → Blueprint** → connect `EinsteinGanesh/dental_doc_manage_ai`.
2. Render creates **`dental-hospital-api`** on **`plan: free`** (`₹0`).
3. Fill in the secret environment variables (see `backend/.env.example`):
   - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`
   - `GEMINI_API_KEY`, `SARVAM_API_KEY`
   - `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `DOCTOR_WHATSAPP_PHONE`
   - `ALLOWED_ORIGINS=http://localhost:3000,https://*.vercel.app`
   - `REQUIRE_AUTH=true`
4. Copy the auto-generated `CRON_SECRET` from Render's Environment tab (you'll paste it into `cron-job.org` below) and note your Render URL: `https://<your-render-app>.onrender.com`.

---

## 3. Frontend on Vercel Hobby (`frontend/`)
1. Go to [vercel.com/new](https://vercel.com/new) → import `EinsteinGanesh/dental_doc_manage_ai`.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variables (from `frontend/.env.example`):
   - `NEXT_PUBLIC_API_URL=https://<your-render-app>.onrender.com`
   - `NEXT_PUBLIC_SUPABASE_URL=https://<your-project>.supabase.co`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY=<your-anon-key>`
4. Click **Deploy**.
5. **Clinic Tablet Setup:** Open the Vercel URL in Chrome on the front-desk tablet → tap **⋮ → Add to Home Screen** (uses `manifest.json` for full-screen app mode).

---

## 4. Free Automation & Keep-Awake on `cron-job.org` (₹0)
Create a free account at [cron-job.org](https://cron-job.org) and add these 3 jobs:

1. **Job 1 — Keep-Awake Ping (prevents Render Free 15-min sleep during clinic hours):**
   - **URL:** `https://<your-render-app>.onrender.com/health`
   - **Method:** `GET`
   - **Schedule:** Every **10 minutes** (`*/10 9-21 * * *` in `Asia/Kolkata`)

2. **Job 2 — Multi-Sitting Follow-Up Reminders:**
   - **URL:** `https://<your-render-app>.onrender.com/api/v1/reminders/run-due`
   - **Method:** `POST`
   - **Header:** `X-Cron-Secret: <your-CRON_SECRET>`
   - **Schedule:** Every **15 minutes** (`*/15 * * * *` in `Asia/Kolkata`)

3. **Job 3 — Doctor Morning WhatsApp Digest:**
   - **URL:** `https://<your-render-app>.onrender.com/api/v1/doctor/send-morning-digest`
   - **Method:** `POST`
   - **Schedule:** Daily at **08:00 AM** (`0 8 * * *` in `Asia/Kolkata`)

---

## 5. Meta WhatsApp Cloud API Webhook Switchover
1. Open Meta for Developers → **WhatsApp → Configuration → Webhook → Edit**:
   - **Callback URL:** `https://<your-render-app>.onrender.com/api/v1/webhooks/whatsapp`
   - **Verify Token:** `<your WHATSAPP_VERIFY_TOKEN>`
2. Click **Verify and save** and confirm **`messages`** is subscribed under **Manage**.
