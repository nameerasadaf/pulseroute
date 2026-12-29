# PULSEROUTE — Stage 0.5 Report: Hyderabad Simulated Demo Environment

**Date:** 20 December 2026  
**Pre-Stage-0.5 Git Checkpoint:** `d3ed0d0` (`tag: pre-stage-0-5-checkpoint`)  
**Pre-Stage-0.4 Git Tag Verified:** `3987c95` (`tag: pre-stage-0-4-checkpoint`)  
**Store Backup Created:** `.backups/store.json.pre-stage-0-5-20261220.bak` (`SHA-256: f9bc7cd59064ae4c24fa4b53b740eea2b72f1affb949087fb1ab4eed217af6b1`)  
**Scope:** Simulated Hyderabad demo data preparation only — zero real hospitals impersonated, zero auth/security logic weakened, zero database migrations, zero Stage 0.3 doc changes, zero deployments.

> **Important Safety Notice:** **ALL** facilities, bed/ICU counts, doctors, staff counts, ambulances, ETAs, and notification previews in this dataset are **FICTIONAL / SIMULATED (`is_simulated: true`, `data_source: "simulated"`, `verification_status: "unverified"`)**. None are real hospitals, none are verified or operational, and OSRM routes explicitly state **"OSRM Estimate (No Live Traffic)"**. Always dial **112** for real emergencies.

---

## 1. Simulated Hyderabad Facilities (All 7 Requested Areas + Nearest Stabilization Clinic)

| Hospital ID | Fictional Facility Name | Area | Coords (Lat, Lng) | Primary Demo Role | Beds / ICU / ER |
|-------------|-------------------------|------|-------------------|-------------------|-----------------|
| `hosp-hyd-punjagutta-clinic` | CityCare Stabilization Clinic (Demo) | Punjagutta *(nearest)* | `17.4215, 78.4518` | Stabilization only (no ICU/Cath Lab/Stroke/Trauma OT/NICU/Burns) | 24 / 0 / 6 |
| `hosp-hyd-banjara-cardiac` | Pulse Demo Heart & Vascular Centre | **Banjara Hills** | `17.4156, 78.4347` | Cardiac hub (Cath Lab, Cardiac ICU, ECMO) | 180 / 36 / 20 |
| `hosp-hyd-secbad-trauma` | TwinCity Trauma & Neuro Simulation Hospital | **Secunderabad** | `17.4399, 78.4983` | Level 1 Trauma & Acute Stroke Unit | 260 / 44 / 28 |
| `hosp-hyd-gachibowli-multi` | Hyderabad Demo Care Multi-Speciality | **Gachibowli** | `17.4401, 78.3489` | West-corridor tertiary multi-speciality | 380 / 58 / 32 |
| `hosp-hyd-malakpet-maternity` | Charminar Demo Mother & Child Hospital | **Malakpet** | `17.3728, 78.4960` | Maternity & NICU Level III | 140 / 18 / 14 |
| `hosp-hyd-lbnagar-general` | Sagar Emergency Demo Medical Centre | **LB Nagar** | `17.3457, 78.5522` | Secondary general ER (no Cath Lab) | 165 / 20 / 16 |
| `hosp-hyd-kukatpally-pulmo` | KPHB Pulmonology Demo Hospital | **Kukatpally** | `17.4948, 78.3996` | Respiratory / Pulmonology ICU & ventilators | 150 / 30 / 16 |
| `hosp-hyd-uppal-burns` | Musi Burns & Reconstructive Demo Centre | **Uppal** | `17.4058, 78.5591` | Dedicated Burns ICU & skin bank | 95 / 16 / 12 |

- **Region metadata:** `IN-TG-HYD` (`Hyderabad, Telangana, IN`), emergency helpline `112`, ambulance reference `108`.
- **Total simulated sample beds:** `1,394` across 8 unverified fictional facilities (computed dynamically on LandingPage, never hardcoded).
- **Default pickup reference:** `Punjagutta Circle, Central Hyderabad (Demo)` (`17.4239, 78.4483`).
- **Doctors:** `7` clearly labeled `(Demo)` fictional profiles mapped to valid Hyderabad facility IDs with regional languages (`Telugu`, `Hindi`, `Urdu`, `English`).

---

## 2. Files Changed
- **Backend:**
  - `backend/seed_data.py` — replaced Bengaluru seed with `HYDERABAD_REGION` + 8 simulated Hyderabad facilities + 7 demo doctors + linked sample requests/ambulance/notifications/Rx/appointments.
  - `backend/matching.py` — updated urban corridor comment to remove Bengaluru reference (zero algorithm changes).
  - `backend/data/store.json` — preserved all **4 original login accounts & exact Argon2id `password_hash`**, added non-login placeholder `user-patient-demo2` (`is_active: false`, `password_hash: null`) to eliminate the pre-existing orphan FK on `REQ-2026-1042`, remapped all IDs/coords/labels cleanly to Hyderabad, zero records deleted.
  - `backend/tests/test_security.py` — updated test hospital IDs & coordinates to Hyderabad (zero assertions weakened).
- **Frontend:**
  - `frontend/src/data/demoSeed.js` — exact client-side public fallback mirror (`HYDERABAD_PRESETS`, 8 facilities, 7 doctors).
  - `frontend/src/components/LeafletMap.jsx` — default center updated to Hyderabad `[17.4239, 78.4483]`, legend updated to `Demo Hospital (Sim)`, OSRM badge explicitly states **`OSRM Estimate (No Live Traffic)`**.
  - `frontend/src/components/Footer.jsx` — updated demo desk address to Punjagutta, Hyderabad, Telangana 500082.
  - `frontend/src/pages/LandingPage.jsx`, `HospitalsPage.jsx`, `HospitalPortalPage.jsx`, `EmergencyMatchPage.jsx`, `AmbulancePage.jsx`, `AdminDashboardPage.jsx` — replaced Bengaluru copy/presets/defaults with Hyderabad demo references and dynamic facility/bed counts.

---

## 3. Verification Results
1. **Backend security tests (`pytest -v backend/tests/test_security.py`):** **`12 passed, 0 failed`** (`8.96s`).
2. **Frontend production build (`npm run build --prefix frontend`):** **Passed** (`13.60s`).
3. **Dataset & referential integrity validation:**
   - All **7 required areas** present (`Banjara Hills`, `Secunderabad`, `Gachibowli`, `Malakpet`, `LB Nagar`, `Kukatpally`, `Uppal`) + Punjagutta clinic.
   - All hospital IDs unique; all coords inside Hyderabad bounds (`17.2–17.65, 78.2–78.7`).
   - Every hospital has `is_simulated=True`, `data_source="simulated"`, `verification_status="unverified"`, valid `last_capacity_updated_at`/`updated_at`, and consistent bed/ICU/ER totals.
   - **Zero orphan FKs** across users, doctors, emergency requests, ambulances, prescriptions, appointments, and medical documents.
   - All **4 original login accounts** verified against Argon2id `"demo"` hash.
4. **Matching engine & cross-language parity (Python vs JS, 7 categories × 8 facilities = 56 pairs):** **`PASSED — 0 diffs!`**
   - `cardiac` → #1 `Pulse Demo Heart & Vascular Centre` (`99/100, 2.3 km`) | Clinic: `31/100` | `bypassed=True`
   - `trauma` → #1 `TwinCity Trauma & Neuro Simulation Hospital` (`97/100, 7.4 km`) | Clinic: `24/100` | `bypassed=True`
   - `breathing` → #1 `KPHB Pulmonology Demo Hospital` (`96/100, 12.4 km`) | Clinic: `19/100` | `bypassed=True`
   - `stroke` → #1 `TwinCity Trauma & Neuro Simulation Hospital` (`97/100, 7.4 km`) | Clinic: `19/100` | `bypassed=True`
   - `maternity` → #1 `Charminar Demo Mother & Child Hospital` (`97/100, 10.0 km`) | Clinic: `25/100` | `bypassed=True`
   - `burns` → #1 `Musi Burns & Reconstructive Demo Centre` (`95/100, 15.7 km`) | Clinic: `19/100` | `bypassed=True`
   - `other` → #1 `Hyderabad Demo Care Multi-Speciality` (`96/100, 14.1 km`) | Clinic: `71/100` | `bypassed=True`
   - Every match result has `is_confirmed === False` for all hospitals.
5. **Bengaluru leftover scan (active runtime code & `store.json`):** **`CLEAN` — zero remaining references.** *(Historical audit/design docs & `.backups/` intentionally retained untouched.)*
6. **Backup integrity:** `pulseroute-pre-phase0-20261220.tar.gz` and `store.json.pre-phase0.bak` verified `OK`.

---

## 4. Phase 0 Status Summary
- Stage 0.1 — Backup & Git Checkpoint: **Complete**
- Stage 0.2 — Security Foundation (Checkpoints A & B): **Complete**
- Stage 0.3 — PostgreSQL + PostGIS + Alembic Design: **Complete**
- Stage 0.4 — Bug Fixes & Data Accuracy: **Complete**
- Stage 0.5 — Simulated Hyderabad Demo Environment: **Complete**

Ready for your review and decision on the next phase (e.g., Phase 1: 9-domain functional colour system, Telugu/Hindi/Urdu/English i18n, and accessible UI polish — or PostgreSQL + PostGIS implementation).
