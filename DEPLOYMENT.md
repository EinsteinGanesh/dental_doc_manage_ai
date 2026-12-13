# Deployment & Production Checklist (India DPDP Act Compliance)

## 1. Database (Supabase — `ap-south-1` Mumbai)
- Ensure your Supabase project is hosted in **Mumbai (`ap-south-1`)**.
- Run both migrations in **SQL Editor**:
  1. `supabase/migrations/001_initial_schema.sql`
  2. `supabase/migrations/002_medicine_inventory.sql`
- Create staff accounts in **Authentication → Users** and add their matching rows in `staff_profiles` (`doctor`, `nurse`, `front_desk`, `admin`).

## 2. Backend (FastAPI on Render / Railway — Singapore or Mumbai)
- Root directory: `backend/` (uses `backend/Dockerfile`).
- Required Environment Variables:
  - `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`
  - `SARVAM_API_KEY`, `SARVAM_STT_MODEL=saaras:v2`
  - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`
  - `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`
  - `DOCTOR_WHATSAPP_PHONE`
  - `CORS_ORIGINS=https://your-frontend.vercel.app`
  - `REQUIRE_AUTH=true` (enforces JWT auth in production)

## 3. Frontend (Next.js on Vercel)
- Root directory: `frontend/`
- Environment Variables:
  - `NEXT_PUBLIC_API_URL=https://your-backend.onrender.com`
  - `NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co`
  - `NEXT_PUBLIC_SUPABASE_ANON_KEY=your_anon_key`

## 4. WhatsApp Business API & 8:00 AM IST Morning Digest
- Set Meta / Interakt / AiSensy Webhook URL to:
  `https://your-backend.onrender.com/api/v1/webhooks/whatsapp`
- Schedule a daily cron job (e.g. Render Cron or GitHub Actions at `02:30 UTC` = `08:00 AM IST`) to call:
  `POST https://your-backend.onrender.com/api/v1/doctor/send-morning-digest`
