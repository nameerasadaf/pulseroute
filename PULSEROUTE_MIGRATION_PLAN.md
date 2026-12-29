# PULSEROUTE — Supabase PostgreSQL + PostGIS Migration Plan

**Phase:** 2.2D.1 (Migration & Security Preparation — Zero Remote DDL Executed, Zero Data Imported)  
**Date:** 2026-12-23  
**Active Source of Truth:** `backend/data/store.json` (SHA-256: `c09e61b978a63278f0f3ab8bb5d2eed9d3d854d6375cce2e99f28ad16ccbbf33`, `STORAGE_BACKEND=json`)  
**Target Engine:** Supabase PostgreSQL 17.12 (Mumbai `ap-south-1` confirmed) + PostGIS 3.3.7 via SQLAlchemy 2.x, Alembic, Psycopg 3 & GeoAlchemy2

> **Strict Safety Gate:** `backend/data/store.json` must remain **unchanged** and `STORAGE_BACKEND=json` remains the active default until every reconciliation check, RLS test, security test, and restore drill in Section 5 passes in staging.

---

## 1. Planned Backend Layout (Phase 2.1B+)

```text
backend/
├── alembic.ini
├── alembic/
│   ├── env.py                     # Reads MIGRATION_DATABASE_URL (pr_migrator, port 5432, TLS verify-full)
│   ├── script.py.mako
│   └── versions/
│       ├── 0001_foundational_identity_region_providers.py   # 14 tables: regions, users, providers, hospitals, staff
│       ├── 0002_core_clinical_emergency_ambulance_ops.py    # 21 tables: core auth, care, emergency, ambulance, governance
│       ├── 0003_future_modules_and_dependencies.py          # 20 tables: scheduling, family, messaging, orders, afford, qr, sync
│       └── 0004_rls_grants_triggers_append_only.py          # ENABLE/FORCE RLS (55 tables), grants, append-only triggers, safe views
├── app/
│   ├── db/
│   │   ├── session.py             # Psycopg 3 engine (prepare_threshold=None for port 6543 pooler) + set_config(..., true)
│   │   └── base.py                # DeclarativeBase, schema='pulseroute', UUIDv7 PK, timestamp & legacy_id mixins
│   ├── models/                    # Mirrors all 55 tables in PULSEROUTE_SCHEMA_REFERENCE.md
│   └── repositories/
│       ├── json_repo.py           # Existing store.json adapter (active default!)
│       └── postgres_repo.py       # New Supabase PostgreSQL + PostGIS repository
└── scripts/
    └── import_store_json.py       # Idempotent ETL loader (--dry-run default, JSON reconciliation report)
```

**Approved Packages (NOT installed yet — Phase 2.1B):**
- `sqlalchemy>=2.0.36`
- `alembic>=1.14.0`
- `psycopg[binary]>=3.2.3`
- `geoalchemy2>=0.15.2`
- *(No Docker, no Redis, no Supabase Auth, no microservices!)*

---

## 2. Supabase Connection, Pooling & Alembic Rules
1. **Three URLs (strict role separation):**
   - `MIGRATION_DATABASE_URL` (`port 5432`, role `pr_migrator`, `sslmode=verify-full`) → **Alembic DDL only (never admin).**
   - `DATABASE_URL` (`port 6543` Supavisor transaction pooler, role `pr_app_rw`, `sslmode=verify-full`, Psycopg 3 `prepare_threshold=None`) → **FastAPI runtime only.**
   - `READONLY_DATABASE_URL` (`port 5432`, role `pr_readonly`, `sslmode=verify-full`) → **Explicitly approved sanitized non-PHI views only.**
2. **Private Schema Isolation:**
   - All tables live in schema `pulseroute` (excluded from Supabase Exposed Schemas / PostgREST).
   - Extensions (`postgis`, `citext`, `pgcrypto`) reside in Supabase's `extensions` schema; `search_path = pulseroute, extensions`.
3. **Migration Hygiene:**
   - `SET lock_timeout = '5s'; SET statement_timeout = '60s';` in every migration.
   - Tested `upgrade()` **and** `downgrade()` (expand-and-contract; never drop live columns in the same release).
   - Run `alembic check` in CI to detect ORM-vs-migration drift.

---

## 3. Exact JSON-to-PostgreSQL Data Mapping (Reconciled Hyderabad Seed)

| Source (`store.json`) | Exact Count | Target Table(s) (`pulseroute.*`) | Transformation & Preservation Rules |
| :--- | :---: | :--- | :--- |
| `region` + `meta` | `1` | `regions` | Seed `IN-TG-HYD` (`Hyderabad`, `Telangana`, `IN`, `112`, `108`, `['en','te','hi','ur']`, schemes `['aarogyasri','pmjay']`). |
| `users[]` | **`5`** | `users`, `user_role_assignments`, `patient_profiles`, `emergency_contacts` | Preserve `legacy_id` (`user-patient-1`, `user-hospital-1`, `user-doctor-1`, `user-admin-1`, `user-patient-demo2`); **copy Argon2id `password_hash` verbatim**; keep `user-patient-demo2` `is_active=false`, `password_hash=NULL`; encrypt phones & contacts. |
| `hospitals[]` | **`8`** | `hospitals`, `hospital_departments`, `hospital_resources`, `hospital_capacity_snapshots` | Preserve `legacy_id` (`hosp-hyd-*`), `region_id=IN-TG-HYD`, `verification_status`, `data_source='simulated'`, `is_simulated=true`, `nurses_on_duty`, `last_capacity_updated_at`; convert `(lng, lat)` → `ST_MakePoint(lng, lat)::geography` (**`lng` first!**); write `1` initial snapshot per hospital. |
| `doctors[]` | **`7`** | `staff_profiles` | Preserve `legacy_id` (`doc-hyd-1`..`doc-hyd-7`), resolve `hospital_id` via `hospitals.legacy_id`; parse `"₹1,200 (Demo)"` → `1200` integer INR; retain `is_simulated=true`. |
| `emergency_requests[]` | **`4`** | `emergency_requests`, `emergency_status_events` | Preserve `display_code` (`REQ-2026-*`), resolve `patient_id` & `selected_hospital_id`, normalize status (`Pending Hospital Confirmation` → `pending_hospital`, `Accepted` → `accepted`), record initial status event, flag `REQ-2026-7491` anomaly in `migration_notes`. |
| `ambulances[]` | **`3`** | `ambulance_units`, `ambulance_dispatches`, `ambulance_location_pings` | Create fleet units (`AMB-SIM-*` unit codes) separated from dispatch trips; allow nullable `emergency_request_id` (`AMB-SIM-11`); record `1` initial GPS ping per unit. |
| `notifications[]` | **`10`** | `notifications` | Preserve `legacy_id`, `channel` (`in_app`, `sms_sim`, `whatsapp_sim`), `hospital_id` (present on `2` `hospital_admin` items); `recipient_user_id=NULL` where absent (flagged in dry-run log). |
| `consultations[]` | **`0`** | `consultations` | Ready for live requests. |
| `prescriptions[]` | **`1`** | `prescriptions`, `prescription_items` | `RX-2026-302`: preserve existing `doctor_id='doc-hyd-5'`, `hospital_id='hosp-hyd-kukatpally-pulmo'` FKs + snapshot labels + `2` items. |
| `appointments[]` | **`1`** | `appointments` | `APT-2026-511`: preserve existing `doctor_id='doc-hyd-1'`, `hospital_id='hosp-hyd-banjara-cardiac'`; keep `"2026-12-22 10:30 AM"` in `display_time_legacy` and parse `TIMESTAMPTZ` in `Asia/Kolkata` (`flagged for review`). |
| `medical_documents[]` | **`2`** | `medical_documents` | `DOC-1` (`420 KB` → `430080` bytes), `DOC-2` (`285 KB` → `291840` bytes); `object_storage_key=NULL`, `malware_scan_status='simulated'`. |
| `saved_hospitals_by_user` | **`1` key (`2` rows)** | `saved_hospitals` | Verify equality with legacy flat `saved_hospitals` (`hosp-hyd-banjara-cardiac`, `hosp-hyd-secbad-trauma`), then map `(user-patient-1, hospital_id)`. |
| `consents[]` | **`0`** | `consent_records` | Append-only event rows when populated. |
| *(Sidecar)* `audit.jsonl` | runtime | `audit_logs` | Optional idempotent import keyed on `UNIQUE(event_id)`. |

---

## 4. Anomaly Handling & Idempotent Duplicate Prevention
1. **Pre-RBAC `REQ-2026-7491` (`patient_id = user-hospital-1`):** Keep owner FK intact; record `migration_notes='Legacy pre-RBAC test record owned by hospital_admin'`.
2. **Inactive Placeholder `REQ-2026-1042` (`patient_id = user-patient-demo2`):** User already exists in `store.json` (`is_active=false`, `password_hash=None`). Import as non-login simulated user so zero records are dropped.
3. **Unlinked `AMB-SIM-11` (`emergency_request_id = NULL`):** Supported natively by nullable FK; logged for visibility.
4. **Role-only Notifications (all `10` lack `recipient_id`):** Imported with `recipient_user_id=NULL` and preserved `recipient_role` + `hospital_id` (where present).
5. **Idempotency rules:** Keyed on `legacy_id`, `display_code`, `email`, `event_id`, and composite PK `(user_id, hospital_id)`. **Re-running `import_store_json.py` a second time must insert `0` new rows.**

---

## 5. Reconciliation, Security & Validation Checklist (Pre-Cutover Gate)
- [ ] **Exact row-count parity:** `regions=1`, `users=5` (`4` active + `1` inactive), `hospitals=8`, `staff_profiles=7`, `emergency_requests=4`, `ambulance_dispatches=3`, `notifications=10`, `prescriptions=1` (`2` items), `appointments=1`, `medical_documents=2`, `saved_hospitals=2`, `consents=0`, `consultations=0`.
- [ ] **Argon2id login parity:** All `4` active demo accounts authenticate cleanly against `pulseroute.users.password_hash`; `user-patient-demo2` rejected (`is_active=false`).
- [ ] **Spatial coordinate check:** All `8` hospitals fall inside Hyderabad pilot bounds (`17.2 <= lat <= 17.7`, `78.2 <= lng <= 78.7`), and `ST_Distance` matches Haversine within `0.5%`.
- [ ] **API contract parity:** All `33` FastAPI endpoints return identical response shapes under `STORAGE_BACKEND=postgres`.
- [ ] **Transaction-safe slot allocation test:** Concurrent booking requests against the same `appointment_slots` row yield exactly `1` success and `1` conflict (`409`).
- [ ] **Anonymous/public Supabase API block:** Verify `anon` key HTTP request to `pulseroute.*` returns `404`/`403` (zero table exposure).
- [ ] **RLS & append-only checks:** Run full `pytest` security suite using `pr_app_rw` over pooled port `6543`; confirm cross-patient/cross-hospital isolation (`0` rows / `403`), **zero session-variable leakage** across reused pooled connections, and `permission denied` on `UPDATE`/`DELETE` to `audit_logs` & `consent_records`.
- [ ] **Automated parity suites:** `25/25` request-status regression tests, matching parity suite, and Playwright multi-viewport suite pass against `STORAGE_BACKEND=postgres`.
- [ ] **Backup & restore drill:** Full `pg_dump --format=custom` restored into an isolated scratch schema/DB with matching row counts verified.

---

## 6. Rollback & Anti-Divergence Strategy
1. **Before PostgreSQL receives any new writes (dry-run & shadow verification):**
   - Original `backend/data/store.json` is untouched.
   - Instant rollback = keep/flip `STORAGE_BACKEND=json` and restart FastAPI (**zero data loss**).
2. **After PostgreSQL starts receiving new writes (post-cutover):**
   - **Never silently switch back to stale `store.json`** — that would silently discard or diverge new emergency requests, consents, and audit logs!
   - **Controlled rollback procedure:**
     1. Place FastAPI in **read-only maintenance mode** (keep official `112` helpline banner visible!) so no new writes occur during recovery.
     2. Take an immediate forensic backup (`pg_dump --format=custom` + exported JSON delta of all rows created/updated after cutover timestamp).
     3. If a bad **migration/code deploy** caused the issue: keep PostgreSQL as system of record and roll back application version + run tested `alembic downgrade` only if non-destructive, **or** restore pre-deploy PITR snapshot in an isolated database, reconcile post-cutover deltas (preserving every emergency request, consent, and audit event), and verify row counts before reopening writes.
     4. If reverting to JSON is strictly required in dev/staging: run a dedicated export tool to materialize the latest reconciled PostgreSQL snapshot back to a new versioned JSON file (never overwriting `.backups/`), verify SHA-256 & row counts, then switch `STORAGE_BACKEND=json`.

---

## 7. Phased Implementation Sequence
| Stage | Deliverable | Exit Gate |
| :--- | :--- | :--- |
| **2.1A (Done)** | Refresh `DATABASE_DESIGN`, `SCHEMA_REFERENCE`, `MIGRATION_PLAN` (55 tables, 9 roles, Hyderabad seed, Supabase security) | User review & approval |
| **2.1B (Next)** | Install 4 Python packages, create `alembic.ini` + SQLAlchemy models + migrations `0001`–`0004` (`STORAGE_BACKEND=json` stays default) | `alembic check` clean; offline SQL generation verified |
| **2.2** | Provision Supabase Mumbai (`ap-south-1`, if available), create `pr_migrator`/`pr_app_rw`/`pr_readonly`, run `alembic upgrade head` & verify `anon` blocked | Migrations + `downgrade` + PostGIS + `anon` check pass |
| **2.3** | Implement `import_store_json.py` (`--dry-run` default) & run reconciliation | Exact row-count & Argon2id parity; `0` dupes on re-run |
| **2.4** | Implement repository abstraction + `postgres_repo.py` behind `STORAGE_BACKEND=json|postgres` | All 33 API endpoints pass contract tests |
| **2.5** | Run security/RLS/concurrency/pool-safety/restore drill + Playwright browser suite | 100% pass; rollback drill verified |
| **2.6** | Wire Consent Center UI (`/api/consents`) & Admin Audit-Log Viewer UI (`/api/audit-logs`) | Ready for Phase 3 (`Plan & Book`) |
