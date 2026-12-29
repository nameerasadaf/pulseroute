# PULSEROUTE — Supabase PostgreSQL + PostGIS Database Architecture & Design

**Phase:** 2.1A (Architecture & Documentation Modernization Only — No Packages Installed, No Migrations Executed, No PostgreSQL Activated)  
**Date:** 2026-12-22  
**Baseline Checkpoint:** `main` (`7651e9c`, tag `phase-1-3c-complete`)  
**Target Stack:** Supabase PostgreSQL 17.12 (Mumbai `ap-south-1` confirmed) + PostGIS 3.3.7 + SQLAlchemy 2.x + Alembic + Psycopg 3 + GeoAlchemy2 + FastAPI + React/Vite  
**Active Runtime Store (Unchanged):** `backend/data/store.json` (`STORAGE_BACKEND=json`, SHA-256: `c09e61b978a63278f0f3ab8bb5d2eed9d3d854d6375cce2e99f28ad16ccbbf33`)  
**Initial Pilot Region:** Hyderabad, Telangana, India (`IN-TG-HYD`) → Pan-India expansion via `regions` configuration table

> **Important Scope & Honesty Notice:** Designing database tables does **not** implement the corresponding healthcare workflows or connect live external providers. Every proposed table below is explicitly classified as either **`ACTIVE-CORE`** (mirrors current JSON runtime data/APIs) or **`SCHEMA-FOUNDATION / FUTURE`** (structural readiness for Roadmap Phases 3–8). All current records in `store.json` are **simulated demo data**. FastAPI retains **all** authentication and authorization — **Supabase Auth is NOT used**. No Docker, Redis, or microservices are introduced at this stage.

---

## 1. Current Runtime Audit (`backend/data/store.json` — Post-Stage 0.5 Hyderabad Seed)

Verified read-only snapshot of live `backend/data/store.json` (`15` top-level keys) plus dev runtime sidecars (`sessions.json`, `audit.jsonl`):

| Current Key | Count | Primary Sensitivity | Live State Notes (Reconciled from Stage 0.3 Bengaluru Draft) |
| :--- | :---: | :--- | :--- |
| `hospitals` | `8` | Public metadata (capacity tamper-sensitive) | All `IN-TG-HYD` Hyderabad demo facilities (`is_simulated=true`, `data_source='simulated'`, lat `17.3457..17.4948`, lng `78.3489..78.5591`). Already includes `region_code`, `verification_status`, `data_source`, `last_capacity_updated_at`, `nurses_on_duty`. Flat string arrays still block per-equipment operational status. |
| `doctors` | `7` | Low (public directory) | `doc-hyd-1`..`doc-hyd-7`, all `is_simulated=true`. `consultation_fee` is text (`"₹1,200 (Demo)"`), `next_slot` is display text, `hospital_name` denormalized. |
| `users` | `5` | **HIGH (PII + PHI + Argon2id credentials)** | `4` active Argon2id accounts (`user-patient-1`, `user-hospital-1`, `user-doctor-1`, `user-admin-1`) + `1` inactive non-login placeholder (`user-patient-demo2`, `is_active=false`, `password_hash=None`). Mixes auth, profile, staff link, and embedded `emergency_contacts[]`. |
| `emergency_requests` | `4` | **CRITICAL (PHI + pickup location)** | `REQ-2026-7491` (owned by `user-hospital-1` — legacy pre-RBAC test record), `REQ-2026-1041`, `REQ-2026-0987`, `REQ-2026-1042` (owned by inactive placeholder `user-patient-demo2`). All `is_simulated=true`. |
| `ambulances` | `3` | **HIGH (location + crew contact)** | `AMB-SIM-11` (`emergency_request_id=null`), `AMB-SIM-57` (`REQ-2026-7491`), `AMB-SIM-01` (`REQ-2026-1041`). Conflates fleet unit with dispatch trip; no GPS history table. |
| `notifications` | `10` | Medium–High | `2` `hospital_admin` items include `hospital_id`; **all `10` lack `recipient_id`**. Includes `sms_sim` / `whatsapp_sim` demo tags. No delivery/retry tracking. |
| `consultations` | `0` | High (PHI) | Created dynamically via `POST /api/consultations`. |
| `prescriptions` | `1` | **CRITICAL (PHI)** | `RX-2026-302` (`patient_id=user-patient-1`), **already includes** `doctor_id='doc-hyd-5'` and `hospital_id='hosp-hyd-kukatpally-pulmo'`, `2` embedded `items[]`. |
| `appointments` | `1` | High (PHI) | `APT-2026-511` (`patient_id=user-patient-1`), **already includes** `doctor_id='doc-hyd-1'` and `hospital_id='hosp-hyd-banjara-cardiac'`. `date_time` is unparsed string `"2026-12-22 10:30 AM"`. |
| `medical_documents` | `2` | **CRITICAL (PHI metadata)** | `DOC-1` (`420 KB`), `DOC-2` (`285 KB`). Metadata only; browser upload picker stays in browser RAM (not persisted). |
| `saved_hospitals` | `2` | Low | Legacy global list (`hosp-hyd-banjara-cardiac`, `hosp-hyd-secbad-trauma`); matches `saved_hospitals_by_user['user-patient-1']`. |
| `saved_hospitals_by_user` | `1` key | Low | Maps `user-patient-1` → `2` hospital IDs. |
| `consents` | `0` | High (Legal/DPDP) | Backend endpoints exist (`/api/consents`), **no frontend UI yet**. |
| `meta` | dict (`5`) | Low | `demo_mode`, `region_code='IN-TG-HYD'`, `city='Hyderabad'`, `helpline='112'`, `last_reset`. |
| `region` | dict (`7`) | Low | `IN-TG-HYD`, `Hyderabad`, `Telangana`, `IN`, `112`, `108`, `['en','te','hi','ur']`. |
| *(Sidecar)* `sessions.json` | runtime | **CRITICAL (Auth)** | File-backed JTIs/revocations with in-process `threading.Lock()`. Moves to `user_sessions`. |
| *(Sidecar)* `audit.jsonl` | runtime | **HIGH (Compliance)** | Append-only sanitized JSONL. Backend endpoint `/api/audit-logs` exists, **no Admin UI yet**. Moves to `audit_logs`. |

### 1.1 Data Anomalies Recorded (Preserved Intact in Source)
1. **Legacy Role Anomaly (`REQ-2026-7491`):** Owned by `user-hospital-1` (`hospital_admin` role). Keep FK intact and annotate `migration_notes='Legacy pre-RBAC test record'`.
2. **Inactive Placeholder Ownership (`REQ-2026-1042`):** Owned by `user-patient-demo2` (already present in `store.json` as `is_active=false`, `password_hash=None`). Preserve cleanly without enabling login.
3. **Unlinked Dispatch (`AMB-SIM-11`):** `emergency_request_id = NULL`. Allowed by nullable FK; flagged in migration dry-run report.
4. **Missing `recipient_id` on Notifications:** All `10` seeded notifications lack `recipient_id` (`8` patient items also lack `hospital_id`). Preserve with nullable `recipient_user_id` and flag in dry-run log.
5. **Formatted Text Values:** `doctors.consultation_fee` (`"₹1,200 (Demo)"`), `appointments.date_time` (`"2026-12-22 10:30 AM"`), `medical_documents.size` (`"420 KB"`), and `doctors.next_slot` (`"Demo Slot — Not Bookable"`). Parse cleanly during ETL while keeping legacy display snapshots.
6. **Non-UUID Slug IDs & Duplicate Names:** Existing records use slugs/codes (`hosp-hyd-banjara-cardiac`, `REQ-2026-1041`, `DOC-1`). Store UUIDv7 PKs + indexed `legacy_id` / `display_code` so all existing routes and API contracts continue working.
7. **In-Process Rate Limiter:** `RATE_LIMIT_STORAGE_URI` defaults to `"memory://"`. Replace with PostgreSQL `rate_limit_buckets` so limits survive restarts without requiring Redis.

---

## 2. Reconciled Canonical Role Inventory (9 Target Roles)

Reconciles current `backend/security.py` (`4` roles), Stage 0.3 draft (`7` roles), and `PULSEROUTE_MASTER_PRODUCT_BLUEPRINT.md` (`9` target roles):

| # | Canonical Role Key | Current Backend Status | Scope / Resource Isolation | Reconciles Prior Naming |
| :- | :--- | :--- | :--- | :--- |
| 1 | `patient` | **ACTIVE** | Own `user_id` profile, emergencies, bookings, records, QR, consents, family circle | Same |
| 2 | `family_caregiver` | Future (`SCHEMA-FOUNDATION`) | Zero default access; strictly per granted non-revoked `family_permissions` | Replaces Stage 0.3 `family_member` |
| 3 | `ambulance_operator` | Future (`SCHEMA-FOUNDATION`) | Assigned `operator_org_id` fleet/quotes/trips (optional sub-duty `dispatcher` \| `crew` on assignment) | Replaces/subsumes Stage 0.3 `ambulance_crew` |
| 4 | `hospital_admin` | **ACTIVE** | Assigned `hospital_id` capacity, resources, incoming ER requests, slots, dispatches | Same |
| 5 | `doctor` | **ACTIVE** | Affiliated `hospital_id` emergencies & assigned patients/schedules/consults/Rx | Same |
| 6 | `pharmacy_staff` | Future (`SCHEMA-FOUNDATION`) | Assigned `pharmacy_id` & consented E-Rx orders only | Same |
| 7 | `lab_staff` | Future (`SCHEMA-FOUNDATION`) | Assigned `laboratory_id` & consented lab orders/reports only | New (Blueprint role 7) |
| 8 | `insurance_support` | Future (`SCHEMA-FOUNDATION`) | Assigned payer/scheme desk & consented pre-auth requests only | New (Blueprint role 8) |
| 9 | `platform_admin` | **ACTIVE** | Scoped governance, partner verification, audit logs; **every PHI read audited** | Same |

---

## 3. Target Database Architecture Principles

1. **Private Schema Isolation (Zero Public Supabase API Exposure):** Place all **55** PULSEROUTE tables inside a dedicated PostgreSQL schema **`pulseroute`** — **excluded** from Supabase PostgREST (`pgrst.db_schemas`). FastAPI is the sole controlled access layer.
2. **Existing Auth Preserved:** Argon2id password hashes, HttpOnly JWT cookie sessions, CSRF checks, and RBAC remain inside FastAPI backed by `pulseroute.users` + `pulseroute.user_sessions`. **Supabase Auth is NOT enabled or integrated.**
3. **Geography-Agnostic Pan-India Design:** Zero hardcoded city logic. All coordinates, helplines (`112`/`108`), languages (`en`/`te`/`hi`/`ur`), road multipliers, and regional schemes (`aarogyasri`, `pmjay`) bind to `pulseroute.regions`.
4. **Honest Provenance Everywhere:** Operational tables carry `data_source` (`live_hmis | verified_manual | partner_api | test | simulated`), `is_simulated` (`NOT NULL DEFAULT false`), and `verification_status` / freshness timestamps.
5. **Binary Isolation:** Scans, PDFs, lab reports, and discharge PDFs live strictly in private India-region encrypted object storage — never as Postgres BLOBs.
6. **Modular Monolith (Zero Microservices):** Single FastAPI codebase + single Supabase PostgreSQL + PostGIS database. No Docker or Redis required for pilot scale.

---

## 4. Complete Table Inventory (55 Tables Across 10 Domains)

*Status Legend: **`ACTIVE-CORE`** = maps current `store.json` / live APIs (33 endpoints); **`FUTURE`** = schema foundation only (service not yet implemented).*

| Domain | Table Name | Status | Purpose |
| :--- | :--- | :--- | :--- |
| **1. Geography** (`1`) | `regions` | `ACTIVE-CORE` | `IN-TG-HYD` pilot + pan-India region config, helplines, languages, routing factors |
| **2. Identity & Auth** (`5`) | `users` | `ACTIVE-CORE` | Auth identity, Argon2id hash, email, encrypted phone |
| | `user_role_assignments` | `ACTIVE-CORE` | Multi-role RBAC scoped by `hospital_id` / `operator_id` / `pharmacy_id` / `lab_id` / `region_id` |
| | `user_sessions` | `ACTIVE-CORE` | Replaces `sessions.json`; SHA-256 `jti_hash` + revocation |
| | `user_preferences` | `FUTURE` | Language (`en`/`te`/`hi`/`ur`), font-scale, high-contrast, reduced-motion, voice opt-in |
| | `rate_limit_buckets` | `ACTIVE-CORE` | DB-backed rate limits replacing in-memory `slowapi` (no Redis needed) |
| **3. Patient & Identity** (`3`) | `patient_profiles` | `ACTIVE-CORE` | DOB/age, blood group, allergies, conditions, medications, encrypted notes |
| | `emergency_contacts` | `ACTIVE-CORE` | Normalized patient emergency contacts (channel prefs) |
| | `external_identity_links` | `FUTURE` | ABHA/ABDM encrypted link readiness (`unverified`/`sandbox`/`verified`) |
| **4. Hospitals & Capacity** (`5`) | `hospitals` | `ACTIVE-CORE` | Facility metadata, PostGIS pins, capacity mirrors, freshness, verification |
| | `hospital_departments` | `ACTIVE-CORE` | Per-hospital 24×7 departments & operational status |
| | `hospital_resources` | `ACTIVE-CORE` | Normalized specialities, facilities, equipment & specialist roles with status |
| | `hospital_capacity_snapshots` | `ACTIVE-CORE` | Append-only capacity history |
| | `saved_hospitals` | `ACTIVE-CORE` | Composite PK `(user_id, hospital_id)` bookmarks |
| **5. Doctors & `Plan & Book` B2** (`6`) | `staff_profiles` | `ACTIVE-CORE` | Doctors, nurses, EMTs, coordinators (`NMC`/`HPR`, fee INR, languages) |
| | `doctor_schedules` | `FUTURE` | Recurring availability templates (`IST`), mode (`in_person`/`video`), duration |
| | `appointment_slots` | `FUTURE` | Concrete bookable slots with unique lock constraint preventing double booking |
| | `consultations` | `ACTIVE-CORE` | Consultation requests linked to patient/staff/hospital |
| | `appointments` | `ACTIVE-CORE` | Extended lifecycle (`REQUESTED`/`CONFIRMED`/`RESCHEDULED`/`CANCELLED`/`COMPLETED`) |
| | `video_sessions` | `FUTURE` | WebRTC session metadata & Telemedicine consent ref (external SDK later) |
| **6. Emergency, Routing & Ambulances (`Plan & Book` B1)** (`9`) | `emergency_requests` | `ACTIVE-CORE` | Immediate unblocked emergency requests + idempotency + SLA + fallbacks |
| | `emergency_status_events` | `ACTIVE-CORE` | Append-only status transitions (never auto-accepted) |
| | `emergency_route_estimates` | `ACTIVE-CORE` | `PULSE PATH` route geometry, distance, duration, `traffic_aware=false` honesty |
| | `ambulance_operators` | `FUTURE` | Licensed fleet companies / 108 / private partner orgs |
| | `ambulance_units` | `ACTIVE-CORE` | Fleet vehicles separated from trips (`BLS`/`ALS`/`Cardiac`/`Neonatal`/capabilities) |
| | `ambulance_tariff_rules` | `FUTURE` | Transparent fare rules (base + km + wait + equipment + night surcharge) |
| | `scheduled_ambulance_bookings` | `FUTURE` | Non-emergency advance/recurring bookings, quote, confirm, cancel/reschedule |
| | `ambulance_dispatches` | `ACTIVE-CORE` | Emergency dispatch trip records (`NOT DISPATCHED` until real integration) |
| | `ambulance_location_pings` | `ACTIVE-CORE` | Time-series GPS breadcrumb trail |
| **7. Records, Rx & Recovery** (`5`) | `prescriptions` | `ACTIVE-CORE` | E-Rx headers (sample demo until signed by NMC-registered doctors) |
| | `prescription_items` | `ACTIVE-CORE` | Normalized medication line items |
| | `medical_documents` | `ACTIVE-CORE` | Object-storage metadata, SHA-256 checksum, AV scan status (no blobs) |
| | `discharge_plans` | `FUTURE` | Discharge checklist, follow-up/ambulance links, recovery milestones |
| | `feedback_entries` | `FUTURE` | Post-visit/transport ratings & safety feedback |
| **8. Family, Consent & Comms** (`7`) | `family_circles` | `FUTURE` | One circle owned per patient |
| | `family_memberships` | `FUTURE` | Independent family accounts, invites (hashed token), revocation |
| | `family_permissions` | `FUTURE` | Granular category toggles (`emergency_alerts`, `live_location`, etc.) |
| | `consent_records` | `ACTIVE-CORE` | Append-only DPDP consent grants & withdrawals (API live; UI Phase 2.6) |
| | `whatsapp_bindings` | `FUTURE` | OTP-verified opt-in, category toggles, `STOP` auto-revoke (`DEMO / NOT CONNECTED`) |
| | `notifications` | `ACTIVE-CORE` | In-app & simulated alerts linked to user/role/hospital |
| | `notification_deliveries` | `FUTURE` | Unified outbox queue (retry/DLQ, zero-PHI template ref, expiring `/s/<token>` ref) |
| **9. Pharmacy, Labs & `AFFORD`** (`9`) | `pharmacies` | `FUTURE` | Licensed pharmacy partner directory (drug license verification) |
| | `pharmacy_orders` | `FUTURE` | Consented E-Rx fulfillment, quote, pickup/delivery state |
| | `laboratories` | `FUTURE` | NABL/accredited lab partner directory |
| | `lab_orders` | `FUTURE` | Diagnostic bookings & home-collection requests |
| | `lab_reports` | `FUTURE` | Accredited report metadata (object storage key + abnormal flag) |
| | `scheme_packages` | `FUTURE` | PM-JAY / Telangana Aarogyasri reference packages (official feeds required) |
| | `insurance_policies` | `FUTURE` | Patient policy wallet metadata (encrypted policy number) |
| | `cost_estimates` | `FUTURE` | Illustrative treatment/procedure range estimates (non-blocking for emergency) |
| | `preauth_requests` | `FUTURE` | Cashless pre-authorization & claim tracking |
| **10. Handover, Sync & Governance** (`5`) | `qr_tokens` | `FUTURE` | `PULSE PASS` expiring revocable opaque QR tokens (hashed, minimal emergency scope) |
| | `er_handover_packets` | `FUTURE` | `PULSE BRIDGE` structured SBAR pre-arrival handover & ER ack |
| | `offline_sync_events` | `FUTURE` | `PULSE LITE` client idempotency & sync replay log (`NOT SENT`/`QUEUED`/`SENT`/`CONFIRMED`) |
| | `audit_logs` | `ACTIVE-CORE` | Append-only sanitized security, access & family activity audit log |
| | `integration_connections` | `ACTIVE-CORE` | Vendor-agnostic adapter registry (`secret_ref` only — never plaintext secrets) |

**Total:** **`55` tables** (`28` `ACTIVE-CORE`, `27` `FUTURE` schema foundations).

---

## 5. High-Level Entity Relationships (Mermaid)

```mermaid
erDiagram
    REGIONS ||--o{ HOSPITALS : "contains"
    REGIONS ||--o{ AMBULANCE_OPERATORS : "serves"
    REGIONS ||--o{ EMERGENCY_REQUESTS : "locates"
    REGIONS ||--o{ SCHEME_PACKAGES : "applies"

    USERS ||--o{ USER_ROLE_ASSIGNMENTS : "holds"
    USERS ||--o{ USER_SESSIONS : "opens"
    USERS ||--o| USER_PREFERENCES : "sets"
    USERS ||--o| PATIENT_PROFILES : "owns"
    USERS ||--o{ CONSENT_RECORDS : "grants_withdraws"
    USERS ||--o{ AUDIT_LOGS : "acts_in"
    USERS ||--o{ SAVED_HOSPITALS : "bookmarks"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o| WHATSAPP_BINDINGS : "links"

    PATIENT_PROFILES ||--o{ EMERGENCY_CONTACTS : "lists"
    PATIENT_PROFILES ||--o{ EXTERNAL_IDENTITY_LINKS : "links_abha"
    PATIENT_PROFILES ||--o{ FAMILY_CIRCLES : "owns"
    FAMILY_CIRCLES ||--o{ FAMILY_MEMBERSHIPS : "invites"
    FAMILY_MEMBERSHIPS ||--o{ FAMILY_PERMISSIONS : "scoped_by"

    HOSPITALS ||--o{ HOSPITAL_DEPARTMENTS : "organizes"
    HOSPITALS ||--o{ HOSPITAL_RESOURCES : "tracks"
    HOSPITALS ||--o{ HOSPITAL_CAPACITY_SNAPSHOTS : "logs"
    HOSPITALS ||--o{ STAFF_PROFILES : "employs"
    HOSPITALS ||--o{ EMERGENCY_REQUESTS : "receives"

    STAFF_PROFILES ||--o{ DOCTOR_SCHEDULES : "publishes"
    DOCTOR_SCHEDULES ||--o{ APPOINTMENT_SLOTS : "generates"
    APPOINTMENT_SLOTS ||--o| APPOINTMENTS : "locks"
    APPOINTMENTS ||--o| VIDEO_SESSIONS : "hosts"
    CONSULTATIONS ||--o| APPOINTMENTS : "schedules"

    EMERGENCY_REQUESTS ||--o{ EMERGENCY_STATUS_EVENTS : "transitions"
    EMERGENCY_REQUESTS ||--o{ EMERGENCY_ROUTE_ESTIMATES : "evaluates"
    EMERGENCY_REQUESTS ||--o{ AMBULANCE_DISPATCHES : "dispatches"
    EMERGENCY_REQUESTS ||--o{ ER_HANDOVER_PACKETS : "packages"

    AMBULANCE_OPERATORS ||--o{ AMBULANCE_UNITS : "operates"
    AMBULANCE_OPERATORS ||--o{ AMBULANCE_TARIFF_RULES : "prices"
    AMBULANCE_OPERATORS ||--o{ SCHEDULED_AMBULANCE_BOOKINGS : "fulfills"
    AMBULANCE_UNITS ||--o{ AMBULANCE_DISPATCHES : "assigned"
    AMBULANCE_DISPATCHES ||--o{ AMBULANCE_LOCATION_PINGS : "records"

    PATIENT_PROFILES ||--o{ PRESCRIPTIONS : "receives"
    PRESCRIPTIONS ||--o{ PRESCRIPTION_ITEMS : "lists"
    PRESCRIPTIONS ||--o{ PHARMACY_ORDERS : "fills"
    PHARMACIES ||--o{ PHARMACY_ORDERS : "handles"
    LABORATORIES ||--o{ LAB_ORDERS : "runs"
    LAB_ORDERS ||--o{ LAB_REPORTS : "outputs"
    PATIENT_PROFILES ||--o{ MEDICAL_DOCUMENTS : "owns_meta"
    PATIENT_PROFILES ||--o{ DISCHARGE_PLANS : "tracks"
    PATIENT_PROFILES ||--o{ QR_TOKENS : "issues"
    PATIENT_PROFILES ||--o{ INSURANCE_POLICIES : "stores"
    INSURANCE_POLICIES ||--o{ PREAUTH_REQUESTS : "submits"
```

---

## 6. PostGIS Spatial Design (India-Wide)
- **Extension:** `postgis` 3.4+ (installed in `extensions` schema on Supabase).
- **CRS Standard:** `GEOGRAPHY(Point, 4326)` and `GEOGRAPHY(LineString, 4326)` (WGS 84 great-circle meters — zero UTM zone switching across India).
- **Indexes:** `GiST` index on every geography column + `CHECK` constraints validating India bounds / global WGS 84 bounds (`lat BETWEEN -90 AND 90`, `lng BETWEEN -180 AND 180`).
- **Coordinate order rule:** Always `ST_MakePoint(lng, lat)` (**longitude first!**), validated via automated Haversine-vs-`ST_Distance` parity (`≤ 0.5%` tolerance).
- **Regional expansion:** Add new Indian cities/states (`IN-TG-WGL`, `IN-KA-BLR`, `IN-DL-DEL`) purely by inserting rows into `pulseroute.regions`.

---

## 7. Database Security Architecture (Supabase Hardening)

### 7.1 Block Anonymous & Public Supabase API Access
- Create dedicated private schema **`pulseroute`**. Do **NOT** add `pulseroute` to Supabase **Exposed schemas** (`pgrst.db_schemas`).
- Execute:
  - `REVOKE ALL ON SCHEMA pulseroute FROM PUBLIC, anon, authenticated;`
  - `REVOKE ALL ON ALL TABLES IN SCHEMA pulseroute FROM PUBLIC, anon, authenticated;`
  - `ALTER DEFAULT PRIVILEGES IN SCHEMA pulseroute REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;`
- Result: **Zero healthcare tables reachable via Supabase anon/public REST or GraphQL APIs.** FastAPI is the sole controlled backend access layer.

### 7.2 Dedicated Database Roles (Least Privilege)
| DB Role | Purpose | Privileges |
| :--- | :--- | :--- |
| `postgres` (admin) | Supabase break-glass / initial provisioning only | Full DDL/admin — **never used by FastAPI or CI migrations after role setup** |
| `pr_migrator` | Alembic schema migrations (direct port `5432`) | DDL inside `pulseroute` schema only; **not** used by runtime web server |
| `pr_app_rw` | FastAPI runtime queries (pooled port `6543`) | `SELECT/INSERT/UPDATE/DELETE` on mutable tables; **`SELECT` + `INSERT` ONLY** on `audit_logs`, `consent_records`, `emergency_status_events`, `hospital_capacity_snapshots` |
| `pr_readonly` | Future analytics/ops reporting | `SELECT` only on sanitized non-PHI views |

### 7.3 Transaction-Scoped RLS & Connection Pooling Safety (Supavisor / PgBouncer)
- Enable **both** `ENABLE ROW LEVEL SECURITY` **and** `FORCE ROW LEVEL SECURITY` on every user/patient/clinical/family/audit table.
- Inside **every** FastAPI transaction, execute transaction-local context setters (`is_local = true`!):
  ```sql
  SELECT set_config('app.current_user_id', :uid, true);
  SELECT set_config('app.current_role', :role, true);
  SELECT set_config('app.current_hospital_id', :hid, true);
  SELECT set_config('app.current_operator_id', :oid, true);
  ```
- **Pool safety rule:** Because `is_local = true` scopes settings strictly to the current PostgreSQL transaction, identity context **automatically clears at `COMMIT`/`ROLLBACK`** and can **never leak** to another request sharing a Supabase Supavisor transaction-pooled connection!
- Configure **Psycopg 3** with `prepare_threshold=None` on Supavisor transaction pooling (`port 6543`); run Alembic DDL migrations strictly over the **direct connection (`port 5432`)** with `SET lock_timeout = '5s'`.

### 7.4 TLS, Encryption, Audit, Sessions & Retention
- **TLS verification:** Require `sslmode=verify-full` with Supabase's official root CA certificate bundle (`sslrootcert=...`) in staging & production (never `sslmode=disable` or unverified TLS).
- **Field-level encryption:** AES-256 volume encryption at rest + application envelope encryption (`BYTEA`) + HMAC-SHA256 blind indexes (`*_bidx`) for `users.phone_enc`, `emergency_contacts.phone_enc`, `emergency_requests.contact_phone_enc`, `external_identity_links.external_id_enc`, `insurance_policies.policy_number_enc`, `whatsapp_bindings.phone_enc`.
- **Append-only protections:** DB `GRANT` restrictions **plus** `BEFORE UPDATE OR DELETE` trigger raising exception on `audit_logs`, `consent_records` (except controlled `withdrawn_at` via narrowly scoped `SECURITY DEFINER` function or append-new-withdrawal-row pattern — **prefer append-new-withdrawal-row** for pure immutability!).
- **Secure session storage:** Store only SHA-256 `jti_hash` (and future rotating `refresh_token_hash`) in `user_sessions`; purge expired/revoked rows 30 days after expiry.
- **Data retention baseline (confirm with Indian legal counsel before automated purge):**
  - `audit_logs`, `consent_records`: 7+ years (immutable archive after 1 yr).
  - `ambulance_location_pings`: 90 days hot, cold archive thereafter.
  - `hospital_capacity_snapshots`: 1 yr hot, aggregated long-term.
  - `qr_tokens`: expire 15m/2h/24h; purge raw metadata after 90 days (keep audit log references).
  - `rate_limit_buckets`: prune windows older than 24 hours.
  - Clinical records / prescriptions / discharge plans: follow NMC & DPDP legal guidance; support soft-delete/anonymization where legally permitted.
- **Backups & DR:** Supabase automated daily backups + Point-in-Time Recovery (PITR on paid tier) + scheduled encrypted `pg_dump --format=custom` offsite copy in a separate India region (`ap-south-2` Hyderabad / `ap-south-1` Mumbai). Monthly isolated restore drill required before production launch.

---

## 8. Remaining Design Decisions Before Phase 2.1B / Production
| # | Decision | Status / Recommendation |
| :- | :--- | :--- |
| 1 | **Supabase Mumbai (`ap-south-1`) availability & tier** | Confirm region during project creation; upgrade to Pro before pilot for PITR & guaranteed uptime. |
| 2 | **Pure append-only vs `withdrawn_at` update on `consent_records`** | Recommend **append-only event rows** (`event_type='granted'|'withdrawn'`) so `pr_app_rw` needs zero `UPDATE` grant. |
| 3 | **Field-encryption KMS key provider** | Dev: ephemeral/env Fernet/AES-GCM key; Prod: AWS KMS (`ap-south-1`/`ap-south-2`) or Vault envelope keys. |
| 4 | **Break-glass emergency family override** | Default strictly consent-gated; finalize legal policy before live pilot. |
| 5 | **Object storage vendor** | Private encrypted S3 (`ap-south-2`/`ap-south-1`) or private Supabase Storage bucket + ClamAV scan + pre-signed URLs. |
| 6 | **Legal retention periods (India)** | Confirm NMC / DPDP Act 2023 retention & erasure rules with legal counsel before enabling purge jobs. |
| 7 | **Partitioning threshold** | Keep pilot unpartitioned; add monthly range partitions on `ambulance_location_pings`, `hospital_capacity_snapshots`, and `audit_logs` once >5M rows/year. |

---

*Companion Documents:*
- Column-by-column schema specification (55 tables): [PULSEROUTE_SCHEMA_REFERENCE.md](file:///home/sadaf/pulseroute/PULSEROUTE_SCHEMA_REFERENCE.md)
- SQLAlchemy, Alembic, ETL & safe rollback plan: [PULSEROUTE_MIGRATION_PLAN.md](file:///home/sadaf/pulseroute/PULSEROUTE_MIGRATION_PLAN.md)
