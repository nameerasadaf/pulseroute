# PULSEROUTE — Master Implementation Roadmap

**Date:** 2026-12-21  
**Planning Principle:** Ship safety, core architecture, and dual-journey usability *before* partner/regulated external integrations. Every phase preserves working features and passes automated security, parity, and build gates.

```mermaid
flowchart LR
    P1["Phase 1: UI Finish & Visual Identity"] --> P2["Phase 2: PostgreSQL + PostGIS Core"]
    P2 --> P3["Phase 3: Plan & Book + Staff Portals"]
    P3 --> P4["Phase 4: PULSE LITE Offline PWA"]
    P4 --> P5["Phase 5: Family, QR & Consent UI"]
    P5 --> P6["Phase 6: Comms & PULSE WHATSAPP"]
    P6 --> P7["Phase 7: Live Partners, Pharmacy & Labs"]
    P7 --> P8["Phase 8: ABDM, AFFORD & Prod Hardening"]
```

---

## Phase 1 — Close Emergency UI & Roll Out Visual Identity (`1.3B` → `1.3C`)
**Priority:** P0 (Immediate — no backend or package changes)  
**Prerequisite:** User review of uncommitted Phase 1.3B + manual browser check.

| Step | Deliverables | Acceptance Gate |
| :--- | :--- | :--- |
| **1A. Close 1.3B** | Commit & tag approved Phase 1.3B emergency UI (`phase-1-3b-complete`) | 12/12 security tests, 56/56 matching parity, `vite build` pass |
| **1B. 1.3C Visual Identity** | Execute `1.3C-1` → `1.3C-6` from [PULSEROUTE_PHASE_1_3C_VISUAL_REDESIGN_PLAN.md](file:///home/sadaf/pulseroute/PULSEROUTE_PHASE_1_3C_VISUAL_REDESIGN_PLAN.md): shared domain primitives, domain-aware `Navbar`/`AccessibleTabs`, distinct `Patient Hub` (`#B04C88`) vs `Hospital Directory` (`#147D72`/`#7547A8`), `Doctors`/`Records`/`Pharmacy` per-tab theming, `Footer` Hyderabad `040` demo number | Zero regressions; clean visual verification at `1280×800` & `390×844` |

---

## Phase 2 — PostgreSQL + PostGIS + Alembic Foundation
**Priority:** P0 (Unblocks all new portals, bookings, queues & real security)  
**Dependencies:** Approved Stage 0.3 design docs ([PULSEROUTE_DATABASE_DESIGN.md](file:///home/sadaf/pulseroute/PULSEROUTE_DATABASE_DESIGN.md), [PULSEROUTE_MIGRATION_PLAN.md](file:///home/sadaf/pulseroute/PULSEROUTE_MIGRATION_PLAN.md)).

- Provision PostgreSQL 16 + PostGIS (`dev` & `staging`).
- Implement SQLAlchemy 2.x models & Alembic migrations for existing `store.json` entities **plus** foundation tables for sessions, revocations, append-only audit logs, consents, and spatial indexes (`GEOGRAPHY(POINT, 4326)`).
- Move rate limiting & session revocation out of dev JSON/memory into PostgreSQL/Redis.
- Migrate `store.json` demo records cleanly with automated reconciliation (counts, Argon2id hashes, saved hospitals, emergency IDs).
- **Also expose existing hidden backend capabilities:** Admin Audit-Log Viewer UI (`GET /api/audit-logs`) and Patient Consent Center UI (`GET/POST/withdraw /api/consents`).
- **Exit Gate:** Dual-run parity checks pass; backup/restore drill tested; zero data loss.

---

## Phase 3 — Plan & Book Hub + Core Operational Portals
**Priority:** P1 (Completes the two-journey platform architecture)  
**Dependencies:** Phase 2 (PostgreSQL transactions, slot locking, constraints).

### 3A. Separate "Plan & Book" Journey (`/plan`)
- Add top-level nav separation: **`Emergency`** (`#C9433A`, immediate, zero gates) vs **`Plan & Book`** (`#147D72`/`#315EA8`, scheduled).
- **Scheduled Ambulance Booking (`/plan/ambulance`):**
  - Tables: `ambulance_operators`, `ambulance_vehicles`, `scheduled_ambulance_bookings`, `ambulance_tariff_rules`.
  - Endpoints: fare estimate, create booking (idempotent), provider accept/reject, cancel, reschedule, journey check-ins.
  - Clearly label estimates & non-live tracking.
- **Doctor & Hospital Appointments (`/plan/appointments`):**
  - Tables: `doctor_schedules`, `appointment_slots` (with unique slot-lock constraints), `appointments` (extended lifecycle), `video_sessions`.
  - Endpoints: real slot availability, hold slot, book `In-Person` or `Video`, doctor confirm/reject, cancel, reschedule, appointment history.
  - Integrate a managed video SDK (external dep) only after doctor registration & Telemedicine Guideline checks.

### 3B. Launch Missing Core Staff Portals
- **Doctor Portal (`/doctor-portal`):** Own consult queue, confirm/complete appointments, schedule management, digital E-Rx drafting (demo until signed/registered).
- **Ambulance Operator / Dispatcher Portal (`/dispatch`):** Fleet & crew CRUD, emergency dispatch inbox (when integrated), scheduled booking quotes & accept/decline, journey stage updates.
- **Hospital Portal Enhancements (`/hospital-portal`):** Surface existing `nurses_on_duty` & `specialists_available` fields, capacity update audit history, scheduled appointment calendar, structured **PULSE BRIDGE** ER handover acknowledgement.

---

## Phase 4 — PULSE LITE (Offline-First PWA)
**Priority:** P1 (Critical for low-connectivity emergency reliability in India)  
**Dependencies:** Phase 1 & stable API contract from Phase 2/3.

- Add `frontend/public/manifest.json`, icons (192/512/maskable), and Vite PWA/Workbox service worker (`vite-plugin-pwa`).
- Cache app shell, offline fallback page, and **always-accessible `112` emergency card**.
- Encrypt local offline emergency profile snapshot (Web Crypto API, user-initiated, wiped on logout — never plain `localStorage`).
- Add IndexedDB offline queue for emergency/booking drafts with **idempotency keys**, retry/backoff, duplicate prevention, and `last synced` timestamps.
- Show explicit sync badges everywhere: `NOT SENT`, `QUEUED`, `SENT`, `PENDING`, `CONFIRMED`.
- Cache read-only Hyderabad hospital directory & basic metadata for offline viewing.

---

## Phase 5 — PULSE FAMILY, PULSE PASS (QR) & Secure File Storage
**Priority:** P1–P2  
**Dependencies:** Phase 2 (DB) + Phase 4 (secure offline profile).

- **Object Storage (India Region):** Replace browser-memory-only file picker in `DoctorsRecordsPage` with encrypted S3-compatible bucket uploads, MIME/size checks, AV scan, and short-lived pre-signed download URLs.
- **PULSE PASS Emergency QR:** Cryptographic opaque tokens (`qr_tokens` table) with configurable TTL (e.g., 15m/2h/24h), instant revocation, read-only minimal emergency view (blood group, critical allergies, emergency contacts), and access audit log entry on every scan.
- **PULSE FAMILY (`/family`):** New `family_caregiver` role, phone/email invite acceptance, granular category permissions (`emergency_status`, `live_location`, `appointments`, `documents`), instant revoke, full audit trail.
- **Accessibility & Multilingual (i18n):** Complete Telugu (`te`), Hindi (`hi`), and English (`en`) UI translations (add Urdu `ur` next), Noto regional web fonts, plus opt-in voice intake (Web Speech API / Bhashini evaluation) feeding non-diagnostic form fields.

---

## Phase 6 — Multi-Channel Notifications & PULSE WHATSAPP
**Priority:** P2  
**Dependencies:** Phase 2 (queue/outbox), Phase 3 (booking events), Phase 5 (granular consent), **External Meta & TRAI approvals**.

- **Unified Notification Outbox & Worker:** Background queue (Redis + ARQ/Celery) with retry/DLQ, user channel preferences, and delivery logs.
- **Push Notifications:** Standard Web Push (VAPID) for PWA install users.
- **SMS & Email:** TRAI DLT-registered Indian SMS provider + transactional email (SES/Postmark).
- **PULSE WHATSAPP (Official Meta Business Platform):**
  - Business Verification + phone number onboarding + approved utility templates.
  - OTP-verified account linking + double opt-in consent (`whatsapp_bindings` table).
  - Outbound non-PHI alerts with short-lived authenticated links (`/s/<token>`) for: emergency updates, hospital accept/decline, scheduled ambulance status, appointment reminders, consented family alerts, lab/E-Rx ready alerts.
  - Signed webhook receiver for delivery receipts + instant `STOP` opt-out consent withdrawal.

---

## Phase 7 — Ecosystem Expansion: Pharmacy, Labs, Discharge & Live Maps
**Priority:** P2–P3  
**Dependencies:** Legal/partner agreements + Phase 2–6 foundations.

- **Pharmacy Module & `/pharmacy-portal`:** Partner onboarding (drug license verification), E-Rx consent sharing, generic/price comparison, pickup/delivery order tracking.
- **Laboratory Module & `/lab-portal`:** Partner onboarding (NABL/accreditation), diagnostic test catalog, home collection booking, encrypted report upload → doctor alert + `PULSE WHATSAPP` "report ready" link.
- **Discharge & Recovery Workflow:** Discharge checklist connecting Hospital Portal → Scheduled Ambulance (`B1`) → Pharmacy (`E-Rx`) → Lab follow-ups → Doctor follow-up appointment (`B2`) → Family updates.
- **PULSE PATH Traffic & Telemetry Upgrade:** Self-hosted OSRM or licensed traffic API (Google Routes / Mappls / HERE) with explicit `Live Traffic` vs `Estimate` badge; dynamic rerouting; real ambulance GPS webhook ingestion.
- **Live Hospital HIS/HMIS Sync:** HL7 FHIR / partner API adapters feeding `PULSE READY` with automated staleness cutoffs.

---

## Phase 8 — ABDM, PULSE AFFORD & Production Hardening
**Priority:** P3 (Regulated external integrations & launch gate)  
**Dependencies:** Institutional partnerships, legal sign-off, security audit.

- **ABDM / ABHA Integration:** NHA Sandbox → M1 (ABHA creation/verification), M2 (HIP/records), M3 (HIU consent-based sharing) under `PULSE PASS`.
- **PULSE AFFORD & `/afford-portal`:**
  - Treatment cost range estimator (clearly marked estimates).
  - PM-JAY & Telangana Aarogyasri empanelled hospital discovery (official datasets/APIs).
  - Insurance policy wallet, cashless network lookup, pre-auth & claim tracking *(always decoupled from emergency access)*.
- **Production Security & Operations Gate:**
  - Third-party VAPT & penetration testing.
  - WCAG 2.2 AA manual + screen-reader (NVDA/TalkBack/VoiceOver) certification.
  - DPDP compliance audit, privacy policy, grievance officer workflow, data-retention automation.
  - Multi-AZ backups, PITR recovery drill, observability (Prometheus/OpenTelemetry/Sentry with PHI scrubbing), incident response runbook, load testing.
  - **Only after all gates pass:** Controlled Hyderabad pilot with real partner hospitals and verified emergency protocols.

---

## Summary Priority & Dependency Table

| Phase | Core Deliverable | External Approvals / Vendors Needed | Blocks |
| :--- | :--- | :--- | :--- |
| **1** | Phase 1.3B closure + 1.3C visual identity | None | — |
| **2** | PostgreSQL/PostGIS + Alembic + Consent/Audit UI | Managed DB hosting (staging/prod) | Phases 3–8 |
| **3** | Plan & Book + Doctor/Dispatch/Hospital Portals | Video SDK (for tele-consults only) | Phases 6–7 |
| **4** | PULSE LITE installable offline-first PWA | None | Reliable field pilot |
| **5** | Family Circle + QR Pass + Object Storage + i18n | Cloud S3 India region, STT/Bhashini (optional) | Phases 6–8 |
| **6** | Notification Queue + Push/SMS + PULSE WHATSAPP | **Meta Business Verification, TRAI DLT** | Real-world alerts |
| **7** | Pharmacy, Labs, Discharge, Live Traffic/HIS | **Partner MOUs, Map traffic API, HIS APIs** | Full ecosystem |
| **8** | ABDM, PULSE AFFORD, VAPT & Launch Gate | **NHA/ABDM, PM-JAY/Aarogyasri, VAPT, Legal** | Public healthcare launch |
