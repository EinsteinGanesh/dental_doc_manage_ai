# Production Cloud Deployment Guide (Render + Vercel + Supabase)

## 1. Supabase Database & Auth (`ap-south-1` Mumbai — DPDP Act Compliance)
1. Ensure your Supabase project is hosted in **Mumbai (`ap-south-1`)**.
2. Open **SQL Editor → New query** and run all 7 migrations in order (`001` through `007`):
   - `supabase/migrations/001_initial_schema.sql`
   - `supabase/migrations/002_medicine_inventory.sql`
   - `supabase/migrations/003_follow_up_reminders.sql`
   - `supabase/migrations/004_treatment_protocols.sql`
   - `supabase/migrations/005_lab_orders.sql`
   - `supabase/migrations/006_clinic_availability.sql`
   - `supabase/migrations/007_clinic_expenses.sql`
3. Create staff accounts in **Authentication → Users → Add user**, and add their matching rows in `staff_profiles` (`admin`, `doctor`, `nurse`, `front_desk`).

---

## 2. Push Latest Code to GitHub
```powershell
cd C:\Users\User\.gemini\antigravity\scratch\dental-hospital-ai
git add -A
git commit -m "Prepare production deployment (Render + Vercel)"
git push origin main
```

---

## 3. Deploy Backend on Render (`backend/` via `render.yaml`)
1. Go to [dashboard.render.com](https://dashboard.render.com) → **New → Blueprint** and connect your GitHub repo (`EinsteinGanesh/dental_doc_manage_ai`).
2. Render reads `render.yaml` and creates:
   - **`dental-hospital-api`** (FastAPI Web Service, `healthCheckPath: /health`)
   - **`dental-hospital-reminders-cron`** (runs every 15 minutes `*/15 * * * *` calling `POST /api/v1/reminders/run-due` with `X-Cron-Secret`)
3. Fill in the secret environment variables in Render (see `backend/.env.example`):
   - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`
   - `GEMINI_API_KEY`, `SARVAM_API_KEY`
   - `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `DOCTOR_WHATSAPP_PHONE`
   - `ALLOWED_ORIGINS=http://localhost:3000,https://*.vercel.app` (and your custom domain if any)
   - `CRON_SECRET` (copy the generated value from `dental-hospital-api` into `dental-hospital-reminders-cron`)
   - `REQUIRE_AUTH=true`

---

## 4. Deploy Frontend on Vercel (`frontend/`)
1. Go to [vercel.com/new](https://vercel.com/new) and import `EinsteinGanesh/dental_doc_manage_ai`.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variables (from `frontend/.env.example`):
   - `NEXT_PUBLIC_API_URL=https://<your-render-service>.onrender.com`
   - `NEXT_PUBLIC_SUPABASE_URL=https://<your-project>.supabase.co`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY=<your-supabase-anon-key>`
4. Click **Deploy**.

---

## 5. Switch Meta WhatsApp Webhook to Production
1. In Meta for Developers → **WhatsApp → Configuration → Webhook → Edit**:
   - **Callback URL:** `https://<your-render-service>.onrender.com/api/v1/webhooks/whatsapp`
   - **Verify Token:** `<your WHATSAPP_VERIFY_TOKEN>`
2. Click **Verify and save** and confirm **`messages`** is subscribed under **Manage**.
3. *(Recommended)* Replace the 24-hour temporary token with a **Never-Expiring System User Token** in Meta Business Settings.
