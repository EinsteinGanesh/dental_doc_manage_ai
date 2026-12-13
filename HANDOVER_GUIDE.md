# 🦷 Dental Hospital AI — Clinic Handover Guide (English & தமிழ்)

## Live System Links / நேரடி இணையதள முகவரிகள்
- **Clinic Web App (Staff / Doctor):** https://dental-doc-manage-ai.vercel.app
- **Patient Self-Booking Page (Share with Patients):** https://dental-doc-manage-ai.vercel.app/book
- **Backend API:** https://dental-hospital-api.onrender.com

---

## PART 1: Doctor Guide (Dr. Premnath) — English

### 1. Daily Login & Security
- Open **https://dental-doc-manage-ai.vercel.app/login** and sign in with your registered email & password.
- All patient records, allergies, prescriptions, and financial data are hosted in **Supabase Mumbai (`ap-south-1`)** with Role-Based Access Control and audit logging (DPDP Act compliant).

### 2. Doctor Dashboard (`/doctor`)
- **Clinical & Calendar Tab:**
  - View the **30-minute Day-View Calendar** (`09:30 AM – 01:30 PM` Morning, `04:30 PM – 08:30 PM` Evening) or switch to **List View**.
  - **Allergy & Condition Alerts:** Patients with Penicillin allergy, Diabetes, or Hypertension show red/amber warning badges (`⚠️ penicillin`, `⚠️ diabetes`).
  - **Quick Book / Block Time:** Click any empty time slot to book a walk-in or block a slot (`🚫 Block Time / Holiday`) so patients cannot book during leave or lunch.
  - **Safety-Checked Prescriptions:** Type a medicine and click **Check & Add**. If the patient has a conflicting allergy/condition (e.g. `Penicillin` allergy + `Amoxicillin`), the system blocks it with a **RED ALERT** and suggests a safe alternative.
  - **Billing:** Enter Total Bill, Paid Amount, and Payment Mode (`UPI` / `Cash` / `Card`) and click **Save Clinical Visit & Billing**.
- **Finance & Cash Flow (Tax PDF) Tab:**
  - View **Today's Collection** (automatically resets daily at midnight IST), **This Month's Collection**, **Expenses**, and **Net Cash Flow**.
  - Record clinic expenses (`Hospital Rent`, `Electricity`, `Dental Lab`, `Nurse Salary`, `Medicine Purchase`, `Other`).
  - Select **This Month**, **Last Month**, **FY 2026–27 (Apr–Mar)**, or a custom date range and click **📄 Download Cash Flow PDF** for CA / tax filing.

### 3. Patients, Follow-Ups & Lab (`/patients` & `/lab`)
- **`/patients`:** Search any patient by name/phone, view full history, and record a treatment (`Root Canal`, `Braces Adjustment`, `Scaling`, `Crown Fitting`). The system automatically calculates the next sitting date and schedules Tamil WhatsApp reminders (`24h_before`, `2h_before`, or `6_month_recall`).
- **`/lab`:** Track Crown/Bridge/Denture lab orders, see **OVERDUE** alerts, ping labs via WhatsApp (`✅ Ready` / `⏳ +2 Days`), and click **📦 Received & Notify** to message the patient with a **📅 Book Fitting** button.

### 4. Doctor WhatsApp Access (Voice or Text)
- **8:00 AM IST Morning Digest:** Automatically sent to your WhatsApp every morning with today's patient count, high-risk allergy alerts, and collections.
- **Ask Anytime on WhatsApp:**
  - *"இன்னைக்கு மொத்த வசூல் எவ்வளவு?"* (Today's total sales & Cash/UPI/Card split)
  - *"இன்னைக்கு எத்தனை appointment இருக்கு?"* (Today's appointment list)
  - *"இன்னைக்கு clinic summary அனுப்பு"* (Full clinic report + low-stock alerts)

---

## பகுதி 2: மருத்துவர் வழிகாட்டி (Dr. Premnath) — தமிழ்

1. **உள்நுழைவு (`/login`):** `https://dental-doc-manage-ai.vercel.app/login` பக்கத்தில் உங்கள் மின்னஞ்சல் மற்றும் கடவுச்சொல் கொண்டு உள்நுழையவும்.
2. **தினசரி காலண்டர் & சிகிச்சை (`/doctor`):**
   - **30-நிமிட காலண்டரில்** அன்றைய நோயாளிகள், **சிவப்பு அலர்ஜி எச்சரிக்கைகள்** (`⚠️ penicillin`, `⚠️ diabetes`) அனைத்தையும் பார்க்கலாம்.
   - காலி நேரத்தை அழுத்தி **Quick Book** செய்யலாம் அல்லது **Block Time** மூலம் விடுமுறை / ஓய்வு நேரத்தை பூட்டலாம்.
   - மருந்து எழுதும் போது **Check & Add** அழுத்தினால், அலர்ஜி/சுகர்/BP முரண்பாடு இருந்தால் உடனடியாக **சிவப்பு எச்சரிக்கை** காட்டும்.
3. **வருமானம், செலவு & வரி PDF (`Finance & Cash Flow`):**
   - **இன்றைய வசூல்** (நள்ளிரவு 12 மணிக்கு தானாக 0 ஆகும்), **மாதாந்திர வசூல்**, **மருத்துவமனை செலவுகள்** மற்றும் **நிகர லாபம்** பார்க்கலாம்.
   - **📄 Download Cash Flow PDF** அழுத்தி CA / வரி கணக்கிற்கான PDF பதிவிறக்கம் செய்யலாம்.
4. **தொடர் சிகிச்சைகள் & லேப் (`/patients`, `/lab`):**
   - Root Canal / Braces / Scaling பதிவு செய்தவுடன் அடுத்த Sitting-க்கான **தமிழ் WhatsApp நினைவூட்டல்** தானாக அனுப்பப்படும்.
   - லேப் வேலை வந்தவுடன் **📦 Received & Notify** அழுத்தினால் நோயாளிக்கு **Book Fitting** பட்டனுடன் தகவல் செல்லும்.

---

## PART 3: Nurse & Front-Desk Guide (Kaliselvi) — தமிழ் & English

### 1. WhatsApp குரல் பதிவு (Voice Notes — தட்டச்சு தேவையில்லை)
உங்கள் WhatsApp-ல் இருந்து மருத்துவமனை எண்ணுக்குத் தமிழ் அல்லது Tanglish-ல் Voice Note அனுப்பலாம்:
- **புதிய நோயாளி & நேரம் பதிவு (Booking):**
  > *"நாளை காலை 11 மணிக்கு ரமேஷ், போன் 9876543210, வயசு 45, பல் வலி, சுகர் இருக்கு, பென்சிலின் அலர்ஜி"*
  *(Bot திருப்பி அனுப்பும் தகவலைச் சரிபார்த்து **`✅ சரி / Confirm`** பட்டனை அழுத்தவும்.)*
- **கட்டணம் வசூல் (Fees Received — ஒருவர் அல்லது பலர்):**
  > *"இன்னைக்கு கணேசன் 500 ரூபாய் UPI-ல கொடுத்தார்"*
  > *(அல்லது)* *"கணேசன் 8000, தனுஷ் 3000, அருள் 6000 கொடுத்தாங்க"*
- **மருந்து இருப்பு (Medicine Stock Received / Given):**
  > வரவு: *"Amoxicillin 500mg 50 tablets வந்துடுச்சு"*
  > வழங்கியது: *"பேராசிட்டமால் 650, 100 டேப்லெட் கொடுத்திருக்கோம்"*
- **மருத்துவமனை செலவு (Clinic Expenses):**
  > *"ஹாஸ்பிட்டல் ரென்ட் 20000 ரூபாய்"* / *"EB bill 3500 UPI"*

### 2. வரவேற்பு டேப்லெட் (`/`) — Front-Desk Check-In / Check-Out
- **உள்ளே (Check-In):** நோயாளி வந்தவுடன் பச்சை நிற **உள்ளே** பட்டனை அழுத்தவும்.
- **சிகிச்சை (In Chair) → பில்லிங் (Billing) → வெளியே (Check-Out):** நோயாளி செல்லும் போது **வெளியே** பட்டனை அழுத்தவும்.
- **✕ நீக்குதல்:** தேவையில்லாத பதிவை நீக்க கார்டின் வலது மேல் மூலையில் உள்ள **`✕`** பட்டனை அழுத்தவும்.
- **டேப்லெட் App போல் சேமிக்க:** Chrome-ல் `https://dental-doc-manage-ai.vercel.app` திறந்து **⋮ → Add to Home Screen** அழுத்தவும்.

### 3. மருந்து இருப்பு (`/inventory`)
- குறைந்த இருப்பு உள்ள மருந்துகளுக்கு மேலே சிவப்பு எச்சரிக்கை வரும்.
- **📲 WhatsApp Supplier** அழுத்தினால் சப்ளையருக்கு நேரடியாக ஆர்டர் மெசேஜ் திறக்கும்.

---

## PART 4: Admin Notes (Before Full Clinic Go-Live)
1. **WhatsApp Permanent Token:** Currently using Meta's temporary/test setup (`+1 (555) 159-3743`). Before handing over to real patients, connect your clinic's official WhatsApp number in Meta Business Suite and create a **Never-Expiring System User Token** in Render's `WHATSAPP_ACCESS_TOKEN` env var.
2. **Cron Monitoring (`cron-job.org`):** Keep the 3 free jobs active (`/health` every 10 mins 9 AM–9 PM IST, `/api/v1/reminders/run-due` every 15 mins, `/api/v1/doctor/send-morning-digest` daily 8:00 AM IST).
