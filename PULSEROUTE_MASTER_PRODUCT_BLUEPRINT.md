# PULSEROUTE — Master Product Blueprint

**Tagline:** Right Care. Right Hospital. Right Route. Right Time.  
**Pilot Region:** Hyderabad, Telangana, India (architected for Telangana & pan-India expansion)  
**Document Type:** Product Architecture & Workflow Blueprint (Audit Only — No Code Changes)  
**Source of Truth:** Current repository at `main` (`1b692e8` + uncommitted Phase 1.3B emergency UI work)

---

## 1. Platform Vision & Core Safety Principles

PULSEROUTE is evolving from an emergency hospital-matching prototype into a **connected, multi-role healthcare coordination platform** serving patients, families, ambulance operators, hospitals, doctors, pharmacies, laboratories, insurance/scheme desks, and platform administrators.

### Non-Negotiable Safety & Product Invariants
1. **Emergency First, Zero Friction:** Emergency Assistance (`/emergency`) is permanently decoupled from **Plan & Book**. Scheduling, fare calculation, insurance verification, or payment steps must **never** delay emergency care.
2. **Official Helpline First:** India's emergency number **112** stays visible and tappable across all screens, offline shells, and escalation paths. PULSEROUTE coordinates alongside — never claims to replace — official emergency services.
3. **Radical Data Honesty:** Every metric, bed count, ETA, route, doctor slot, ambulance stage, and notification must explicitly label whether it is **Live/Verified**, **Estimated**, **Stale**, **Unverified**, **Pending**, **Simulated/Demo**, or **Unavailable**.
4. **No Fake Acceptance or Dispatch:** A hospital is never shown as confirmed until explicitly accepted via an authorized hospital workflow. An ambulance is never shown as dispatched until a real dispatch integration confirms it.
5. **WhatsApp Is a Channel, Not a Database:** Messages must carry minimal non-sensitive alerts and expiring authenticated links — never raw clinical records, diagnoses, or unencrypted PHI.
6. **Least-Privilege & DPDP Readiness:** Server-side RBAC, resource-level isolation, explicit revocable consent, encrypted storage/transit, and sanitized append-only audit logs across every role and partner integration.

---

## 2. Dual Primary Booking Architecture

```mermaid
flowchart TD
    Entry["PULSEROUTE Home / PWA"] --> Emg["A. EMERGENCY ASSISTANCE"]
    Entry --> Plan["B. PLAN & BOOK"]

    Emg --> EmgDetails["Category + Self-Reported Context + Pickup"]
    EmgDetails --> EmgMatch["Clinical Suitability Matching"]
    EmgMatch --> EmgHosp["Hospital Request: Pending Confirmation"]
    EmgMatch --> EmgAmb["Emergency Ambulance or Own Transport"]
    EmgHosp --> EmgFam["Consent-Based Family Alerts & Handover"]
    EmgAmb --> EmgFam

    Plan --> SchedAmb["B1. Scheduled Ambulance Booking"]
    Plan --> DocAppt["B2. Doctor & Hospital Appointments"]

    SchedAmb --> SA1["Pickup, Destination, Date/Time & Vehicle Type"]
    SA1 --> SA2["Fare Estimate (Transparent Breakdown)"]
    SA2 --> SA3["Booking Request -> Provider Confirmation"]
    SA3 --> SA4["Reschedule / Cancel / Track Journey"]

    DocAppt --> DA1["Hospital, Speciality & Doctor Discovery"]
    DA1 --> DA2["In-Person or Video Slot Selection"]
    DA2 --> DA3["Booking Request -> Confirmation & Reminders"]
    DA3 --> DA4["Reschedule / Cancel / Rx & Follow-Up History"]
```

### A. Emergency Assistance (Immediate, Unblocked)
- **Trigger:** Persistent `SOS` / `Get Emergency Help` button in Navbar, Hero, Disclaimer Bar, and offline shell (`112` always beside it).
- **Workflow Steps:**
  1. Capture emergency category, optional self-reported urgency note *(non-diagnostic, does not alter ranking)*, pickup location (GPS / manual / preset), essential patient details, optional allergies/conditions.
  2. Run **Clinical Suitability Matching** (`speciality`, `equipment`, `facilities`, `bed/ICU/ER capacity`, `doctors on duty`, `estimated travel time`).
  3. Submit emergency request (`Pending Hospital Confirmation` — never auto-accepted) with collision-safe ID.
  4. Coordinate **Emergency Ambulance** (immediate dispatch request) or **Own Transportation** (route guidance + ER pre-arrival notice).
  5. Notify consented **Family Circle** members (in-app + future SMS/WhatsApp/push).
  6. Generate **PULSE BRIDGE** ER handover summary (verified verbally by staff) + **PULSE PASS** expiring emergency QR.
  7. Provide **Fallback Destination Coordination** automatically if the target hospital declines or does not respond within a configurable SLA window.
- **Explicit Prohibition:** No advance calendar picker, no mandatory login wall to *view* suitability rankings or call `112`, no payment or insurance gate.

### B. Plan & Book (Non-Emergency Scheduled Services)
Separate top-level hub (`/plan` or `/book` in future roadmap) with two independent services:

#### B1. Scheduled Ambulance Booking
Use cases: planned hospital discharges, dialysis/chemotherapy transfers, inter-hospital non-critical transfers, outpatient mobility support, elderly transport.

| Stage | Status Enum (Target) | Key Requirements |
| :--- | :--- | :--- |
| 1. Draft | `DRAFT` | Pickup & destination (saved addresses or hospitals), future date/time window (plus optional recurring schedule), vehicle tier (`BLS`, `ALS`, `Patient Transport`, `Wheelchair`, `Neonatal`, `Cardiac`), equipment/attendant requirements (oxygen, stretcher, nurse). |
| 2. Quote | `ESTIMATED` | Transparent fare estimate (base + km + wait time + equipment add-on + night surcharge). Clearly mark **Estimate Only** until provider confirms. |
| 3. Request | `REQUESTED` | Creates booking record linked to patient/family account with idempotency key. Zero fake driver assignment. |
| 4. Provider Review | `PROVIDER_CONFIRMED` / `REJECTED` | Licensed ambulance operator accepts with real vehicle/crew/window or declines with reason (triggers fallback options). |
| 5. Modification | `RESCHEDULED` / `CANCELLED` | Policy-driven cutoff windows, clear fee preview (if any), audit trail, automated notifications. |
| 6. Day-of Journey | `EN_ROUTE_PICKUP` → `ARRIVED_PICKUP` → `IN_TRANSIT` → `COMPLETED` | Live telemetry ONLY when provider GPS integration is active; otherwise clearly labelled status check-ins. |

#### B2. Doctor & Hospital Appointments
Use cases: specialist consultations, post-ER follow-ups, second opinions, preventive checks, telehealth video consults.

| Stage | Status Enum (Target) | Key Requirements |
| :--- | :--- | :--- |
| 1. Discovery | — | Filter verified hospitals & doctors by speciality, language (English/Telugu/Hindi/Urdu), location, fee range, consultation mode (`In-Person` / `Video`), and scheme/cashless tag (`PM-JAY` / `Aarogyasri` when integrated). |
| 2. Slot Selection | `HOLD_PENDING` | Real slot calendar with doctor timezone (`IST`), short-TTL slot hold to prevent double-booking. |
| 3. Booking | `REQUESTED` → `CONFIRMED` | Separate status for pending hospital/doctor approval vs instant confirmed slot; fee & cancellation policy shown upfront. |
| 4. Reminders | — | Automated 24h / 2h / 15m reminders via in-app, push, SMS, and consented WhatsApp templates. |
| 5. Management | `RESCHEDULED` / `CANCELLED` / `NO_SHOW` / `COMPLETED` | Self-service reschedule/cancel, refund status (when payments exist), video room token generation for tele-consults. |
| 6. Continuity | — | Links completed visit to E-Prescription, Lab Orders, Follow-Up booking, and Discharge/Recovery plan. |

---

## 3. PULSE WHATSAPP Architecture (Official WhatsApp Business Platform)

**Provider:** Meta WhatsApp Business Platform (Cloud API or approved BSP such as Gupshup/Interakt/Twilio — requires Meta Business Verification & DLT/template approval).

```mermaid
sequenceDiagram
    participant User as Patient / Family
    participant WA as Official WhatsApp API
    participant API as PULSEROUTE FastAPI
    participant DB as PostgreSQL + Audit Log

    User->>API: Opt-in & link phone (OTP verified + granular consent)
    API->>DB: Store WhatsAppConsent (purpose, scope, withdrawn_at)
    Note over API: Event occurs (booking, hospital accept, lab ready)
    API->>DB: Log outbound notification metadata (NO PHI body)
    API->>WA: Send approved Utility Template + short expiring link
    WA-->>User: Masked alert + "View Securely" CTA
    User->>API: Opens expiring link -> authenticates -> views full record
    WA->>API: Webhook (delivered / read / STOP opt-out)
    API->>DB: Update delivery status or auto-revoke consent on STOP
```

### Mandatory Template Categories & Privacy Guardrails
| Event | Allowed Message Content (Non-Sensitive) | Forbidden in WhatsApp Message |
| :--- | :--- | :--- |
| **Account Linking** | One-time verification code & opt-in confirmation | Passwords, session tokens, internal IDs |
| **Emergency Status** | `"Request #PR-XXXX update: Status changed. Open secure link or call 112."` | Detailed symptoms, trauma notes, HIV/mental health details, full home address |
| **Hospital Acceptance** | `"Facility confirmed/updated request #PR-XXXX. Tap to view arrival guidance."` | Clinical triage notes, allergies, medications |
| **Ambulance Update** | `"Booking #AMB-XXXX stage updated. ETA estimate available in app."` | Live tracking links without expiry or auth |
| **Appointment Reminder** | `"Reminder: Visit scheduled for DD Mon at HH:MM. Reschedule/Confirm link."` | Diagnosis, specialist reason text |
| **Family Alert** | Only sent to **opted-in, patient-consented** contacts: `"Alert from [First Name] via PULSEROUTE. Tap to open status."` | Unconsented medical history or location |
| **Lab Report / E-Rx Ready** | `"A new document is available in your PULSEROUTE account."` | PDF attachments, lab values, drug names, dosages |

### Controls Required
- Explicit double opt-in & category-level toggles (`emergency_alerts`, `appointments`, `ambulance`, `documents`, `family_circle`).
- Instant `"STOP"` webhook handling automatically calling consent withdrawal.
- Short-lived signed action links (`/s/<opaque-token>`) requiring authentication before showing PHI.
- Full webhook HMAC signature verification (`X-Hub-Signature-256`) and rate limiting.
- Zero message-body clinical storage; WhatsApp delivery logs retain only template ID, status (`queued`/`sent`/`delivered`/`read`/`failed`), timestamps, and recipient hash/ref.

---

## 4. Complete Product Modules Overview (Target State)

| Module | Core Purpose | Primary Domain Colour | Key Capabilities in Target Platform |
| :--- | :--- | :--- | :--- |
| **PULSE EMERGENCY** | Rapid emergency coordination | Coral `#C9433A` | 112 access, SOS flow, voice/multilingual intake, category-aware suitability matching, SLA escalation, fallback hospital routing |
| **PULSE PATH** | Hospital-aware routing & ETA | Amber `#C77717` | Shortest vs fastest routes, OSRM / commercial traffic API, hazard overlays, dynamic rerouting, live ambulance telemetry (labelled Est. vs Live) |
| **PULSE READY** | Hospital capacity & readiness | Teal `#147D72` / Violet `#7547A8` | Verified bed/ICU/ER/ventilator/oxygen/staff counts, freshness timestamps, staleness alerts, HIS/HMIS API sync, explicit accept/decline SLAs |
| **PULSE PASS** | Patient identity & records | Sky `#327FAD` | Profile, allergies, meds, encrypted docs, expiring revocable emergency QR, consent-based sharing, ABHA/ABDM Health Locker readiness |
| **PULSE BRIDGE** | Clinical handover & continuity | Indigo `#315EA8` | Structured pre-arrival ER handover packet (SBAR-style summary), ambulance-to-ER acknowledgement, inter-hospital transfer packet |
| **PULSE FAMILY** | Family Circle coordination | Rose `#B04C88` | Individual family accounts, invites, granular category permissions, emergency notifications, consented location sharing, instant revocation, audit trail |
| **PULSE CARE** | Routine & follow-up care | Indigo `#315EA8` | Verified doctors, in-person & video appointments, reminders, digital E-Rx, continuity linking to lab & pharmacy |
| **PULSE AFFORD** | Financial transparency & schemes | Gold `#997016` | Treatment/fare estimates, PM-JAY & Telangana Aarogyasri discovery, cashless hospital directory, insurance policy wallet, pre-auth/claim status *(never blocks emergency)* |
| **PULSE LITE** | Offline-first low-data PWA | Navy `#0B1F3A` | Installable manifest + icons, service worker shell, encrypted local emergency card, offline drafts, cached directory, idempotent retry queue, `SENT`/`NOT SENT`/`PENDING`/`CONFIRMED` badges |
| **PULSE WHATSAPP** | Official WhatsApp channel | Leaf Green `#47833B` | Opt-in linking, utility templates, webhook status tracking, STOP opt-out, zero-PHI links |
| **Pharmacy & Medicine** | Licensed pharmacy fulfillment | Leaf Green `#47833B` | E-Rx verification, generic/price comparison, inventory check, pickup/delivery order tracking |
| **Laboratory Services** | Diagnostic tests & reports | Sky `#327FAD` | Test catalog, home sample collection or lab booking, accredited report upload, abnormal-value alert routing to doctor |
| **Discharge & Recovery** | Post-hospital continuity | Teal `#147D72` / Green `#47833B` | Discharge checklist, scheduled discharge ambulance, medication schedule, follow-up booking, recovery milestones |
| **Notifications & Comms** | Multi-channel alert engine | Amber `#C77717` | In-app, Web Push, DLT-registered SMS, Email, WhatsApp, user channel preferences, quiet hours (bypassed for consented emergencies) |
| **Accessibility & i18n** | Inclusive design across India | System-wide | WCAG 2.2 AA verification, screen readers, keyboard ops, Telugu/Hindi/Urdu/English UI & voice-input STT, high-contrast/reduced-motion |

---

## 5. Target Role-Specific Portals & Permission Matrix

**9 Required Roles** (currently only 4 roles exist in `store.json`, and only 3 have distinct portal pages):

| Role | Portal Route (Target) | Core Responsibilities | Scope / Isolation Rule | Current Code Status |
| :--- | :--- | :--- | :--- | :--- |
| **Patient / Bystander** | `/patient`, `/emergency`, `/plan` | Emergencies, bookings, profile, QR, consents, family invites, own records | Own `user_id` records only | Partial (`/patient`, `/emergency`, `/ambulance`) |
| **Family / Caregiver** | `/family` | Receive consented alerts, view permitted status/location, assist bookings | Strictly per granted `FamilyPermission` scope; revocable | **Missing** |
| **Ambulance Operator / Dispatcher** | `/dispatch` | Manage fleet, drivers, scheduled quotes, accept/reject trips, send live GPS | Assigned `operator_org_id` & assigned trips only | **Missing** |
| **Hospital Administrator** | `/hospital-portal` | Manage facility profile, beds/ICU/ER/staff, accept/decline ER & scheduled slots | Assigned `hospital_id` only | Partial (ER + capacity only) |
| **Doctor / Medical Staff** | `/doctor-portal` | Manage schedule, accept/complete consults, video rooms, issue signed E-Rx, order labs | Assigned `doctor_id` / active care relationships only | **Missing** (shares public `/doctors` view) |
| **Pharmacy** | `/pharmacy-portal` | Receive consented E-Rx orders, verify validity, quote price, mark ready/dispatched | Assigned `pharmacy_id` & consented orders only | **Missing** |
| **Laboratory** | `/lab-portal` | Manage diagnostic catalog, sample collections, upload encrypted reports | Assigned `lab_id` & consented orders only | **Missing** |
| **Insurance / Scheme Support** | `/afford-portal` | Maintain PM-JAY/Aarogyasri packages, process pre-auth & cashless queries | Assigned `payer_id` / consented claim requests only | **Missing** |
| **Platform Administrator** | `/admin` | Facility/partner verification, user RBAC, audit logs, SLA monitoring, compliance | Explicit scoped admin privileges; **no routine PHI snooping** | Partial (network overview + dev reset only) |

---

## 6. Key Target Data & System Architecture Decisions

1. **Database:** Migrate from JSON flat file (`store.json`) to **PostgreSQL 16 + PostGIS + SQLAlchemy 2.x + Alembic** following the already-approved Stage 0.3 design docs ([PULSEROUTE_DATABASE_DESIGN.md](file:///home/sadaf/pulseroute/PULSEROUTE_DATABASE_DESIGN.md), [PULSEROUTE_SCHEMA_REFERENCE.md](file:///home/sadaf/pulseroute/PULSEROUTE_SCHEMA_REFERENCE.md), [PULSEROUTE_MIGRATION_PLAN.md](file:///home/sadaf/pulseroute/PULSEROUTE_MIGRATION_PLAN.md)), extended with tables for `scheduled_ambulance_bookings`, `appointment_slots`, `family_links`/`family_permissions`, `qr_tokens`, `whatsapp_bindings`, `notification_deliveries`, `pharmacy_orders`, `lab_orders`, `discharge_plans`, `insurance_policies`, and `scheme_packages`.
2. **Async Jobs & Event Bus:** Introduce a lightweight task queue (e.g., Redis + Celery/ARQ) for reminders, WhatsApp/SMS delivery retries, hospital-acceptance SLA timers, staleness sweeps, and idempotent webhooks.
3. **File Storage:** Move medical documents, prescriptions, and lab reports to encrypted **object storage** (S3-compatible private bucket in an India region such as `ap-south-1` / `ap-south-2`) with short-lived pre-signed URLs, antivirus scanning, and server-side audit logging.
4. **Authentication Upgrade:** Keep Argon2id + HttpOnly cookies; add PostgreSQL-backed sessions/refresh rotation, OTP verification for phone/WhatsApp linking, optional MFA/TOTP for Hospital/Doctor/Pharmacy/Lab/Admin roles, and CSRF hardening for cross-subdomain deployments.
5. **Compliance & Legal Gates (India):**
   - **DPDP Act 2023:** Explicit purpose-limited consent, grievance redressal, data retention/erasure, breach notification workflow.
   - **ABDM / NHA Sandbox:** Required before live ABHA creation, Health Locker linking, or FHIR record exchange.
   - **Telemedicine Practice Guidelines (2020):** Doctor registration verification (NMC/SMC), mandatory consent, restricted drug schedules for video E-Rx.
   - **Clinical Establishments / Pharmacy / NABL:** Partner verification before listing live pharmacies, labs, or hospitals.
   - **TRAI DLT + Meta Business Verification:** Required before sending production SMS or WhatsApp Business templates in India.

---

## 7. Companion Documents
- Detailed evidence-backed classification of every feature: [PULSEROUTE_FEATURE_GAP_MATRIX.md](file:///home/sadaf/pulseroute/PULSEROUTE_FEATURE_GAP_MATRIX.md)
- Phased execution sequence, dependencies & priorities: [PULSEROUTE_IMPLEMENTATION_ROADMAP.md](file:///home/sadaf/pulseroute/PULSEROUTE_IMPLEMENTATION_ROADMAP.md)
- Visual identity & domain token plan: [PULSEROUTE_PHASE_1_3C_VISUAL_REDESIGN_PLAN.md](file:///home/sadaf/pulseroute/PULSEROUTE_PHASE_1_3C_VISUAL_REDESIGN_PLAN.md)
