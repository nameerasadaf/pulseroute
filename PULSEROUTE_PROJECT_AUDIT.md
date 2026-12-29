# PULSEROUTE — Existing Project Audit & Production Architecture Review

**Audit Date:** 20 December 2026  
**Workspace Inspected:** `/home/sadaf/pulseroute`  
**Audit Scope:** Full read-only inspection of frontend, backend, data store, schema, dependencies, security, accessibility, responsiveness, offline/PWA readiness, and geographic coverage.  
**Modifications Made During Audit:** **None.** Zero existing files were edited, deleted, renamed, or refactored, and no packages or migrations were executed.

> **Executive Summary:** The existing repository is a well-structured, clean **7,528-line** full-stack **demo prototype** built on **React 18 + Vite 6 + Tailwind CSS 3 + Leaflet** and **Python FastAPI + JSON file store**. It is **technically suitable to keep and evolve** into the production PULSEROUTE platform. However, it is **not production-ready** today: it uses **Bengaluru (Karnataka)** simulated data rather than **Hyderabad (Telangana)**, lacks real authentication/authorization enforcement on backend endpoints, has no PWA/offline capabilities, lacks Family Circle, Emergency QR, PULSE CARE (video/pharmacy/labs), PULSE AFFORD (PM-JAY / Aarogyasri / insurance / cost comparison), Ambulance Crew portal, Pharmacy portal, and multilingual voice input.

---

## Classification Legend

Every feature in this audit is strictly classified using these five states:

| Label | Meaning |
|-------|---------|
| **Already working** | Implemented end-to-end in code against real local logic/persistence with no fake claim. |
| **Partially implemented** | Core UI or API exists, but incomplete, missing persistence/sync, missing validation, or restricted to single-device demo behavior. |
| **Simulated** | Works visually/interactively using hardcoded fictional data, local state, or synthetic responses — **not** backed by a live real-world integration. |
| **Missing** | Not present in the repository at all. |
| **Requires external provider or regulatory approval** | Cannot be built purely in app code; depends on licensed APIs, government gateways, clinical partnerships, or statutory compliance. |

---

## A. Existing Project Architecture

### A.1 Repository Structure (29 Source Files, 7,528 Lines)

| Path | Lines | Role |
|------|-------|------|
| `README.md` | — | Prototype setup instructions and disclaimer |
| `backend/requirements.txt` | 5 | `fastapi==0.115.6`, `uvicorn==0.34.0`, `pydantic==2.10.4`, `python-dotenv==1.0.1`, `httpx==0.28.1` |
| `backend/.env.example` | — | Template env vars (`PORT`, `CORS_ORIGINS`, `GEMINI_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `DEMO_MODE`) |
| `backend/main.py` | 614 | FastAPI REST API, Pydantic request schemas, file-backed store (`backend/data/store.json`) with process-local `threading.Lock()` |
| `backend/matching.py` | 233 | Weighted clinical suitability hospital matching engine (Haversine × 1.32 road multiplier) |
| `backend/assistant.py` | 151 | Optional Gemini API (`gemini-2.0-flash`) wrapper + deterministic local demo assistant |
| `backend/seed_data.py` | 740 | Fictional Bengaluru hospitals (10), doctors (6), users (4), emergency requests (3), ambulance (1), notifications (3), e-Rx (1), appointments (1), docs (2) |
| `backend/data/store.json` | 1,078 | Auto-generated JSON persistence snapshot (runtime mutable state) |
| `supabase/schema.sql` | 146 | Optional PostgreSQL schema draft (5 tables, partial RLS — **not wired** to backend or frontend) |
| `frontend/package.json` | — | `react@18.3.1`, `react-dom@18.3.1`, `react-router-dom@7.1.1`, `lucide-react@0.469.0`, `leaflet@1.9.4`, `vite@6.0.7`, `tailwindcss@3.4.17` |
| `frontend/vite.config.js` | — | Dev server proxy `/api` → `http://127.0.0.1:8000` |
| `frontend/index.html` | 28 | Loads Google Fonts + Leaflet CSS from `unpkg.com` CDN (**no local font/CSS fallback for offline**) |
| `frontend/tailwind.config.js` | — | Navy / Medical Blue / Teal / Red palette, `Inter` + `Plus Jakarta Sans` + `JetBrains Mono` |
| `frontend/src/index.css` | — | Utility component classes (`.btn-*`, `.card`, `.input-field`, `.badge`), Leaflet overrides, keyframes |
| `frontend/src/App.jsx` | 59 | `BrowserRouter` with 10 explicit routes + catch-all `*` → `LandingPage` |
| `frontend/src/context/AppContext.jsx` | 540 | Single monolithic React context handling auth, state, API calls, and `localStorage` fallback |
| `frontend/src/lib/api.js` | 45 | Minimal `fetch()` wrapper with 5s `AbortController` timeout |
| `frontend/src/lib/matching.js` | 198 | Duplicated JS copy of `matching.py` + `localAssistantReply` |
| `frontend/src/data/demoSeed.js` | 738 | Duplicated JS copy of `backend/seed_data.py` |
| `frontend/src/components/*.jsx` | 940 | 8 shared components (`Navbar`, `Footer`, `LeafletMap`, `AssistantDrawer`, `EmergencyDisclaimerBar`, `PulseRouteLogo`, `StatusBadge`, `Toast`) |
| `frontend/src/pages/*.jsx` | 3,070 | 10 page components |

### A.2 Data Flow & Runtime Architecture

```text
Browser (React 18 SPA)
  ├─ AppContext (loads once on mount)
  │    ├─ Calls GET /api/bootstrap (5s timeout)
  │    │    ├─ If FastAPI reachable  ──► backend/main.py ──► backend/data/store.json (threading.Lock)
  │    │    └─ If FastAPI unreachable ──► localStorage ("pulseroute_demo_store_v1") + demoSeed.js
  │    └─ Stores active user JSON in localStorage ("pulseroute_active_user_v1")
  ├─ LeafletMap
  │    ├─ Tiles: https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png (live external internet)
  │    └─ Route: https://router.project-osrm.org/route/v1/driving/... (3.5s timeout → straight/curved dashed fallback)
  └─ Assistant
       └─ POST /api/assistant ──► Gemini 2.0 Flash (if GEMINI_API_KEY set) OR hardcoded reply rules
```

### A.3 Deployment & DevOps Reality

- **Missing:** `Dockerfile`, `docker-compose.yml`, CI/CD (`.github/workflows/`), `vercel.json` / `render.yaml` / `netlify.toml`, `nginx.conf`, Alembic migrations, monitoring/observability (Sentry/OpenTelemetry), automated test suites (`pytest`, `vitest`, `playwright`).
- **Build check observation:** Production Vite bundle (`dist/assets/index-*.js`) is **535.97 kB** (`153.02 kB` gzip) with no route-level code splitting (`React.lazy` not used).
- **Retain vs Replace:** Keep **React + Vite + Tailwind + Leaflet + FastAPI + Pydantic**. Replace JSON file storage with **PostgreSQL + PostGIS (Supabase or managed Postgres)**, replace monolithic `AppContext` with modular API hooks (`TanStack Query`), replace demo auth with real JWT/OIDC + RBAC, and eliminate duplicated backend/frontend seed & matching logic.

### A.4 Geographic Coverage Audit (Critical Mismatch)

| Check | Current State | Required Pilot State |
|-------|---------------|----------------------|
| City / State | **Bengaluru, Karnataka** (100% of hospitals, addresses, presets, speed comments, footer address `MG Road, Bengaluru 560001`) | **Hyderabad, Telangana** (expandable to all Telangana districts & India) |
| Hospital Coordinates | Lat `12.8957–13.0358`, Lng `77.5522–77.7499` (Indiranagar, Koramangala, Whitefield, Jayanagar, Hebbal, Malleshwaram, Rajajinagar, Bannerghatta, Marathahalli, Ashok Nagar) | Hyderabad zones (e.g., Banjara Hills, Jubilee Hills, Somajiguda, Secunderabad, Gachibowli, HITEC City, Begumpet, Malakpet, LB Nagar, Uppal, Kukatpally, Kompally) |
| Hospitals Verified? | **0 verified.** All 10 names are fictional demo entities with `is_simulated: true` | Verified public/private Hyderabad hospitals (e.g., via HFR/ABDM, Telangana Clinical Establishments Registry, hospital onboarding) |
| Regional Health Schemes | None | **Telangana Aarogyasri (Rajiv Aarogyasri)** + **Ayushman Bharat PM-JAY** |
| Languages | English UI only (doctors list languages as display tags) | **Telugu, Hindi, Urdu, English** (with multilingual voice input) |

---

## B. Existing Features and Actual Implementation Status

| Feature Area | Classification | Evidence / Exact Reality |
|--------------|----------------|--------------------------|
| **Clinical suitability ranking logic** | **Already working** (algorithmic) / **Simulated** (data) | `backend/matching.py` computes weighted score out of 100 (Speciality 30, Equipment 20, Facilities 15, Capacity 18, Doctors 9, Travel 8) and enforces a mismatch cap (`<= 41`) so under-equipped nearby clinics rank below capable hospitals. All underlying hospital inputs are simulated. |
| **Explainable match reasons & warnings** | **Already working** | Displays matched/missing specialities, equipment, facilities, capacity, distance notes, and unconfirmed warning badges. |
| **Emergency request creation & validation** | **Partially implemented** | Client checks name & phone; backend validates Pydantic fields. **Gaps:** no idempotency key (duplicate risk on retry), no offline draft queue, ID uses `uuid4().int % 9000 + 1000` (collision risk), no backend auth binding request to real user. |
| **Hospital Accept / Reject workflow** | **Partially implemented** (core flow works in demo) | `POST /api/emergency-requests/{id}/decision` enforces non-empty rejection reason (`400`) and updates patient dashboard + notifications. **Gaps:** no auth/role check on endpoint, no real-time push (requires refresh/re-bootstrap on separate devices), no handover checklist or fallback auto-escalation. |
| **Hospital directory search & filtering** | **Already working** (against simulated data) | Search by name, district, speciality, equipment; filter by speciality dropdown & ICU checkbox. |
| **OpenStreetMap + Leaflet display** | **Already working** (online only) | Renders interactive OSM map with custom ranked pins, popups, and external OSM/Google Maps links. Requires live internet; fails offline. |
| **OSRM route display & ETA** | **Partially implemented** / **Simulated** | Attempts public `router.project-osrm.org` (no SLA, non-traffic-aware); on failure draws a curved 3-point dashed line and uses Haversine × 1.32 at fixed 26 km/h. No shortest vs fastest comparison, no traffic/hazards, no dynamic rerouting. |
| **Ambulance coordination & 6-stage tracking** | **Simulated** | Creates fictional `AMB-SIM-*` units, fictional drivers/EMTs, synthetic midpoint coordinates. Timeline buttons let **any user** click through stages manually. No real EMS/108/fleet integration. |
| **Hospital capacity updates** | **Partially implemented** | Updates beds/ICU/ER/ventilators/doctors/specialities/equipment in `store.json` and immediately affects `/api/match`. **Gaps:** unauthenticated `PATCH`, no staff/nurse breakdown, no data freshness warning UI, no audit trail of who changed counts. |
| **Doctor directory & consultation requests** | **Simulated** | 6 sample doctors; booking saves a `"Requested (Demo)"` appointment. No real schedule engine, no teleconsultation/video, no verification credentials. |
| **Patient medical records & doc upload** | **Partially implemented** / **Simulated** | Hardcoded summary card in `DoctorsRecordsPage.jsx` (lines 134–148). File picker only stores file metadata in ephemeral React state (`localDocs`) — **never uploads bytes**, vanishes on page refresh. |
| **E-Prescription viewer** | **Simulated** | Static sample asthma prescription JSON. No creation workflow, no doctor digital signature, no regulatory compliance. |
| **Notifications & family alerts** | **Simulated** | In-app notifications stored in `store.json`; SMS/WhatsApp alerts are purely text labels (`channel: "sms_sim" | "whatsapp_sim"`). Zero real SMS/WhatsApp/push provider wired. |
| **Smart Assistant** | **Partially implemented** / **Simulated** | Safe non-diagnostic disclaimers + deterministic local responder works offline-ish. Optional Gemini 2.0 Flash API code exists in `backend/assistant.py` but requires `GEMINI_API_KEY` and is **untested / unconfigured**. |
| **Role-based login & access control** | **Simulated** (UI gating only) | Demo passwordless role-switcher; backend issues fake token that is **never validated**. Ordinary callers can hit admin/hospital APIs directly. |
| **Platform Admin overview** | **Partially implemented** | Displays aggregated stats and hospital registry table. Backend check relies on spoofable `?role=platform_admin` query param (`main.py:584`). |
| **112 emergency helpline reference** | **Already working** | Prominent `tel:112` links in top disclaimer bar, footer, emergency form, patient hub, and ambulance page. |
| **Emergency QR, ABHA/ABDM** | **Missing** | Zero code exists. |
| **Family Circle (multi-account + granular perms)** | **Missing** | Only flat string list of emergency contacts on patient profile (`emergency_contacts[]`). |
| **PULSE CARE (video, labs, pharmacy ordering)** | **Missing** | Zero code exists. |
| **PULSE AFFORD (cost estimates, PM-JAY, Aarogyasri, insurance, claims, pharmacy compare)** | **Missing** | Zero code exists. |
| **PULSE LITE (PWA, service worker, offline cache, encrypted local profile, sync states)** | **Missing** | No manifest, no SW, no IndexedDB, no encryption, no `SENT / NOT SENT / PENDING / CONFIRMED` sync state machine. |
| **Multilingual UI & voice input** | **Missing** | English only; zero i18n library, zero Web Speech/STT integration. |
| **Ambulance crew & Pharmacy portals** | **Missing** | No routes, roles, or UI screens exist. |

---

## C. Frontend Screen Inventory

| Route | Component | Lines | Auth Gate (UI) | Status & Notable Issues |
|-------|-----------|-------|----------------|-------------------------|
| `/` | `LandingPage.jsx` | 416 | Public | Polished landing page. **Drift bug:** `SAMPLE_DEMO_SCENARIOS` hardcodes scores (`94`, `95`, `92`) that differ from live matching output (`99`, `97`, `97`). Stats strip shows Bengaluru demo counts (`10`, `1,898`). |
| `/login` | `LoginPage.jsx` | 178 | Public | 4 one-click demo role cards + email/password form. No signup, forgot password, MFA, OTP, or device session list. |
| `/emergency` | `EmergencyMatchPage.jsx` | 642 | Public | Form + category buttons + Bengaluru presets + GPS button + Leaflet map + ranked list + breakdown bars. **Issues:** ignores `?hospitalId=` param; defaults name to `'Aarav Menon'` even when logged out; uses fixed `'user-patient-1'` fallback ID; no multilingual voice input; no offline draft save; no QR/consent. |
| `/patient` | `PatientDashboard.jsx` | 507 | None (defaults to demo patient!) | 6 tabs: Overview, Request History, Medical Profile, Saved Hospitals, Family Contacts, Notifications. **Bugs:** `useState(initialTab)` does not update when `?tab=` changes on same route (navbar bell bug); profile/contacts drafts don't re-sync on user switch; no route auth gate. |
| `/hospitals` | `HospitalsPage.jsx` | 184 | Public | Search, speciality filter, ICU checkbox, toggleable map, card grid. **Issue:** cards hardcode `"Pending Confirmation"` text instead of dynamic status or `"Last updated"` timestamp. |
| `/hospitals/:id` | `HospitalDetailPage.jsx` | 175 | Public | Capacity bars, specialities, facilities, equipment, doctors, map, bookmark. **Issues:** `"Request Emergency Slot"` links to `/emergency` without passing `hospital.id`; no last-updated freshness indicator; no nursing/staff counts; no insurance/Aarogyasri/cost tab. |
| `/hospital-portal` | `HospitalPortalPage.jsx` | 319 | UI gate (`hospital_admin` or `platform_admin`) | KPI strip, incoming requests with Accept / Reject (mandatory reason), capacity editor, staff alerts. **Issues:** no staff/nurse count fields, no request handover checklist, no real-time push alert sound/WebSocket, no pagination/search. |
| `/ambulance` | `AmbulancePage.jsx` | 280 | None | Ambulance (demo) vs Own Transport toggle, 6-stage clickable simulator, crew sample card, tracking map. **Issue:** any anonymous visitor can advance status stages of active ambulances. |
| `/doctors` | `DoctorsRecordsPage.jsx` | 274 | None | 4 tabs: Doctor Directory, Medical Records & Docs, E-Prescription (Demo), Follow-Up Appointments. **Bugs:** Medical Records tab hardcodes `Aarav Menon (42y)`, `O+`, `Penicillin, Shellfish`, `Hypertension, Mild Asthma` (lines 134–148) instead of reading active user; file upload is ephemeral React state only; Doctor role has **no dedicated schedule/queue portal**. |
| `/admin` | `AdminDashboardPage.jsx` | 139 | UI gate (`platform_admin`) | Network KPIs, hospital registry table, requests audit table, Reset Demo Data button. **Issues:** no user/role management, no hospital verification workflow, no audit log viewer, no analytics charts. |
| `*` | `LandingPage.jsx` | — | Public | Catch-all silently renders landing page instead of a 404 page. |

**Global Overlays & Shared Components:**
- `EmergencyDisclaimerBar.jsx` (29 lines) — Always-on 112 bar + prototype disclaimer.
- `Navbar.jsx` (228 lines) — **Bug:** notification bell (line 111) always navigates to `/patient?tab=notifications` regardless of active role.
- `Footer.jsx` (77 lines) — Bengaluru demo address + disclaimer.
- `AssistantDrawer.jsx` (169 lines) — Slide-over chat drawer (`dangerouslySetInnerHTML` with prior HTML escaping).
- `LeafletMap.jsx` (303 lines) — Interactive map (**XSS bug:** unescaped popup HTML string interpolation).
- `StatusBadge.jsx` (52 lines), `PulseRouteLogo.jsx` (54 lines), `Toast.jsx` (28 lines).

**Broken / Missing Navigation Paths:**
- Landing nav links `/#how-it-works`, `/#services`, `/#about`, `/#contact` rely on scrollTimeout (`120ms`).
- No dedicated routes for **Emergency QR**, **Family Circle**, **PULSE CARE (Video/Pharmacy/Labs)**, **PULSE AFFORD (Insurance/Cost/PM-JAY/Aarogyasri)**, **Ambulance Crew Portal**, **Pharmacy Portal**, **Consent & Privacy Settings**, **Device Sessions**, **404 Page**.

---

## D. Backend API Inventory

All routes reside in `backend/main.py` (614 lines). **Zero endpoints validate authentication tokens.**

| Method | Path | Line | Auth Check | Persistence | Classification / Notes |
|--------|------|------|------------|-------------|----------------------|
| `GET` | `/api/health` | 173 | None | N/A | **Already working.** Returns demo/Gemini/Supabase flags. |
| `GET` | `/api/bootstrap` | 184 | **NONE** | Reads `store.json` | **Critical privacy issue:** returns **all** users, requests, ambulances, notifications, Rx, appointments, docs to anyone. |
| `POST` | `/api/auth/login` | 207 | None | Reads `store.json` | **Simulated / Insecure:** plaintext password check skipped if password omitted (`line 215`); role-only passwordless login (`line 219`); fake unsigned token (`demo-token-{id}`). |
| `GET` | `/api/hospitals` | 228 | None | Reads `store.json` | **Simulated** (10 fictional Bengaluru hospitals). Supports `?search=` and `?speciality=`. |
| `GET` | `/api/hospitals/{hospital_id}` | 246 | None | Reads `store.json` | **Simulated.** Returns hospital + affiliated doctors. |
| `PATCH` | `/api/hospitals/{hospital_id}` | 256 | **NONE** | Writes `store.json` | **Critical authz gap:** any caller can alter any hospital's bed/ICU/equipment counts. No `updated_by` audit field. |
| `POST` | `/api/match` | 276 | None | Reads `store.json` | **Already working** (algorithm). Safely passes `accepted_hospital_ids=[]` so new searches never auto-confirm. |
| `GET` | `/api/emergency-requests` | 291 | **NONE** | Reads `store.json` | **Critical privacy gap:** exposes all patients' PHI filtered only by optional query params. |
| `POST` | `/api/emergency-requests` | 302 | **NONE** | Writes `store.json` | **Partially implemented.** ID collision risk (`uuid4().int % 9000 + 1000`); no idempotency key; forces `Pending Hospital Confirmation`. |
| `POST` | `/api/emergency-requests/{id}/decision` | 353 | **NONE** | Writes `store.json` | **Critical authz gap:** anyone can accept/reject any request. Enforces mandatory reason on `reject` (`400`). |
| `GET` | `/api/ambulances` | 399 | **NONE** | Reads `store.json` | **Simulated.** Exposes all ambulance rows. |
| `POST` | `/api/ambulances` | 405 | **NONE** | Writes `store.json` | **Simulated.** Creates fake `AMB-SIM-*` unit. |
| `PATCH` | `/api/ambulances/{amb_id}` | 447 | **NONE** | Writes `store.json` | **Simulated / Unauth:** advances fake status & moves coordinates linearly. |
| `GET` | `/api/doctors` | 495 | None | Reads `store.json` | **Simulated.** Returns 6 fictional doctors. |
| `POST` | `/api/consultations` | 501 | **NONE** | Writes `store.json` | **Simulated.** Also inserts into `appointments`. |
| `GET` | `/api/notifications` | 546 | **NONE** | Reads `store.json` | **Privacy gap:** query-param `?role=` controls visibility. |
| `POST` | `/api/notifications/mark-read` | 555 | **NONE** | Writes `store.json` | **Authz gap.** |
| `POST` | `/api/saved-hospitals/toggle` | 565 | **NONE** | Writes `store.json` | **Design bug:** global single `saved_hospitals` list — not scoped per user! |
| `POST` | `/api/assistant` | 579 | None | None | **Partially implemented.** Calls Gemini if key set; otherwise local rules. No rate limiting or prompt-injection guardrails. |
| `GET` | `/api/admin/overview` | 583 | **Spoofable `?role=`** | Reads `store.json` | **Critical bypass:** `?role=platform_admin` grants full stats to anyone. |
| `POST` | `/api/demo/reset` | 609 | **NONE** | Overwrites `store.json` | **Critical destructive endpoint:** wipes all persisted data unauthenticated. |

**Missing API Domains:** Auth registration/refresh/OTP/MFA/sessions, User profile CRUD, Real file upload (signed URLs), Hospital onboarding/verification, Doctor schedule/availability/e-Rx CRUD, Teleconsultation signaling, Ambulance crew auth & GPS telemetry ingestion, Family Circle invites/permissions/revocation, Consent logs, Emergency QR token issue/verify/revoke, Pharmacy catalog/orders, Insurance/PM-JAY/Aarogyasri/cost estimates/claims, Audit logs, Push notification subscriptions (Web Push/FCM), Offline idempotent sync/batch endpoint, WebSocket/SSE real-time stream.

---

## E. Database and Data-Model Inventory

### E.1 Current Runtime Store (`backend/data/store.json`)

Flat JSON document holding 11 top-level keys (`hospitals`, `doctors`, `users`, `emergency_requests`, `ambulances`, `notifications`, `consultations`, `prescriptions`, `appointments`, `medical_documents`, `saved_hospitals`, `meta`).

- **No ACID transactions**, **no foreign keys**, **no indexes**, **no PostGIS geospatial indexing**, **not multi-process safe** (`threading.Lock` protects only one uvicorn worker), **no encryption at rest**, **no backup/PITR**.

### E.2 Draft Supabase Schema (`supabase/schema.sql` — 146 Lines, Unused)

Defines **only 5 tables** (`profiles`, `hospitals`, `emergency_requests`, `ambulance_requests`, `notifications`):

**Critical bugs / gaps discovered in `schema.sql`:**
1. **Default-deny broken tables:** RLS is enabled on `ambulance_requests` (line 107) and `notifications` (line 108), but **zero RLS policies** are defined for either table — every client query would be blocked.
2. **Missing UPDATE policy:** `emergency_requests` has `SELECT` and `INSERT` policies, but **no `UPDATE` policy** for hospital admins to accept/reject requests.
3. **Weak type integrity:** `emergency_requests.patient_id` and `ambulance_requests.patient_id` are `text` instead of `uuid REFERENCES auth.users(id)`. `profiles.hospital_id` has no FK to `hospitals(id)`.
4. **Missing roles in `profiles.role` check constraint:** Only allows `('patient', 'hospital_admin', 'doctor', 'platform_admin')`. Missing `'family_member'`, `'ambulance_crew'`, `'pharmacy_staff'`, `'lab_staff'`.
5. **Missing 15+ core domain tables:** `doctors`, `staff_shifts`, `consultations`, `prescriptions`, `appointments`, `medical_documents`, `saved_hospitals`, `family_circle_members`, `family_permissions`, `consent_records`, `qr_access_tokens`, `audit_logs`, `pharmacies`, `pharmacy_inventory`, `pharmacy_orders`, `insurance_schemes` (PM-JAY / Aarogyasri), `insurance_policies`, `treatment_cost_estimates`, `claims_preauth`, `device_sessions`, `idempotency_keys`, `push_subscriptions`.
6. **Missing spatial & freshness columns:** No `geography(Point, 4326)` PostGIS column, no `verified_status`, no `verified_at`, no `last_capacity_updated_at`, no `data_source` (`live_hmis | manual_verified | test | simulated`).

---

## F. Security and Privacy Gap Analysis

| Severity | Finding | Location | Risk & Remediation |
|----------|---------|----------|-------------------|
| **CRITICAL** | **Zero server-side authentication / JWT verification** on 19/20 endpoints | `backend/main.py` | Anyone can read PHI, alter hospital bed counts, accept/reject emergencies, or wipe data. Implement verified JWT dependency (`Depends(get_current_user)`) with short-lived access + rotating refresh tokens. |
| **CRITICAL** | **Spoofable admin & role checks** (`?role=platform_admin`) | `backend/main.py:584, 547, 556` | Complete privilege escalation. Derive roles strictly from signed server-verified JWT / DB RBAC claims, never query params. |
| **CRITICAL** | **Unauthenticated PHI dump** (`GET /api/bootstrap`, `GET /api/emergency-requests`) | `backend/main.py:184, 291` | Violates India DPDP Act 2023 data-minimization & purpose limitation. Scope every query strictly to `auth.uid()`, assigned hospital, or active consented Family Circle / QR grant. |
| **CRITICAL** | **Passwordless login & plaintext passwords** (`"demo"`, skipped if password empty) | `backend/main.py:215–223`, `seed_data.py:97` | Replace with Argon2id/bcrypt via Supabase Auth / OIDC + mobile OTP + optional MFA for hospital/doctor/admin roles. |
| **HIGH** | **Stored/Reflected XSS in Leaflet popup HTML** | `LeafletMap.jsx:80, 102, 129` | Raw template strings interpolate `label`, `name`, `district`, `unit_code`, `status` into HTML without escaping. Escape all interpolated fields or render popup content via React portals/DOM `textContent`. |
| **HIGH** | **Unencrypted PHI in `localStorage`** | `AppContext.jsx:13–25, 82` | Entire medical store + allergies + Rx + user profile sit readable to any JS/XSS on the device. Move offline sensitive records to **IndexedDB encrypted via Web Crypto (AES-GCM)** with user PIN/passkey/key derivation and auto-lock/clear on logout. |
| **HIGH** | **Fragile `dangerouslySetInnerHTML` markdown rendering** | `AssistantDrawer.jsx:21` | Currently escapes `<`, `>`, `&`, reducing direct XSS risk, but should be replaced with a safe structured React component renderer (zero `dangerouslySetInnerHTML`). |
| **HIGH** | **Zero audit logging** | Backend-wide | Healthcare coordination requires immutable append-only audit logs for every PHI read, QR scan, hospital accept/reject, capacity edit, family invite/revoke, and consent change. |
| **HIGH** | **No consent management or QR expiry/revocation** | Entire codebase | Required for DPDP Act 2023 compliance, ABDM consent artifacts, Family Circle granular access, and Emergency QR sharing. |
| **MEDIUM** | **No rate limiting, security headers, or request tracing** | `backend/main.py` | Add `slowapi`/Redis rate limiting (especially `/api/auth`, `/api/assistant`, `/api/emergency-requests`), CSP/HSTS/`X-Content-Type-Options`/`X-Frame-Options`/`Referrer-Policy`, and structured JSON logs without leaking PHI. |
| **MEDIUM** | **Collision-prone IDs & missing idempotency** | `backend/main.py:307` | `uuid4().int % 9000 + 1000` collides quickly. Use UUIDv7/ULID primary keys + human-readable monotonic DB sequence (`PR-HYD-2026-000123`) + `Idempotency-Key` header. |
| **MEDIUM** | **Public OSRM & OSM tile dependency leaks patient coordinates** | `LeafletMap.jsx:44, 192` | Self-host or proxy routing/tiles in production with DPA/privacy review so raw patient locations are not sent to third-party public volunteer servers. |
| **LOW** | **CORS default ok, no env validation on startup** | `backend/main.py:75–88` | Explicit origins list (good), but enforce strict production startup check forbidding `DEMO_MODE=true` or empty auth secret in prod. |
| **LOW** | **Unbounded `store.json` growth & missing upload validation** | `backend/main.py` | No real file upload yet; when added, enforce MIME allowlist, max size, malware scanning (ClamAV), and pre-signed private bucket URLs (never public S3 URLs). |

### DPDP Act 2023 & Indian Healthcare Regulatory Assessment
- **Digital Personal Data Protection (DPDP) Act, 2023:** Requires explicit, informed, itemized, withdrawable **consent** (available in English + Eighth Schedule languages incl. Telugu/Hindi/Urdu), breach notification workflow, data principal rights (access, correction, erasure where legally permitted), Grievance Officer contact, and children's/guardian consent handling.
- **Clinical Establishments Act & Telangana State rules:** Hospital verification and bed/capacity claims must reflect verified sources and timestamps.
- **Telemedicine Practice Guidelines (2020, NMC/MoHFW):** Required for **PULSE CARE** video consultations, registered medical practitioner (RMP) verification, consent, and e-prescription mandatory fields/signatures.
- **ABDM (Ayushman Bharat Digital Mission):** Requires M1/M2/M3 certification, sandbox compliance, HFR (Health Facility Registry), HPR (Healthcare Professionals Registry), and PHR/HIU/HIP consent-manager integration.
- **Drugs & Cosmetics Act / Pharmacy regulations:** Required for **PULSE CARE** medicine ordering via licensed pharmacies (valid prescription verification, Schedule H/H1/X restrictions).

---

## G. UI/UX and Accessibility Gap Analysis

### G.1 Visual Identity Alignment vs. New Product Vision

Current palette (`tailwind.config.js`) uses Navy (`#0B1F3A`), Medical Blue (`#0F4C81`), Teal (`#0D9488`), and Red (`#DC2626`). To match the approved **9-domain functional color system**, tokens must be expanded cleanly while keeping neutral calm backgrounds:

| Healthcare Domain | Target Functional Colour | Current Colour Used | Gap |
|-------------------|--------------------------|---------------------|-----|
| Emergency | Coral / Red | `#DC2626` red | Good (tune to WCAG AA coral/red scale) |
| Ambulance & Routing | Amber / Orange | Red (`AMB` pin) / Blue / Teal | **Needs update** to Amber/Orange |
| Hospitals | Teal | Teal / Navy / Blue mix | Partially aligned |
| Beds & Capacity | Violet | Medical Blue / Indigo | **Needs update** to Violet |
| Doctors & Staff | Indigo | Teal / Medical Blue | Partially aligned |
| Pharmacy | Green | *(missing)* | **Missing** |
| Insurance & Affordability | Gold | *(missing)* | **Missing** |
| Medical Records | Sky Blue | Sky/Red/Slate mix | Partially aligned |
| Family | Rose | *(missing)* | **Missing** |

### G.2 Accessibility (WCAG 2.1 AA) Audit

- **Missing `prefers-reduced-motion`:** `prPulse` (infinite ring animation) and `fadeUp` run unconditionally in `index.css:76–104`.
- **Missing skip-to-content link** and keyboard focus trap / Escape-key close handler in `AssistantDrawer.jsx` and consultation modal (`DoctorsRecordsPage.jsx:239`).
- **Clickable `<div>` cards:** Hospital cards in `EmergencyMatchPage.jsx:441` use `<div onClick=...>` without `role="button"`, `tabIndex`, or keyboard Enter/Space handling.
- **Color-only cues / low-contrast micro-text:** Several `9px–10px` uppercase labels (`text-[9px]`, `text-[10px]`, `text-slate-400`) fail minimum readability/contrast standards on mobile sunlight glare during real emergencies.
- **Missing form `htmlFor`/`id` links** in `PatientDashboard.jsx`, `HospitalPortalPage.jsx`, `AmbulancePage.jsx`, and `DoctorsRecordsPage.jsx` (most inputs lack associated labels/ARIA error descriptions).
- **Missing `<main aria-live="polite">` announcements** for request status updates, toast notifications, and ambulance status changes.
- **Leaflet map accessibility:** Non-keyboard-friendly markers; needs paired accessible list view (which already exists on `/emergency` and `/hospitals` — good!).

### G.3 Data Honesty & UX Polish Gaps
- No **"Last updated X min ago"** freshness badge on hospital cards or capacity bars (even though `updated_at` exists in the JSON!).
- `LandingPage.jsx` hardcoded preview numbers drift from the live matching engine output.
- No **multi-language switcher** (Telugu / Hindi / Urdu / English).
- No **explicit `LIVE / TEST / SIMULATED` environment banner system** distinguishing live HMIS feeds vs sandbox vs simulated rows per field/hospital.
- Mobile header hides the Smart Assistant button and sync status pill (`hidden xl:inline-flex`), and the `EmergencyDisclaimerBar` hides key copy on small screens (`hidden sm:inline`).

---

## H. Mobile, Desktop, and Offline Readiness Analysis

| Capability | Status | Evidence |
|------------|--------|----------|
| Responsive desktop / tablet / mobile layouts | **Partially implemented** | Uses Tailwind responsive grids (`sm:`, `md:`, `lg:`, `xl:`) and mobile nav drawer; needs real device testing at `320px–390px` (e.g., dense 6-column score bars, wide tables requiring horizontal scroll on phones, 340px map consuming mobile viewport height). |
| Installable PWA (`manifest.webmanifest` + icons) | **Missing** | Zero manifest file, zero `frontend/public/` directory, zero app icons (`192x192`, `512x512`, maskable). |
| Service Worker / App Shell caching | **Missing** | Zero SW registration; `vite-plugin-pwa` / Workbox not installed. |
| Offline CSS & Fonts | **Missing** | `index.html:14–22` loads Google Fonts & Leaflet CSS from external CDNs (`fonts.googleapis.com`, `unpkg.com`), breaking map styling and fonts offline. |
| Secure local emergency profile | **Missing** | Only unencrypted `localStorage` demo dump exists. |
| Offline request drafts & retry/dedup queue | **Missing** | Failed POSTs silently fall back to fake local demo objects instead of queuing real `NOT SENT` / `PENDING SYNC` drafts with `Idempotency-Key`. |
| Clear `SENT / NOT SENT / PENDING / CONFIRMED` states | **Partially implemented** | Has `Pending Hospital Confirmation` / `Accepted` / `Rejected` for hospital response, **but** no network delivery state (`NOT SENT` vs `SENT` vs `PENDING SYNC`). |
| Cached hospital directory & offline maps | **Missing** | Tiles fetch live from OpenStreetMap; no IndexedDB hospital cache or offline vector/PMTiles pack for Hyderabad. |
| Text-first low-data mode (**PULSE LITE**) | **Missing** | No low-bandwidth toggle suppressing map tiles/animations. |
| Last-synchronised timestamps | **Missing** | No global or per-record `"Last synced at..."` indicator. |

---

## I. External Integration Readiness

| Integration | Current State | Provider / Approval Needed |
|-------------|---------------|---------------------------|
| **Maps & Tiles** | Public OSM tile server (`tile.openstreetmap.org`) | **Requires commercial provider** (MapTiler, Mapbox, Google Maps, Ola Maps, or self-hosted Protomaps/PMTiles for Hyderabad offline) — public OSM tiles prohibit heavy app traffic. |
| **Routing / Traffic / Hazards (PULSE PATH)** | Public OSRM demo server + straight-line fallback | **Requires external provider** (Google Routes API / HERE / Mapbox / Ola Maps API / Mappls India for real-time Hyderabad traffic, closures, shortest vs fastest comparison, and dynamic rerouting). |
| **Hospital Capacity / HMIS Feeds** | Simulated JSON | **Requires hospital partnerships + HL7 FHIR R4 / HMIS webhooks** or verified Hospital Portal SLA updates. |
| **Ambulance Dispatch & 108/112 EMS** | Simulated + `tel:112` dial link | **Requires Telangana 108 EMRI / 112 / private fleet GPS API + legal MOU**. |
| **ABHA / ABDM (Health ID, HFR, HPR, Consent)** | Missing | **Requires ABDM sandbox onboarding, certification, and regulatory approval (M1/M2/M3)**. |
| **SMS / WhatsApp / Push Notifications** | Simulated text entries | **Requires DLT-registered SMS provider (India TRAI DLT — e.g., Gupshup/MSG91/Twilio), Meta WhatsApp Business API, Web Push / FCM**. |
| **Voice Input (Multilingual: TE/HI/UR/EN)** | Missing | **Requires Speech-to-Text provider** (Bhashini API, Google STT, Azure Speech, or Whisper server-side with Telugu/Hindi/Urdu accuracy validation). |
| **Video Consultations (PULSE CARE)** | Missing | **Requires WebRTC provider** (LiveKit / Agora / Daily / 100ms) + Telemedicine compliance. |
| **Licensed Pharmacies & Diagnostics (PULSE CARE)** | Missing | **Requires licensed pharmacy network integration, e-Rx validation, payment gateway (Razorpay/UPI), and lab HL7/API feeds**. |
| **PM-JAY / Telangana Aarogyasri / Insurance (PULSE AFFORD)** | Missing | **Requires NHA PM-JAY / NHCX (National Health Claims Exchange), Telangana Aarogyasri Trust API/verified package rate datasets, TPA cashless APIs**. |
| **AI Smart Assistant** | Local fallback + optional Gemini API (`GEMINI_API_KEY`) | **Requires paid API key, safety red-teaming, PII redaction before LLM calls, and prompt-logging compliance**. |
| **Auth / DB / Private File Storage** | Draft `supabase/schema.sql` only | **Requires provisioned Supabase/Postgres+PostGIS, KMS encryption, private S3/Storage bucket with malware scanning**. |

---

## J. Feature-by-Feature Vision Mapping

| Vision Module | Feature | Status | Current Location / Notes |
|---------------|---------|--------|--------------------------|
| **Emergency Coordination** | Emergency SOS & `112` access | **Already working** | `EmergencyDisclaimerBar.jsx`, `Footer.jsx`, `EmergencyMatchPage.jsx`, `PatientDashboard.jsx` |
| | Emergency reporting form | **Partially implemented** | `EmergencyMatchPage.jsx` (needs idempotency, draft save, validation polish) |
| | Emergency contact access | **Partially implemented** | `PatientDashboard.jsx` (flat contacts list; no direct call/share buttons) |
| | Multilingual voice input (TE/HI/UR/EN) | **Missing** | — |
| | Ambulance coordination | **Simulated** | `AmbulancePage.jsx`, `/api/ambulances` |
| | Hospital acceptance & handover | **Partially implemented** | `HospitalPortalPage.jsx` (no structured clinical handover packet/checklist) |
| | Fallback destination coordination | **Missing** | Guidance text shown if full; no auto-route to #2/#3 backup hospital on rejection |
| **Intelligent Hospital Readiness** | Verified hospitals across Hyderabad | **Missing** | Current 10 hospitals are fictional **Bengaluru** data |
| | Speciality & resource matching | **Already working** | `backend/matching.py` (needs tuning for Hyderabad + staff + cost optional tie-break) |
| | Bed & ICU availability | **Simulated** | No real-time feeds |
| | Doctor & specialist availability | **Simulated** | Display count + text only |
| | Nursing & support staff availability | **Missing** | No data fields or UI |
| | Equipment & facility readiness | **Simulated** | String arrays only; no operational status (Active/Maintenance/Unavailable) |
| | Hospital acceptance confirmation | **Partially implemented** | Works in demo; needs real auth, SLA timer, push sync |
| | Data freshness & last-updated timestamps | **Partially implemented** | Stored in JSON (`updated_at`) but **not displayed** or used for staleness penalty |
| **PULSE PATH** | Shortest & fastest route comparison | **Missing** | Single route only |
| | Travel-time estimates | **Partially implemented** | Public OSRM attempt + fixed 26 km/h fallback |
| | Traffic & road-hazard info | **Requires external provider** | — |
| | Dynamic rerouting | **Missing** | — |
| | Ambulance location & ETA | **Simulated** | Clickable stage jumps |
| | Hospital-aware routing (ambulance bay entrance) | **Missing** | Single pin per hospital |
| | Estimated vs live route distinction | **Partially implemented** | Badge shows `OSRM Live Estimate` vs `Simulated Corridor` |
| **Patient Identity & Records** | Secure patient emergency QR | **Missing** | — |
| | Medical history, allergies & medicines | **Partially implemented** | Editable in `PatientDashboard.jsx` (unencrypted localStorage); hardcoded in `DoctorsRecordsPage.jsx` |
| | Prescriptions, lab reports & scans | **Simulated** | Static sample Rx; ephemeral file picker only |
| | Consent-based sharing | **Missing** | — |
| | ABHA / ABDM readiness | **Requires external provider or regulatory approval** | — |
| | Secure, expiring QR access | **Missing** | — |
| **Family Circle** | Invite multiple family members | **Missing** | — |
| | Individual accounts & devices | **Missing** | — |
| | Role- & category-based permissions | **Missing** | — |
| | Emergency updates | **Simulated** | Text-only SMS/WhatsApp preview notifications |
| | Location sharing with consent | **Missing** | — |
| | Access revocation & audit trail | **Missing** | — |
| **PULSE CARE** | Verified doctors | **Simulated** | 6 sample doctors; no HPR verification |
| | Online appointments | **Simulated** | Basic consultation request inserts demo appointment |
| | Video consultations | **Missing** | — |
| | Prescriptions & reports | **Simulated** | Read-only sample Rx |
| | Laboratory services | **Missing** | — |
| | Medicine ordering (licensed pharmacies) | **Missing** | — |
| | Follow-up & recovery management | **Partially implemented** | Basic follow-up list only |
| **PULSE AFFORD** | Treatment cost estimates | **Missing** | — |
| | PM-JAY & Telangana Aarogyasri discovery | **Missing** | — |
| | Insurance info & cashless network discovery | **Missing** | — |
| | Pre-authorisation & claim status | **Requires external provider or regulatory approval** | — |
| | Pharmacy cost comparison | **Missing** | — |
| | Non-delaying affordability navigation | **Missing** | — |
| **PULSE LITE** | Installable PWA | **Missing** | — |
| | Offline cached app shell | **Missing** | — |
| | Secure local emergency profile | **Missing** | — |
| | Locally saved drafts & downloaded reports | **Missing** | — |
| | Cached hospital directory & offline maps | **Missing** | — |
| | Text-first low-data experience | **Missing** | — |
| | Retry & duplicate prevention (idempotency) | **Missing** | — |
| | Last-synchronised timestamps | **Missing** | — |
| | Clear `SENT / NOT SENT / PENDING / CONFIRMED` | **Partially implemented** | Missing network delivery states |
| | `112` always accessible | **Already working** | Persistent header disclaimer bar & SOS buttons |
| **Security & Roles** | Role-specific interfaces (7 target roles) | **Partially implemented** | 4 demo roles exist (`patient`, `hospital_admin`, `doctor`, `platform_admin`); **missing** `family_member`, `ambulance_crew`, `pharmacy_staff` |
| | Strong auth, RBAC, TLS, encryption, audit, backups | **Missing** | Prototype demo auth only |
| | DPDP compliance framework | **Requires external provider or regulatory approval** | Needs legal review, consent flows, Grievance Officer |

---

## K. Recommended Target Architecture

Keep **React + Vite + Tailwind + Leaflet** (evolved into a modular PWA) and **Python FastAPI** (modular monolith first — avoid premature microservices!).

```text
                       ┌───────────────────────────────────────────┐
                       │   Clients (Installable PWA — PULSE LITE)  │
                       │  • Patient & Family Circle   • Ambulance  │
                       │  • Hospital Portal           • Pharmacy   │
                       │  • Doctor Portal             • Admin      │
                       │  [Workbox SW + Encrypted IndexedDB Queue] │
                       └─────────────────────┬─────────────────────┘
                                             │ HTTPS/TLS 1.3 + WSS + Idempotency-Key
                       ┌─────────────────────▼─────────────────────┐
                       │    Edge / WAF / Reverse Proxy (Cloudflare)│
                       └─────────────────────┬─────────────────────┘
                                             │
                       ┌─────────────────────▼─────────────────────┐
                       │    FastAPI Modular Monolith (/api/v1)     │
                       │  • auth / sessions / RBAC / resource ACL  │
                       │  • emergency / handover / escalation      │
                       │  • readiness / matching (Hyderabad/Geo)   │
                       │  • path (routing proxy + caching)         │
                       │  • records / qr_tokens / consent / audit  │
                       │  • family_circle / notifications / push   │
                       │  • care (doctors, video, labs, pharmacy)  │
                       │  • afford (rates, PM-JAY, Aarogyasri)     │
                       │  • assistant (PII-redacted LLM + guard)   │
                       │  • sync (batch offline idempotent outbox) │
                       └──┬──────────┬──────────┬──────────────────┘
                          │          │          │
        ┌─────────────────▼──┐  ┌────▼──────┐  ┌▼─────────────────────────────┐
        │ PostgreSQL+PostGIS │  │   Redis   │  │ Private Object Storage (S3 / │
        │ (Supabase / RDS)   │  │ • Pub/Sub │  │ Supabase Storage) + ClamAV   │
        │ • Strict RLS       │  │ • RateLim │  │ • Signed short-lived URLs    │
        │ • Append-only audit│  │ • Jobs    │  │ • SSE-KMS encryption         │
        │ • Multi-region PITR│  │ (Celery/  │  │ • Versioned medical docs     │
        └────────────────────┘  │  Arq)     │  └──────────────────────────────┘
                                └───────────┘
```

### Multi-Region Design (Hyderabad → Telangana → India)
Every operational table includes `region_id` (e.g., `IN-TG-HYD`), `state_code` (`IN-TG`), `country_code` (`IN`), and PostGIS `location geography(Point, 4326)`. Emergency numbers (`112`, `108`), schemes (`aarogyasri`, `pmjay`), languages (`en`, `te`, `hi`, `ur`), and traffic speed profiles are **config-driven by region** — zero hardcoded city strings!

### Key Target Database Additions
Extend `supabase/schema.sql` via versioned **Alembic migrations** to add:
- `regions`, `users`, `device_sessions`, `roles`, `user_role_assignments`
- `hospitals` (with PostGIS `location`, `entrance_bay_location`, `verification_status`, `data_source`, `last_capacity_updated_at`, `nursing_staff_on_duty`, `support_staff_on_duty`, `equipment_status` JSONB)
- `emergency_requests` (+ `idempotency_key`, `sync_status`, `fallback_hospital_ids`, `handover_notes`, `ack_sla_deadline`)
- `ambulance_units`, `ambulance_crew_profiles`, `ambulance_gps_pings` (Timescale/partitioned), `ambulance_assignments`
- `family_circles`, `family_invites`, `family_permissions` (per category: emergency alerts, location, records, bills)
- `consent_records` (DPDP purpose, scope, language, timestamp, withdrawn_at)
- `qr_access_tokens` (hashed token, allowed scopes, `expires_at`, `revoked_at`, `max_scans`, `scan_count`)
- `audit_logs` (append-only, hash-chained optional, actor, action, resource, IP, UA, timestamp)
- `pharmacies`, `pharmacy_medicines`, `pharmacy_orders`, `lab_partners`, `lab_orders`
- `insurance_schemes` (PM-JAY, Telangana Aarogyasri), `hospital_scheme_empanelment`, `treatment_packages`, `hospital_cost_estimates`, `insurance_policies`, `claims_preauth`
- `push_subscriptions`, `notification_outbox` (for reliable retried SMS/WhatsApp/Web Push)

---

## L. Phased Implementation Plan

### Phase 0 — Security, Repo Hygiene & Foundation (Weeks 1–2)
- Remove hardcoded/duplicated logic; introduce `/api/v1`, **Alembic + PostgreSQL + PostGIS**, Docker Compose local stack, CI (`ruff`, `pytest`, `eslint`, `vitest`).
- Implement real **JWT + refresh + OTP/MFA auth** (Supabase Auth or self-hosted OIDC) with strict **server-side RBAC + resource-level ACLs** across all endpoints.
- Remove unauthenticated `/api/bootstrap`, `/api/admin/overview?role=`, `/api/demo/reset`, and raw plaintext passwords.
- Fix `LeafletMap.jsx` XSS popup escaping, `AssistantDrawer` safe rendering, `Navbar` role-aware notification route, `PatientDashboard` tab sync, `DoctorsRecordsPage` hardcoded summary, `HospitalDetailPage` `?hospitalId=` pass-through, and route code splitting (`React.lazy`).
- Add append-only `audit_logs`, `consent_records`, security headers, rate limiting, and explicit `LIVE | TEST | SIMULATED` data-source badge taxonomy.

### Phase 1 — Design System, Multi-Language & Hyderabad Pilot Data (Weeks 3–4)
- Apply the **9-domain functional color system** tokens in `tailwind.config.js` with WCAG 2.1 AA contrast & `prefers-reduced-motion`.
- Add `react-i18next` for **English, Telugu, Hindi, Urdu** + accessible labels/focus traps/keyboard cards.
- Replace Bengaluru demo dataset with **region-config-driven Hyderabad, Telangana** zones (clearly marked `SIMULATED / SANDBOX` until hospital-verified onboarding completes).
- Add hospital **data freshness timestamps**, staleness warnings (and matching penalty when capacity > 30–60 min stale), nursing/support staff fields, and equipment operational state.

### Phase 2 — PULSE LITE (Installable PWA & Offline Resilience) (Weeks 5–6)
- Bundle Leaflet CSS and fonts locally inside the Vite build (remove blocking CDN links).
- Add `vite-plugin-pwa` (Workbox), app icons, install prompt, offline shell, cached Hyderabad hospital directory, and text-first **Low-Data Mode**.
- Replace unencrypted `localStorage` medical data with **AES-GCM encrypted IndexedDB**.
- Implement offline **draft queue**, `Idempotency-Key` deduplication, explicit **`NOT SENT` / `SENT` / `PENDING` / `CONFIRMED`** states, background sync retry, and `"Last synchronised"` timestamps.

### Phase 3 — Emergency Coordination, Real-Time & Ambulance Crew Portal (Weeks 7–9)
- WebSocket/SSE real-time push for emergency requests, hospital accept/reject, and fallback **auto-escalation** to Hospital #2/#3 on reject or SLA timeout.
- Build dedicated **Ambulance Crew Portal** (`ambulance_crew` role) with trip accept, GPS telemetry publisher, handover summary, and structured hospital arrival confirmation.
- Add **multilingual voice input** (Telugu, Hindi, Urdu, English) for emergency reporting using server-proxied STT with human confirmation before submission.
- Add real Web Push / DLT SMS / WhatsApp Business outbox integration behind provider adapters (with sandbox adapter in test mode).

### Phase 4 — Family Circle & Secure Emergency QR / Records (Weeks 10–11)
- Build **Family Circle** (email/phone invite tokens, individual accounts/devices, granular per-category permissions, consent-gated live location sharing, instant revocation, audit viewer).
- Build **Emergency QR** (cryptographically random hashed token, configurable scopes like allergies/blood group/contacts, expiry timer, scan-count limit, instant revoke, tamper-evident scan log).
- Move document uploads to **private object storage** with signed URLs, MIME/size checks, and malware scanning.
- Implement **ABHA / ABDM** adapter interfaces ready for sandbox certification.

### Phase 5 — PULSE PATH (Production Routing) (Weeks 12–13)
- Route requests through backend routing proxy using commercial traffic-aware API (Google Routes / HERE / Mappls / Ola Maps) with caching and graceful offline Haversine fallback.
- Support **shortest vs fastest route comparison**, hospital ambulance-bay entrance targeting, road-hazard overlays, and dynamic rerouting with explicit `ESTIMATED` vs `LIVE TRAFFIC` badges.

### Phase 6 — PULSE CARE & Pharmacy Portal (Weeks 14–16)
- Build **Doctor Portal** (verified HPR fields, schedule management, e-Rx authoring with mandatory TMC/NMC fields & signature placeholder).
- Integrate **WebRTC video consultations** (LiveKit/Daily/100ms), follow-up recovery plans, and lab order tracking.
- Build **Pharmacy Portal** (`pharmacy_staff` role) for prescription verification, stock/price updates, and order fulfillment through licensed Hyderabad pharmacies.

### Phase 7 — PULSE AFFORD & Scale-Out Readiness (Weeks 17–19)
- Build **PM-JAY & Telangana Aarogyasri** empanelment discovery, treatment package cost ranges, insurance policy vault, cashless network filter, pharmacy price comparison, and claim/pre-auth status tracking (strictly **non-blocking** during emergencies!).
- External penetration test, load testing, DPDP legal sign-off, disaster recovery drill, and Hyderabad pilot onboarding SOP.

---

## M. Risks, Dependencies, Costs & Regulatory Considerations

| Category | Key Risk / Dependency | Mitigation |
|----------|----------------------|------------|
| **Clinical Safety** | Stale bed counts or unverified facilities causing harmful routing | Mandatory `last_capacity_updated_at` badge, staleness penalty in ranking, never claim confirmed without hospital action, always keep `112` one tap away. |
| **Liability / Regulatory** | Misrepresenting uncertified e-Rx, AI triage, or pharmacy fulfillment | Legal review, strict non-diagnostic AI guardrails, Telemedicine Guidelines 2020 compliance, licensed pharmacy/RMP verification only. |
| **Data Privacy (DPDP 2023)** | Health data breach or unauthorized family/staff access | Encryption in transit & rest, RLS + resource ACLs, encrypted offline IndexedDB, itemized multilingual consent, audit logs, Grievance Officer. |
| **External API Costs** | Map tiles, routing/traffic, SMS/WhatsApp, STT, Video, Cloud hosting | Cache common routes, offer PULSE LITE text-first mode, use self-hosted PMTiles for static Hyderabad map base, keep LLM calls optional & PII-redacted. |
| **Adoption & Cold-Start** | Hospitals slow to update capacity manually | Keep Hospital Portal to 1-tap updates, send shift reminders, prioritize HMIS/FHIR webhook integrations with pilot anchor hospitals in Hyderabad. |
| **Connectivity Dropouts** | Rural/basement/traffic dead zones during emergencies | Offline-first PWA shell, encrypted local emergency profile/QR, `Idempotency-Key` retry queue, SMS fallback design, always show `tel:112`. |

**Indicative Pilot Infrastructure Budget Categories (Order of Magnitude — Verify Vendor Quotes):**
- Managed Postgres/PostGIS + Redis + Container Hosting + Private Object Storage (pilot scale, India region `ap-south-1` Mumbai/Hyderabad)
- Commercial Maps & Traffic Routing API (tiered by monthly route requests)
- India DLT SMS + WhatsApp Business API (per-message billing)
- WebRTC Video Minutes (PULSE CARE) & STT minutes (multilingual voice)
- Security audit / VAPT + legal DPDP compliance review before public launch.

---

## N. Recommended Tests and Acceptance Criteria

### N.1 Automated Test Suite Requirements
1. **Backend Unit Tests (`pytest`):**
   - Matching engine across all 7 categories, staleness penalties, zero-bed alternative guidance, Hyderabad coordinates, equipment status (`maintenance` excluded).
   - Matching engine **never** auto-confirms hospitals for a new search.
   - QR token generation, expiry, scope enforcement, max-scan cap, and instant revocation.
   - Idempotency deduplication on repeated `POST /api/v1/emergency-requests`.
2. **Backend Security & Authorization Tests (`pytest` + `httpx`):**
   - Every private endpoint returns `401` without valid JWT.
   - Patient A cannot read/modify Patient B's requests, records, QR tokens, or Family Circle (`403`/`404`).
   - Hospital Admin A cannot update Hospital B or accept/reject Hospital B's requests (`403`).
   - `?role=platform_admin` query param spoofing is ignored and rejected (`403`).
   - Revoked Family Member loses access immediately across all endpoints.
   - Rejection without reason returns `400`.
3. **Frontend Unit & Component Tests (`vitest` + Testing Library):**
   - Safe rendering of malicious HTML strings inside map popups and assistant messages (XSS regression tests).
   - Sync state transitions (`NOT SENT` → `PENDING SYNC` → `SENT` → `CONFIRMED`).
   - Accessibility assertions (`axe-core`) on all primary flows, `prefers-reduced-motion` honored, keyboard navigation works end-to-end.
4. **End-to-End Tests (`Playwright`):**
   - Full Hyderabad flow: Patient submits cardiac emergency → Hospital Admin receives live alert → Hospital Admin accepts → Patient dashboard updates → Ambulance crew advances GPS → Family Circle member receives permission-scoped alert.
   - Offline flow: Disconnect network → open PWA shell → view encrypted emergency profile → save emergency draft (`NOT SENT`) → reconnect → draft syncs once with zero duplicates.
   - Mobile viewport sweep (`360×800`, `390×844`, `768×1024`, `1440×900`).

### N.2 Pilot Go-Live Acceptance Criteria (Hyderabad)
- Zero critical or high findings from independent VAPT / penetration test.
- 100% of API endpoints enforce real JWT authentication & resource-level authorization (zero spoofable role params).
- 100% of hospitals displayed in `LIVE` mode are verified Hyderabad establishments with explicit `last_updated_at` timestamps and honest `LIVE / TEST / SIMULATED` labeling.
- PWA Lighthouse score >= 90 for Installability, Accessibility, and Best Practices; works offline for emergency profile, `112` access, cached hospital directory, and draft saving.
- Telugu, Hindi, Urdu, and English translations reviewed by native speakers for emergency clarity.
- Automated daily encrypted DB backups tested with a verified restore drill.
- Written DPDP privacy notice, consent artifacts, breach-response playbook, and Grievance Officer details published.

---

## Summary Decision Check — Waiting for Your Approval

No code, config, dependency, or database files have been changed. Please review this audit and confirm how you would like to proceed:

1. **Approve Phase 0** (Security foundation, PostgreSQL/PostGIS + Alembic setup, real auth/RBAC, bug fixes for XSS/hardcoded records/navbar bell/tab sync/code-splitting)?
2. **Database & Auth choice:** Continue with **Supabase** (Auth + Postgres/PostGIS + Storage + Realtime) or self-hosted **FastAPI Auth + PostgreSQL/PostGIS**?
3. **Hyderabad pilot seed strategy:** Should Phase 1 seed clearly labeled **simulated/sandbox Hyderabad sample facilities** representing real Hyderabad corridors (Banjara Hills, Secunderabad, Gachibowli, Malakpet, LB Nagar, Kukatpally, Uppal) while keeping verification flags strictly `UNVERIFIED / SIMULATED` until real partner onboarding?
4. **External API preference** for later phases (Google Maps/Routes vs Mappls/Ola Maps vs HERE; LiveKit vs Daily; Bhashini vs Google STT)?
