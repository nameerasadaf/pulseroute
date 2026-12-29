# PULSEROUTE — Stage 0.4 Report: Existing Bug Fixes & Data Accuracy

**Date:** 20 December 2026  
**Pre-Stage-0.4 Git Checkpoint:** `3987c95` (`tag: pre-stage-0-4-checkpoint`)  
**Scope:** Bug fixes and data accuracy only — zero database changes, zero design-doc edits, zero `store.json` edits, zero new features, zero deployments.

---

## Summary of Fixes

| # | Bug | Root Cause | Files Changed | Fix Implemented |
|---|-----|------------|---------------|-----------------|
| 1 | **Navbar notification bell routing** | `Navbar.jsx` hardcoded `navigate('/patient?tab=notifications')` for all roles, and the mobile drawer had no Notifications button. | `frontend/src/components/Navbar.jsx`, `frontend/src/pages/HospitalPortalPage.jsx` | Added role-aware `getNotificationsRoute()` (`patient` → `/patient?tab=notifications`, `hospital_admin` → `/hospital-portal#staff-alerts`, `platform_admin` → `/admin`, `doctor` → `/doctors`), added `id="staff-alerts"` anchor on the Hospital Portal alerts card, and added a Notifications entry with unread badge inside the mobile drawer. |
| 2 | **PatientDashboard `?tab=` sync** | `useState(initialTab)` only initialized once on mount, ignoring subsequent `?tab=` changes (bell clicks while mounted, browser Back/Forward). | `frontend/src/pages/PatientDashboard.jsx` | Removed duplicate `tab` state; derived active tab directly from `searchParams.get('tab')` validated against `VALID_PATIENT_TABS` (default `'overview'`). `switchTab()` updates URL query params via `setSearchParams`, keeping Back/Forward history accurate with zero remounting. |
| 3 | **HospitalDetailPage `?hospitalId=` pass-through** | Detail page linked to `/emergency` with no `hospitalId`, and `EmergencyMatchPage` overwrote selection with `res.hospitals[0].id`. Logged-out form also defaulted to hardcoded `'Aarav Menon'` data. | `frontend/src/pages/HospitalDetailPage.jsx`, `frontend/src/pages/EmergencyMatchPage.jsx` | Detail page now links to `/emergency?hospitalId=<encoded id>` and clearly shows missing IDs without substituting another hospital. `EmergencyMatchPage` honors valid `?hospitalId=`, warns and leaves selection empty (`null`) on invalid IDs (never silently substituting), and removes hardcoded patient/allergy/phone defaults when unauthenticated. |
| 4 | **LandingPage matching score drift** | `LandingPage.jsx` used hardcoded `SAMPLE_DEMO_SCENARIOS` (`94`, `95`, `92`) that drifted from live engine output (`99`, `97`, `97`). Also, Python `round()` banker's rounding caused a 1-point drift vs JS `Math.round()` on `hosp-crestview` stroke (`34` vs `35`). | `frontend/src/pages/LandingPage.jsx`, `backend/matching.py` | Removed all hardcoded landing-page scores/distances/ETAs; preview now calls shared `rankHospitalsClient()` on `store.hospitals` + `store.default_location` and explicitly notes *"Unconfirmed — Recommendation only"*. Added deterministic `_round_half_up()` in `backend/matching.py` matching JS `Math.round()`. |
| 5 | **DoctorsRecordsPage hardcoded summary** | `records` tab hardcoded `Aarav Menon (42y)`, `O+`, `Penicillin, Shellfish`, `Hypertension, Mild Asthma` even when logged out or signed in as another user; `localDocs` didn't clear on logout; consultations passed fallback `'user-patient-1'`. | `frontend/src/pages/DoctorsRecordsPage.jsx` | Removed hardcoded patient details completely. Added auth gates on `records`, `prescriptions`, and `appointments` tabs. Derived summary strictly from authenticated `currentUser`, synced `localDocs` with server-scoped `store.medical_documents` (cleared on logout), added explicit empty states, and labeled doctor availability as `(Simulated)`. |
| 6 | **Hospital data freshness indicators** | `updated_at` existed in hospital records but was never displayed, and `HospitalsPage` cards hardcoded `"Pending Confirmation"` instead of truthful data-freshness metadata. | `frontend/src/lib/freshness.js` *(new)*, `frontend/src/components/StatusBadge.jsx`, `frontend/src/pages/HospitalsPage.jsx`, `frontend/src/pages/HospitalDetailPage.jsx`, `frontend/src/pages/EmergencyMatchPage.jsx` | Added pure `getHospitalFreshness()` helper and `<FreshnessBadge />` strictly distinguishing `simulated` (never called Live/Verified), `verified`, `stale` (> 60 min), `unverified`, and `unknown` (missing/invalid timestamp — never invents timestamps). Added freshness badges across directory cards, detail header, and ranked match cards. |

---

## Test Results

1. **Backend security & regression suite (`pytest -v backend/tests/test_security.py`):**
   - **Result:** `12 passed, 0 failed` (`11.07s`, 1 Starlette/AnyIO deprecation warning).
   - Verified auth, RBAC, role-spoofing denial, cross-patient & cross-hospital isolation, cookie CSRF, session revocation, audit redaction, rate limiting, and security headers remain intact.
2. **Cross-language matching score parity test (Python `matching.py` vs JS `matching.js` against live `store.json`):**
   - **First run:** Caught a real `1`-point drift on `stroke` / `hosp-crestview` (`PY: 34` vs `JS: 35`, Python banker's rounding).
   - **After `_round_half_up()` fix:** `PASSED — 0 diffs across all 7 categories × 10 hospitals (70 pairs)!`
     - `cardiac` #1: `hosp-aetheris` (`99`, `4.9 km`, `13 min`)
     - `trauma` #1: `hosp-nethravathi` (`97`, `6.5 km`, `17 min`)
     - `breathing` #1: `hosp-orion` (`97`, `8.9 km`, `23 min`)
     - `stroke` #1: `hosp-nethravathi` (`97`, `6.5 km`, `17 min`)
     - `maternity` #1: `hosp-kaveri` (`97`, `7.5 km`, `19 min`)
     - `burns` #1: `hosp-apexburns` (`96`, `7.3 km`, `19 min`)
     - `other` #1: `hosp-sahyadri` (`97`, `8.1 km`, `21 min`)
3. **Data-freshness unit tests (`node` importing `frontend/src/lib/freshness.js`):**
   - **Result:** `6 / 6 passed` (`simulated`, `verified`, `stale`, `null` timestamp → `unknown`, invalid timestamp → `unknown`, `unverified`).
4. **Static regression scan (`LandingPage`, `DoctorsRecordsPage`, `EmergencyMatchPage`, `Navbar`):**
   - **Result:** `CLEAN` — zero `SAMPLE_DEMO_SCENARIOS`, zero hardcoded `Aarav Menon` / `Penicillin, Shellfish`, zero `dangerouslySetInnerHTML`, zero `loginAsRole`, zero `localStorage.setItem`.
5. **Frontend production build (`npm run build --prefix frontend`):**
   - **Result:** `Passed` (`dist/index.html 1.27 kB`, `index-D3Q0eoyD.css 41.47 kB`, `index-DruePkDV.js 539.47 kB`, built in `16.28s`).
6. **Data & backup integrity:**
   - `backend/data/store.json`: **Unchanged byte-for-byte** (`SHA-256: f9bc7cd59064ae4c24fa4b53b740eea2b72f1affb949087fb1ab4eed217af6b1`).
   - `.backups/SHA256SUMS.txt`: Both archive and original store backup verified `OK`.
   - Stage 0.3 design docs (`PULSEROUTE_DATABASE_DESIGN.md`, `PULSEROUTE_SCHEMA_REFERENCE.md`, `PULSEROUTE_MIGRATION_PLAN.md`): **Unchanged**.

---

## Remaining Issues / Notes
- **Automated headless browser (Playwright) tests are not installed** in this environment; interactive click/Back-Forward DOM checks were verified through code inspection, state-derivation review, unit tests, parity tests, static scan, and production build. Adding Playwright E2E tests is recommended before pilot launch.
- **Bundle chunk warning (`539 kB`):** Pre-existing; route-level `React.lazy` code splitting is deferred for a dedicated performance pass.
- **Geographic scope:** Current simulated seed data is still Bengaluru (intentionally untouched until **Stage 0.5: Hyderabad Demo Preparation**).
- **Security confirmation:** All Stage 0.2 authentication, Argon2id, HttpOnly cookie, CSRF, rate-limit, audit-log, and RBAC protections remain intact. Platform is still a development prototype, not production-ready for real patient data.
