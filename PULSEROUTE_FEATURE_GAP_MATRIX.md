# PULSEROUTE — Feature Gap Matrix (Codebase Truth Audit)

**Date:** 2026-12-21  
**Baseline Inspected:** `main` (`1b692e8` + uncommitted Phase 1.3B emergency UI work)  
**Method:** Direct inspection of all `33` FastAPI endpoints ([backend/main.py](file:///home/sadaf/pulseroute/backend/main.py)), `15` `store.json` top-level collections, `10` React Router routes ([App.jsx](file:///home/sadaf/pulseroute/frontend/src/App.jsx)), `frontend/src/lib/`, `frontend/src/components/`, `frontend/src/pages/`, and `frontend/index.html`.

### Classification Legend
| Label | Exact Meaning |
| :--- | :--- |
| **IMPLEMENTED AND VERIFIED** | Working end-to-end (frontend + backend + persistence) with verified automated/security checks on real logic (no fake provider claim). |
| **PARTIALLY IMPLEMENTED** | Real code & backend endpoints exist for a slice of the feature, but major sub-workflows or UI pieces are missing. |
| **FRONTEND ONLY** | UI or helper exists in browser memory without persistent backend support. |
| **SIMULATED / DEMO** | Workflow functions structurally against synthetic seed data / mock progressions — **not** backed by real external services or live data. |
| **NOT IMPLEMENTED** | No working code, endpoint, or database structure exists yet. |
| **REQUIRES EXTERNAL INTEGRATION** | Cannot operate truthfully without an external licensed API, hardware telemetry, telecom/Meta approval, or government sandbox. |

---

## 1. Current Technical Inventory (Source of Truth)

### 1.1 Backend API Surface (`backend/main.py` — 33 Endpoints)
- **Public (`6`):** `GET /api/health`, `GET /api/catalog`, `GET /api/hospitals`, `GET /api/hospitals/{hospital_id}`, `GET /api/doctors`, `POST /api/match`
- **Auth & Profile (`5`):** `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PATCH /api/auth/me`
- **Bootstrap (`1`):** `GET /api/bootstrap`
- **Hospitals (`1`):** `PATCH /api/hospitals/{hospital_id}`
- **Emergency Requests (`4`):** `GET /api/emergency-requests`, `GET /api/emergency-requests/{request_id}`, `POST /api/emergency-requests`, `POST /api/emergency-requests/{request_id}/decision`
- **Ambulances (`3`):** `GET /api/ambulances`, `POST /api/ambulances`, `PATCH /api/ambulances/{amb_id}`
- **Consultations & Records (`3`):** `GET /api/consultations`, `POST /api/consultations`, `GET /api/records`
- **Notifications (`2`):** `GET /api/notifications`, `POST /api/notifications/mark-read`
- **Saved Hospitals (`1`):** `POST /api/saved-hospitals/toggle`
- **Consents (`3` — NO UI yet!):** `GET /api/consents`, `POST /api/consents`, `POST /api/consents/{consent_id}/withdraw`
- **Assistant (`1`):** `POST /api/assistant` (local demo fallback or optional Gemini API)
- **Admin / Audit / Demo (`3`):** `GET /api/admin/overview`, `GET /api/audit-logs` *(NO UI yet!)*, `POST /api/demo/reset` *(dev only)*

### 1.2 Current Persistence (`backend/data/store.json` — JSON Flat File)
`hospitals` (`8`), `doctors` (`7`), `users` (`5`: 4 active demo + 1 inactive synthetic placeholder), `emergency_requests` (`4`), `ambulances` (`3`), `notifications` (`10`), `consultations` (`0`), `prescriptions` (`1`), `appointments` (`1`), `medical_documents` (`2`), `saved_hospitals` (`2` legacy), `saved_hospitals_by_user` (`1`), `consents` (`0`), `meta`, `region`. Plus separate dev runtime files `sessions.json` and append-only `audit.jsonl` (gitignored).

### 1.3 Frontend Routes (`frontend/src/App.jsx` — 10 Routes)
`/`, `/login`, `/patient`, `/emergency`, `/hospitals`, `/hospitals/:id`, `/hospital-portal`, `/ambulance`, `/doctors`, `/admin` (fallback `*` → `LandingPage`).

---

## 2. Core Journey A — Emergency Assistance

| Feature | Classification | Evidence in Existing Code | Missing / Required to Ship Real |
| :--- | :--- | :--- | :--- |
| Helpline `112` prominent access | **IMPLEMENTED AND VERIFIED** | `EmergencyDisclaimerBar`, `LandingPage`, `EmergencyMatchPage`, `RequestStatusBanner`, `Footer` (`tel:112`) | Keep inside offline PWA shell once built |
| Emergency request form & validation | **IMPLEMENTED AND VERIFIED** | `EmergencyMatchPage.jsx` + `POST /api/emergency-requests` (collision-safe ID, inline validation, `401` handling, form preservation) | Full manual browser check pending prompt approval; idempotency key for retry |
| Self-reported urgency tag | **PARTIALLY IMPLEMENTED** | `urgencyNote` prefixed into `description` (non-diagnostic, non-ranking) | Dedicated structured optional column in PostgreSQL if needed |
| Clinical suitability matching (6-factor) | **IMPLEMENTED AND VERIFIED** *(on simulated data)* | `backend/matching.py` + `frontend/src/lib/matching.js` (`56/56` exact parity, `0` diffs, nearest-unsuitable penalty) | Clinical validation by emergency physicians; real hospital feeds |
| Hospital acceptance / rejection workflow | **SIMULATED / DEMO** | `POST /api/emergency-requests/{id}/decision` + `HospitalPortalPage.jsx` + `RequestStatusBanner.jsx` (mandatory reject reason, updates patient view) | Real hospital HMS integration, SLA escalation, automatic fallback queue |
| Emergency ambulance request & stage tracker | **SIMULATED / DEMO** | `POST /api/ambulances`, `PATCH /api/ambulances/{id}`, `AmbulancePage.jsx` (`NOT DISPATCHED` labels on stages 1–2) | Real dispatch partner API / 108/private fleet integration |
| Own transportation guidance | **PARTIALLY IMPLEMENTED** | `AmbulancePage.jsx` (`Own Transportation` tab) + `LeafletMap.jsx` route estimate | Turn-by-turn deep links, arrival check-in ping |
| One-tap SOS panic trigger | **NOT IMPLEMENTED** | No instant 1-tap SOS trigger (navbar `SOS` navigates to `/emergency` form) | Dedicated quick-SOS flow with GPS + silent family alert |
| Fallback destination auto-coordination | **NOT IMPLEMENTED** | Reject message tells user to pick another hospital manually | Automatic ranked-next proposal & timeout re-routing |
| Multilingual voice-based intake | **NOT IMPLEMENTED** | `region.languages` & `speech_hint` strings exist in `seed_data.py`/`demoSeed.js` only | STT integration (Web Speech API / Bhashini / Whisper) + i18n UI |

---

## 3. Core Journey B — Plan & Book (Scheduled Services)

### B1. Scheduled Ambulance Booking
| Feature | Classification | Evidence in Existing Code | Missing / Required to Ship Real |
| :--- | :--- | :--- | :--- |
| Scheduled hub / advance date-time booking | **NOT IMPLEMENTED** | `POST /api/ambulances` has NO date/time, window, or recurring fields | Dedicated `/plan` route, `scheduled_ambulance_bookings` table & API |
| Vehicle & equipment tier requirements | **PARTIALLY IMPLEMENTED** | Hardcoded 3-option dropdown in `AmbulancePage.jsx` (`vehicle_type` free string) | Structured capability flags (oxygen, ventilator, stretcher, wheelchair, nurse) |
| Fare estimates | **NOT IMPLEMENTED** | Zero matches for `fare` in codebase | Distance/tier/add-on tariff engine + transparent estimate UI |
| Provider confirmation workflow | **NOT IMPLEMENTED** | No ambulance operator role or accept/reject endpoint | Operator portal (`/dispatch`) + partner webhook/API |
| Cancellation & rescheduling | **NOT IMPLEMENTED** | Zero matches for `reschedul` in codebase; no `DELETE`/`cancel` route for ambulances | Policy engine, cancel/reschedule endpoints, refund hooks |
| Real journey tracking | **REQUIRES EXTERNAL INTEGRATION** | `PATCH /api/ambulances/{id}` moves marker via hardcoded interpolation ratios | Vehicle GPS/telemetry provider + WebSocket/SSE stream |

### B2. Doctor & Hospital Appointments
| Feature | Classification | Evidence in Existing Code | Missing / Required to Ship Real |
| :--- | :--- | :--- | :--- |
| Hospital & speciality discovery | **SIMULATED / DEMO** | `HospitalsPage.jsx`, `HospitalDetailPage.jsx`, `GET /api/hospitals` (8 simulated Hyderabad facilities) | Verified provider onboarding & real facility database |
| Doctor profiles & availability | **SIMULATED / DEMO** | `DoctorsRecordsPage.jsx`, `GET /api/doctors` (7 simulated doctors; static `next_slot` string) | Real doctor calendars, slot generation, NMC/SMC verification |
| Consultation booking request | **PARTIALLY IMPLEMENTED** *(Simulated)* | `POST /api/consultations` creates `consultation` + `appointment` with `"Requested (Demo)"` | Real slot locking (no double booking), doctor approval endpoint |
| In-person vs video consultation booking | **NOT IMPLEMENTED** | `mode` hardcoded to `"Follow-Up / Tele-Consult"`; zero video/WebRTC code | Mode selector + **REQUIRES EXTERNAL INTEGRATION** (video SDK e.g. LiveKit/100ms/Daily) |
| Appointment confirmation, reschedule & cancel | **NOT IMPLEMENTED** | No `PATCH`/`DELETE` endpoints for `/api/consultations` or appointments | Full lifecycle endpoints + Doctor Portal actions + policy enforcement |
| Automated reminders | **NOT IMPLEMENTED** | Zero scheduler/queue in backend | Background job queue + Push / SMS / Email / WhatsApp reminders |
| Appointment history | **PARTIALLY IMPLEMENTED** | `GET /api/records` returns `appointments` list rendered in `DoctorsRecordsPage.jsx` | Filtering, status lifecycle, download receipt, link to Rx/labs |

---

## 4. Platform Modules Gap Matrix

| Module | Overall Status | What Exists in Code Right Now | Major Gaps |
| :--- | :--- | :--- | :--- |
| **PULSE EMERGENCY** | **PARTIALLY IMPLEMENTED** *(Sim Data)* | Form, matching, submission, decision loop, `112` links, `RequestStatusBanner` | 1-tap SOS, voice intake, auto-fallback, live dispatch |
| **PULSE PATH** | **PARTIALLY IMPLEMENTED** *(Est. Only)* | Leaflet map + Haversine + public OSRM request (`OSRM Estimate (No Live Traffic)`) | Self-hosted OSRM/commercial traffic (**REQUIRES EXTERNAL INTEGRATION**), hazards, dynamic rerouting, shortest-vs-fastest comparison |
| **PULSE READY** | **SIMULATED / DEMO** | `available_beds`/`icu_available`/`er_available`/`ventilators_available`/`doctors_on_duty` + `freshness.js` + `HospitalPortalPage`; `nurses_on_duty` & `specialists_available` in `store.json` only | Not exposed in Hospital Portal UI; no HIS/HMIS integration (**REQUIRES EXTERNAL INTEGRATION**); no capacity history chart |
| **PULSE PASS** | **PARTIALLY IMPLEMENTED** | Profile editing (`PATCH /api/auth/me`), `GET /api/records` audit-logged, `medical_documents` list | File upload is **FRONTEND ONLY** (browser memory only — not persisted!); **NO** QR token generation/expiry/revocation; **NO** ABHA/ABDM (**REQUIRES EXTERNAL INTEGRATION**); **NO** encrypted object storage |
| **PULSE BRIDGE** | **SIMULATED / DEMO** | `AssistantDrawer` + `POST /api/assistant` (drafts informal handover text; optional Gemini API key) | No structured SBAR handover packet, no ER acknowledgement checklist, no inter-hospital transfer workflow |
| **PULSE FAMILY** | **PARTIALLY IMPLEMENTED** *(Contacts Only)* | `emergency_contacts` array editable inside `PatientDashboard.jsx` + simulated `sms_sim`/`whatsapp_sim` notification tags | No family user role, no invite links, no granular permissions, no live location sharing, no family portal |
| **PULSE CARE** | **SIMULATED / DEMO** | Doctor list, consultation request POST, read-only sample E-Rx & appointments | No video consult, no doctor confirmation/Rx authoring portal, no reschedule/cancel, no lab or pharmacy ordering |
| **PULSE AFFORD** | **NOT IMPLEMENTED** | Text-only `consultation_fee` string & `"never required"` emergency notice | No cost estimator, no PM-JAY / Telangana Aarogyasri lookup (**REQUIRES EXTERNAL INTEGRATION**), no insurance wallet, no pre-auth/claims |
| **PULSE LITE** | **NOT IMPLEMENTED** | Responsive Tailwind UI + JS client-side matching fallback | No `manifest.json`, no `frontend/public/` icons, no service worker, no offline shell, no IndexedDB drafts/queue, no idempotent retry, no `SENT`/`NOT SENT` sync badges |
| **PULSE WHATSAPP** | **SIMULATED / DEMO** *(Labels Only)* | Notification badge label `"WhatsApp Demo"` (`whatsapp_sim`) in `seed_data.py` & `PatientDashboard.jsx` | **REQUIRES EXTERNAL INTEGRATION** (Meta WhatsApp Business Platform, Business Verification, templates, webhooks, STOP opt-out, zero-PHI links) |
| **Pharmacy & Medicine** | **NOT IMPLEMENTED** | Read-only sample `prescriptions` table (`1` item) | No pharmacy directory, no medicine catalog, no price comparison, no ordering, no pharmacy portal (**REQUIRES EXTERNAL INTEGRATION** for partners) |
| **Laboratory Services** | **NOT IMPLEMENTED** | Zero matches in codebase | No lab directory, no test booking, no home collection, no report ingestion (**REQUIRES EXTERNAL INTEGRATION** for partners) |
| **Discharge & Recovery** | **NOT IMPLEMENTED** | Mentioned in static copy on `LandingPage` & `DoctorsRecordsPage` | No discharge checklist, no discharge-ambulance scheduling link, no med schedule/reminders, no recovery tracking |
| **Notifications & Comms** | **PARTIALLY IMPLEMENTED** | Persistent in-app JSON notifications + `GET /api/notifications` + `mark-read` | No Web Push, no real SMS/DLT, no email, no WhatsApp (**REQUIRES EXTERNAL INTEGRATION**); no notification preferences UI |
| **Accessibility & i18n** | **PARTIALLY IMPLEMENTED** | Phase 1.1/1.2/1.3B: skip link, focus rings, `11px` floor, `44px` touch targets, labelled forms, WAI-ARIA tabs/dialogs, `prefers-reduced-motion`, `aria-live`; `seed_data.py` holds `region.languages` metadata | Zero UI translations (English only at runtime), no Telugu/Hindi/Urdu switching, no voice input, no screen-reader/Playwright verification |

---

## 5. Security, Backend & Database Readiness

| Capability | Classification | Evidence | Gap to Production |
| :--- | :--- | :--- | :--- |
| Password hashing (Argon2id) & HttpOnly cookies | **IMPLEMENTED AND VERIFIED** | `backend/security.py`, `backend/tests/test_security.py` (`12/12` pass) | Add MFA/TOTP for staff roles, refresh rotation, Redis/PG rate limiting |
| RBAC & cross-patient / cross-hospital isolation | **IMPLEMENTED AND VERIFIED** | Server-side identity scoping in `backend/main.py` (`test_security.py` passes) | Expand to 9 roles & resource-level ABAC (`FamilyPermission`, partner org IDs) |
| Consent API (DPDP foundation) | **PARTIALLY IMPLEMENTED** *(Backend Only)* | `GET/POST /api/consents`, `POST /api/consents/{id}/withdraw` + `api.js` helpers | **No frontend UI exists yet**; enforce consent checks dynamically on sharing/messaging |
| Audit log storage & API | **PARTIALLY IMPLEMENTED** *(Backend Only)* | Append-only sanitized `audit.jsonl` + `GET /api/audit-logs` | **No Admin UI viewer**; move to tamper-evident PostgreSQL table |
| PostgreSQL + PostGIS + Alembic | **NOT IMPLEMENTED** *(Design Only)* | `PULSEROUTE_DATABASE_DESIGN.md`, `SCHEMA_REFERENCE.md`, `MIGRATION_PLAN.md` | Not installed, no SQLAlchemy models, no Alembic migrations yet (`store.json` active) |
| Encrypted object storage for files | **NOT IMPLEMENTED** | `DoctorsRecordsPage.jsx` file input stays in browser RAM only | S3/MinIO India region + KMS encryption + pre-signed URLs + AV scan |
| External secrets / env isolation | **PARTIALLY IMPLEMENTED** | Ephemeral dev `JWT_SECRET_KEY` fallback in `security.py` | Managed secret store (Vault/Cloud Secret Manager) + mandatory prod boot check |

---

## 6. Role-Specific Portals Audit (9 Target Roles)

| Role | Portal Exists? | Status | Missing Capabilities |
| :--- | :---: | :--- | :--- |
| Patient / Bystander | Yes (`/patient`) | **PARTIALLY IMPLEMENTED** | Plan & Book hub, QR card, real doc upload, consent center, offline PWA |
| Family / Caregiver | No | **NOT IMPLEMENTED** | Dedicated role, invite flow, granular permissions, `/family` dashboard |
| Ambulance Operator / Dispatcher | No | **NOT IMPLEMENTED** | Dedicated role, `/dispatch` portal, fleet/crew CRUD, quote & accept workflow, live GPS ingest |
| Hospital Administrator | Yes (`/hospital-portal`) | **PARTIALLY IMPLEMENTED** | Nurses/specialists fields, scheduled slot manager, capacity audit history, transfer desk |
| Doctor / Medical Staff | Partial (`/doctors` shared) | **NOT IMPLEMENTED** *(No Staff Portal)* | `/doctor-portal`, queue of consults, accept/complete, video room, signed E-Rx, lab orders |
| Pharmacy | No | **NOT IMPLEMENTED** | Dedicated role, `/pharmacy-portal`, E-Rx queue, fulfillment tracking |
| Laboratory | No | **NOT IMPLEMENTED** | Dedicated role, `/lab-portal`, bookings, report upload & verification |
| Insurance / Scheme Support | No | **NOT IMPLEMENTED** | Dedicated role, `/afford-portal`, PM-JAY/Aarogyasri packages, pre-auth queries |
| Platform Administrator | Yes (`/admin`) | **PARTIALLY IMPLEMENTED** | Audit-log viewer UI, partner onboarding/verification, user/role management, SLA dashboard |
