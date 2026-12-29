# PULSEROUTE — Complete Product Experience & Design Review Package

**Date:** 2026-12-21  
**Baseline:** `main` (`1b692e8`), Phase 1.3B untouched, 9-domain CSS variable system (`themes.css`) + `ui/` primitives active.  
**Scope:** Design review package **before** production route integration. No backend, DB, auth, matching, dependency, commit, tag, or Phase 1.3B edits.  
**Dev Preview URL:** `http://127.0.0.1:5174/theme-preview.html` *(completely excluded from `vite build` / `dist/`)*

---

## 1. Feature-Placement Matrix (Zero Silent Omissions)

Grounded directly in [PULSEROUTE_MASTER_PRODUCT_BLUEPRINT.md](file:///home/sadaf/pulseroute/PULSEROUTE_MASTER_PRODUCT_BLUEPRINT.md), [PULSEROUTE_FEATURE_GAP_MATRIX.md](file:///home/sadaf/pulseroute/PULSEROUTE_FEATURE_GAP_MATRIX.md), [PULSEROUTE_IMPLEMENTATION_ROADMAP.md](file:///home/sadaf/pulseroute/PULSEROUTE_IMPLEMENTATION_ROADMAP.md), and [PULSEROUTE_DATABASE_DESIGN.md](file:///home/sadaf/pulseroute/PULSEROUTE_DATABASE_DESIGN.md).

| Feature / Supporting Capability | Target Page / Domain Section | Current Code Status | API / External Dependency | Safe in Dev Preview? |
| :--- | :--- | :--- | :--- | :---: |
| **SOS & Official `112` Escalation** | Global Header/Disclaimer + `/emergency` (`PULSE EMERGENCY`) | **Implemented & Verified** (`tel:112` links) | None (native `tel:112`) | **Yes** |
| **Emergency Request & Category Tiles** | `/emergency` (`PULSE EMERGENCY`) | **Implemented & Verified** (1.3B) | `POST /api/emergency-requests` | **Yes** (sim preview) |
| **Self-Reported Urgency (Non-Diagnostic)** | `/emergency` (`PULSE EMERGENCY`) | **Partially Implemented** (1.3B, stored in `description`) | Optional PG column later | **Yes** |
| **6-Factor Clinical Suitability Matching** | `/emergency` (`PULSE EMERGENCY`) | **Implemented & Verified** on simulated data (`56/56` parity) | `POST /api/match` + live HIS later | **Yes** (labelled SIMULATED) |
| **Hospital Acceptance / Rejection Loop** | `/emergency` + `/hospital-portal` + `RequestStatusBanner` | **Simulated / Demo** | `POST /api/emergency-requests/{id}/decision` | **Yes** (honest Pending/Accepted) |
| **Emergency Handover Summary (`BRIDGE`)** | `/emergency` + `/doctors` (`PULSE PASS / BRIDGE`) + `AssistantDrawer` | **Simulated / Demo** (informal draft only) | Formal SBAR packet + ER ack table | **Yes** (sample packet) |
| **Emergency Ambulance Coordination** | `/ambulance` (`PULSE PATH`) | **Simulated / Demo** (`NOT DISPATCHED` stages 1–2) | Real dispatch partner API | **Yes** (marked `NOT DISPATCHED`) |
| **OSRM Route Estimate & Alternatives** | `/ambulance` (`PULSE PATH`) | **Partially Implemented** (single OSRM est., no live traffic) | Self-hosted OSRM / traffic API | **Yes** (single map, est. only) |
| **Scheduled Ambulance Booking (`Plan & Book` 1)** | `/plan/ambulance` (or `/ambulance` tab) (`PULSE PATH`) | **Not Implemented** | `scheduled_ambulance_bookings`, tariff engine, `/dispatch` portal | **Yes** (interactive demo flow) |
| **Hospital Discovery & Facilities** | `/hospitals` + `/hospitals/:id` (`PULSE READY`) | **Simulated / Demo** (8 Hyderabad demo facilities) | Verified onboarding + HIS/HMIS | **Yes** (labelled SIMULATED) |
| **Data Freshness Timestamps** | `/hospitals`, `/emergency`, `/hospital-portal` (`PULSE READY`) | **Implemented & Verified** (`freshness.js`) | Provider feed timestamps | **Yes** |
| **Bed / ICU / ER / Equipment / Staff Capacity** | `/hospital-portal` (`PULSE CAPACITY`) | **Simulated / Demo** (`nurses_on_duty` & `specialists_available` in `store.json` only) | `hospital_capacity_snapshots`, HIS sync | **Yes** (rings + dept bars, SIM) |
| **Blood Availability / Donation (`BLOOD`)** | `/hospitals` (`PULSE READY`) + `/emergency` callout | **Not Implemented** | Licensed Blood Bank / eRaktKosh partner API | **Yes** (honest `Partner Required`) |
| **Doctor Profiles & Specializations** | `/doctors` (`PULSE CARE`) | **Simulated / Demo** (7 demo doctors) | NMC/SMC verification | **Yes** (labelled SAMPLE) |
| **Appointment Booking (`Plan & Book` 2)** | `/plan/appointments` + `/doctors` (`PULSE CARE`) | **Partially Implemented** (`POST /api/consultations`, no slot lock/cancel/reschedule) | `appointment_slots`, Doctor Portal, Video SDK | **Yes** (slot picker + state demo) |
| **Video Consultations** | `/plan/appointments` (`PULSE CARE`) | **Not Implemented** | Managed WebRTC SDK + Telemedicine guidelines | **Yes** (mode toggle, marked Planned) |
| **Laboratory Services & Reports** | `/doctors` (`PULSE CARE`) + future `/lab-portal` | **Not Implemented** | NABL partner API + encrypted object storage | **Yes** (sample preview, Planned) |
| **Discharge & Recovery (`RECOVERY`)** | `/doctors` + `/patient` (`PULSE CARE`) | **Not Implemented** (copy mentions only) | `discharge_plans` + reminders queue | **Yes** (checklist preview) |
| **Post-Visit Feedback (`FEEDBACK`)** | Completion screens in `CARE` / `PATH` / `EMERGENCY` | **Not Implemented** | `feedback_entries` table | **Yes** (local demo widget) |
| **Pharmacy & Medicine Search / Refills** | `/doctors` Rx tab + future `/pharmacy-portal` (`PULSE PHARMACY`) | **Not Implemented** (1 static sample Rx) | Licensed pharmacy API, drug-license checks | **Yes** (clearly `SIMULATED / NOT VALID`) |
| **Treatment Cost Estimator (`COST CHECK`)** | `PULSE AFFORD` + non-blocking link in `Plan & Book` | **Not Implemented** (text fee string only) | Hospital tariff schedules | **Yes** (illustrative ranges only) |
| **PM-JAY / Telangana Aarogyasri / Insurance** | `PULSE AFFORD` + future `/afford-portal` | **Not Implemented** | Official NHA PM-JAY / Aarogyasri & TPA APIs | **Yes** (info only, no eligibility claim) |
| **Medical Records Timeline & Doc Upload** | `/doctors` Records tab + `/patient` (`PULSE PASS / BRIDGE`) | **Partially Implemented** (upload is **Frontend Only**, browser RAM) | S3/object storage (India region) + AV scan | **Yes** (session-only notice) |
| **Expiring Emergency QR Token** | `/patient` + `PULSE PASS / BRIDGE` | **Not Implemented** | `qr_tokens` table + revocable signed URLs | **Yes** (concept SVG, NO PHI) |
| **Consent Controls & Access Audit Trail** | `PULSE PASS / BRIDGE` + `/admin` | **Partially Implemented (Backend Only)** (`/api/consents`, `/api/audit-logs`) | Wire existing APIs to UI + PG RLS | **Yes** (sample audit preview) |
| **ABHA / ABDM Health Locker** | `PULSE PASS / BRIDGE` | **Not Implemented** | NHA ABDM Sandbox (M1/M2/M3) | **Yes** (status badge `PLANNED`) |
| **Family Circle, Caregiver Roles & Permissions (`CAREGIVER`)** | `/patient` + future `/family` (`PULSE FAMILY`) | **Partially Implemented** (contacts array only) | `family_circles`, `family_permissions`, invite flow | **Yes** (interactive permission demo) |
| **WhatsApp Opt-In & Zero-PHI Alerts** | `/patient` (`Contacts` & `Notifications`) (`PULSE FAMILY`) | **Simulated / Demo** (`WhatsAppAlertCard`, `DEMO / NOT CONNECTED`) | Meta WhatsApp Business Platform + templates + webhook | **Yes** (zero delivery claim) |
| **Offline PWA, Drafts & Sync Queue (`PULSE LITE`)** | Global App Shell + `EMERGENCY` / `Plan & Book` | **Not Implemented** | `manifest.json`, Workbox SW, IndexedDB + Web Crypto | **Yes** (interactive online/offline demo) |
| **Language Access (`TRANSLATE`)** | Global Header / Settings / `EMERGENCY` | **Not Implemented** (`region.languages` metadata only) | i18n JSON bundles (`en`/`te`/`hi`/`ur`) + optional STT | **Yes** (preview switcher marked demo) |
| **Accessibility Controls (`ACCESS`)** | Global Header / Settings | **Partially Implemented** (skip link, focus, 44px, reduced motion) | Optional high-contrast/font-scale toggle | **Yes** |
| **Help & Support (`HELP`)** | Global Footer / AssistantDrawer / `EMERGENCY` | **Partially Implemented** (`AssistantDrawer`, `112`) | Structured help center articles | **Yes** |

---

## 2. Page-by-Page Visual Design Specification (9 Distinct Compositions)

| # | Experience / Theme | Composition Blueprint (Deliberately Non-Identical) | Illustration / Visual Asset | Primary Data Visual / Interaction | Footer Treatment |
| :- | :--- | :--- | :--- | :--- | :--- |
| 1 | **PULSE EMERGENCY** (`emergency`, `#C9433A`) | Calm, single-purpose urgent stack: **prominent SOS / `112` bar** → icon category tiles → pickup & non-diagnostic urgency → live match progress & honest status card → handover summary + family alert status | Custom SVG pulse beacon + ECG vector (`EmergencyPulseIllustration`) | Interactive category selector, honest state switcher (`NOT DISPATCHED` / `PENDING` / `ACCEPTED`), factor `ScoreBar` | Deep coral `#361110`, `#F5A8A2` accent, `112` prominent |
| 2 | **PULSE PATH** (`route`, `#C77717`) | **Dual-mode journey workbench**: toggle `Emergency Corridor` ↔ `Scheduled Ambulance Booking` (`Plan & Book` Flow 1) beside **one purposeful route visual** (never repeated!), vehicle specs, fare estimate, and cancel/reschedule controls | Stylized SVG route corridor (`PathCorridorIllustration`) | Interactive route option toggle (`Fastest Est.` vs `Shortest`), scheduled booking form + transparent estimate, cancel/reschedule demo | Deep amber `#341E05`, `#F4C27D` accent |
| 3 | **PULSE READY** (`hospital`, `#147D72`) | **Architectural facility discovery catalog**: readiness summary strip → filter toolbar → wide structured hospital cards with freshness, emergency readiness, `BLOOD` availability notice, verified vs simulated badges | Hospital facade SVG (`HospitalReadinessIllustration`) | `SegmentedBedStrip`, search/ICU filter, freshness indicators | Deep teal `#082E2A`, `#7AD3C8` accent |
| 4 | **PULSE CAPACITY** (`capacity`, `#7547A8`) | **Operations analytics view**: 3 large `OccupancyRing` gauges → department capacity horizontal bar chart → equipment readiness matrix → staff counts (`Doctors`, `Nurses`, `Specialists`) | Modular ward/ICU grid SVG (`CapacityBedIllustration`) | Interactive department filter, SVG rings, horizontal department bars | Deep violet `#201133`, `#CBAEEB` accent |
| 5 | **PULSE CARE** (`doctor`, `#315EA8`) | **Split appointment studio** (`Plan & Book` Flow 2): specialty/mode (`In-Person`/`Video`) filter → doctor profile cards → **interactive slot-lock booking flow** → reminders/history + Labs + `RECOVERY` checklist + `FEEDBACK` widget | Clinician + schedule window SVG (`CareConsultIllustration`) | Live slot selector (`HOLD_PENDING` → `REQUESTED (DEMO)`), recovery milestone tracker | Deep indigo `#0F2040`, `#A2BEF0` accent |
| 6 | **PULSE PHARMACY** (`pharmacy`, `#47833B`) | **Medicine-continuity storefront**: medicine search → 4-step prescription workflow rail → pharmacy cards with stock freshness → refill request toggles (marked `DEMO / NOT VALIDATED`) + lab service link | Minimalist Rx & shield SVG (`PharmacyRxIllustration`) | Interactive medicine filter, refill toggle state | Deep leaf `#132B0F`, `#A3D49B` accent |
| 7 | **PULSE AFFORD** (`afford`, `#997016`) | **Editorial cost-transparency ledger**: non-blocking emergency banner → interactive **`COST CHECK`** estimator with visual proportional cost bar → 3-column scheme comparison (`PM-JAY`, `Aarogyasri`, `Private Insurance`) | Stacked estimate ledger + shield SVG (`AffordLedgerIllustration`) | Procedure selector updating itemised estimate bars (`ESTIMATE ONLY`) | Deep gold-umber `#2C2005`, `#E6C775` accent |
| 8 | **PULSE PASS / BRIDGE** (`records`, `#327FAD`) | **Privacy-first document vault**: category chips → chronological vertical medical timeline → session-only upload zone → **interactive expiring QR token concept** (`15m/2h/24h` + `Revoke`) → consent matrix + audit trail + ER handover packet | Health pass + shield SVG (`PassBridgeIllustration`) | Timeline filter, live QR TTL/revoke preview (abstract pattern, **no PHI**) | Deep sky-slate `#0D2638`, `#91C6E8` accent |
| 9 | **PULSE FAMILY** (`family`, `#B04C88`) | **Warm relationship & caregiving hub**: Family Circle member cards with avatars & roles → **interactive granular permission toggles** + instant revoke → **`WhatsAppAlertCard` (`DEMO / NOT CONNECTED`)** → caregiver coordination feed | Connected care-circle SVG (`FamilyCircleIllustration`) | Live permission/revoke toggles, consent-based WhatsApp opt-in + Zero-PHI template | Deep rose `#331026`, `#E6A5CB` accent |

---

## 3. Honesty & Functional Interaction Checklist (Dev Preview)

Every interactive control in `http://127.0.0.1:5174/theme-preview.html` performs a real local state update — zero decorative dead buttons:

- [x] **9-domain switcher** swaps complete `[data-pr-theme]` canvas, header, body, cards, controls, badges, and footer.
- [x] **`Compare 3 Pages` view** renders `Emergency`, `Hospitals (PULSE READY)`, and `Family` side by side with visibly different layouts and footers.
- [x] **`Mobile (390px)` toggle** uses a real `390×780` `<iframe>` so Tailwind responsive breakpoints match real phones.
- [x] **`PULSE LITE` offline simulator** toggles `ONLINE` ↔ `OFFLINE` and updates sync badges (`NOT SENT`, `PENDING SYNC`, `SENT`, `CONFIRMED`).
- [x] **`TRANSLATE` / `ACCESS` / `HELP` utility bar** switches demo preview language hint (`EN`/`TE`/`HI`), toggles readable font-size boost, and opens concise `112` help panel.
- [x] **Emergency:** category tile selection, self-reported urgency pill (non-diagnostic), status pill preview (`NOT DISPATCHED` / `PENDING` / `ACCEPTED`).
- [x] **Path (`Plan & Book` 1):** switches between `Emergency Corridor` and `Scheduled Ambulance`, toggles route estimate, submits demo scheduled booking, allows cancel/reschedule state transition (`REQUESTED — Not Confirmed`).
- [x] **Ready:** live search + `ICU Open Only` filter over simulated facilities + honest `BLOOD` bank integration notice.
- [x] **Capacity:** interactive department filter updating capacity readout + SVG `OccupancyRing` gauges + `Doctors`/`Nurses`/`Specialists` strip.
- [x] **Care (`Plan & Book` 2):** consultation mode toggle (`In-Person` / `Video`), interactive slot picker (`REQUESTED (DEMO)`), recovery checklist toggles, and interactive feedback selector.
- [x] **Pharmacy:** live medicine search + refill toggle clearly marked `DEMO / NOT VALIDATED`.
- [x] **Afford:** interactive `COST CHECK` procedure picker updating itemised estimate bars (`ESTIMATE ONLY`).
- [x] **Pass / Bridge:** record category filter, QR token TTL selector (`15m` / `2h` / `24h`) & instant `Revoke` button (**abstract SVG only — zero PHI**).
- [x] **Family:** interactive caregiver permission & revoke toggles + `WhatsAppAlertCard` (`DEMO / NOT CONNECTED`, opt-in switch, zero-PHI template).

---

## 4. Major Integration & Implementation Gaps Before Production Rollout

1. **PostgreSQL + PostGIS + Alembic** (Phase 2) required before scheduled ambulance bookings, slot locking, family permissions, QR token revocation, and persistent feedback/cost tables.
2. **Real External Providers Required** (never simulated as live):
   - Hospital HIS/HMIS feeds & verified capacity/equipment status.
   - Real ambulance fleet dispatch + vehicle GPS telemetry + licensed live-traffic routing.
   - **Meta WhatsApp Business Platform** (Business Verification, approved utility templates, signed webhook, `STOP` auto-revoke).
   - **TRAI DLT** SMS + Web Push.
   - Video consultation WebRTC SDK + NMC/SMC doctor registration checks.
   - Licensed Pharmacy inventory API & NABL Laboratory report API.
   - **eRaktKosh / Blood Bank** partner API for real blood availability.
   - **NHA ABDM Sandbox** (M1/M2/M3) for ABHA & Health Locker.
   - Official **PM-JAY / Telangana Aarogyasri** datasets/APIs & TPA cashless desks.
   - Encrypted **India-region object storage** (S3/MinIO) for real document uploads.
3. **PULSE LITE Service Worker & Encrypted Offline Storage** (`manifest.json`, Workbox, IndexedDB + Web Crypto) — planned for Phase 4.
4. **Full Runtime i18n (`te`/`hi`/`ur`/`en`) & Voice STT** — planned for Phase 5.
5. **Visual Screenshots Note:** Automated Playwright/Chromium is unavailable in this environment and prior local `127.0.0.1:5173` browser subagent access was declined at the permission prompt — **no agent-captured screenshots are included or claimed**. Please inspect `http://127.0.0.1:5174/theme-preview.html` visually at Desktop and `Mobile (390px)` widths.
