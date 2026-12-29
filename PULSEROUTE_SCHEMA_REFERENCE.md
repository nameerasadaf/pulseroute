# PULSEROUTE — Supabase PostgreSQL + PostGIS Schema Reference (`pulseroute` Schema)

**Phase:** 2.2D.1 (Synced with 55 Implemented SQLAlchemy 2.x ORM Models — Zero Remote DDL Executed)  
**Date:** 2026-12-23  
**Target Engine:** Supabase PostgreSQL 17.12 + PostGIS 3.3.7 (Mumbai `ap-south-1` confirmed)  
**Dedicated Private Schema:** `pulseroute` *(excluded from Supabase public/anon PostgREST & GraphQL APIs)*

### Global Conventions
- **PK:** `UUID` (UUIDv7 time-ordered) unless composite PK noted.
- **Timestamps:** `TIMESTAMPTZ NOT NULL DEFAULT now()` (stored in UTC; schedules carry explicit IANA timezone, default `'Asia/Kolkata'`).
- **Monetary Amounts:** Fixed-precision `NUMERIC(12, 2)` across all 11 INR columns (updated from 2.1A `INTEGER` during Phase 2.2C / 2.2D.1).
- **Spatial:** `GEOGRAPHY(Point, 4326)` / `GEOGRAPHY(LineString, 4326)` / `GEOGRAPHY(MultiPolygon, 4326)` with `GiST` index. Always insert as `ST_MakePoint(lng, lat)`.
- **Deletion Safety:** `ON DELETE RESTRICT` across all clinical, emergency, handover, prescription, lab, pharmacy, insurance, consent, family, and audit records. `ON DELETE CASCADE` is restricted strictly to 8 non-clinical config/bookmark/session foreign keys (`user_sessions`, `user_preferences`, `saved_hospitals`, `hospital_departments`, `hospital_resources`, `doctor_schedules`, `ambulance_tariff_rules`).
- **Honesty Columns:** `data_source` `CHECK IN ('live_hmis','verified_manual','partner_api','test','simulated')`, `is_simulated BOOLEAN NOT NULL DEFAULT false`.
- **Idempotency:** `idempotency_key TEXT` with scoped partial unique index where offline retry / double-submit prevention matters.
- **Legacy Preservation:** `legacy_id TEXT UNIQUE` / `display_code TEXT UNIQUE` preserves every existing `store.json` slug and URL.
- **Canonical Roles (`9`):** `'patient'`, `'family_caregiver'`, `'ambulance_operator'`, `'hospital_admin'`, `'doctor'`, `'pharmacy_staff'`, `'lab_staff'`, `'insurance_support'`, `'platform_admin'`.
- **Status Tags:** `[ACTIVE-CORE]` mirrors current JSON runtime; `[FUTURE]` is schema foundation only (service not yet implemented).

---

## 1. Geography & Reference Configuration (1 table)

### `pulseroute.regions` `[ACTIVE-CORE]`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `code` | `TEXT` | UNIQUE NOT NULL | `'IN-TG-HYD'` (pilot), `'IN-TG-WGL'`, `'IN-KA-BLR'`, etc. |
| `name` | `TEXT` | NOT NULL | `'Hyderabad'` |
| `state_code` | `TEXT` | NOT NULL | `'IN-TG'` |
| `country_code` | `TEXT` | NOT NULL DEFAULT `'IN'` | ISO 3166-1 alpha-2 |
| `emergency_number` | `TEXT` | NOT NULL DEFAULT `'112'` | Primary official helpline |
| `ambulance_reference` | `TEXT` | NULL | e.g., `'108 (Telangana EMRI — call directly for real dispatch)'` |
| `supported_languages` | `TEXT[]` | NOT NULL DEFAULT `'{en}'` | Hyderabad: `{'en','te','hi','ur'}` |
| `default_schemes` | `TEXT[]` | NOT NULL DEFAULT `'{}'` | Hyderabad: `{'aarogyasri','pmjay'}` |
| `road_multiplier` | `NUMERIC(4,2)` | NOT NULL DEFAULT `1.35` CHECK `> 0` | Fallback road factor |
| `avg_emergency_speed_kmh` | `NUMERIC(5,2)` | NOT NULL DEFAULT `24.0` CHECK `> 0` | Fallback ETA speed |
| `center_point` | `GEOGRAPHY(Point,4326)` | NOT NULL | Default map center |
| `boundary` | `GEOGRAPHY(MultiPolygon,4326)` | NULL | Region geofence |
| `is_active` | `BOOLEAN` | NOT NULL DEFAULT `true` | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

Indexes: `UNIQUE(code)`, `GIST(center_point)`, `GIST(boundary)`.

---

## 2. Identity, Auth, Roles, Preferences & Rate Limiting (5 tables)

### `pulseroute.users` `[ACTIVE-CORE]`
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `email (CITEXT UNIQUE NOT NULL)`, `phone_enc (BYTEA NULL)`, `phone_bidx (TEXT UNIQUE NULL)`, `password_hash (TEXT NULL — Argon2id; NULL for inactive placeholder)`, `full_name (TEXT NOT NULL)`, `is_active (BOOLEAN NOT NULL DEFAULT true)`, `is_email_verified (BOOLEAN NOT NULL DEFAULT false)`, `is_phone_verified (BOOLEAN NOT NULL DEFAULT false)`, `mfa_enabled (BOOLEAN NOT NULL DEFAULT false)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `last_login_at (TIMESTAMPTZ NULL)`, `created_at (TIMESTAMPTZ NOT NULL)`, `updated_at (TIMESTAMPTZ NOT NULL)`, `deleted_at (TIMESTAMPTZ NULL)`.  
Indexes: `UNIQUE(email)`, `UNIQUE(phone_bidx)`, `INDEX(is_active) WHERE deleted_at IS NULL`.

### `pulseroute.user_role_assignments` `[ACTIVE-CORE]`
`id (UUID PK)`, `user_id (UUID FK → users ON DELETE CASCADE)`, `role (TEXT NOT NULL CHECK IN 9 canonical roles)`, `sub_role (TEXT NULL — e.g. 'dispatcher'|'crew' for ambulance_operator)`, `hospital_id (UUID FK → hospitals NULL)`, `operator_id (UUID FK → ambulance_operators NULL)`, `pharmacy_id (UUID FK → pharmacies NULL)`, `laboratory_id (UUID FK → laboratories NULL)`, `payer_code (TEXT NULL — for insurance_support)`, `region_id (UUID FK → regions NULL)`, `granted_by (UUID FK → users NULL)`, `granted_at (TIMESTAMPTZ NOT NULL)`, `revoked_at (TIMESTAMPTZ NULL)`.  
Constraints: active uniqueness on `(user_id, role, COALESCE(hospital_id, zero_uuid), COALESCE(operator_id, zero_uuid), COALESCE(pharmacy_id, zero_uuid), COALESCE(laboratory_id, zero_uuid)) WHERE revoked_at IS NULL`.

### `pulseroute.user_sessions` `[ACTIVE-CORE]`
Replaces `backend/data/sessions.json`.  
`id (UUID PK)`, `user_id (UUID FK → users ON DELETE CASCADE)`, `jti_hash (TEXT UNIQUE NOT NULL — SHA-256)`, `refresh_token_hash (TEXT UNIQUE NULL)`, `device_label (TEXT NULL)`, `user_agent (TEXT NULL)`, `ip_address (INET NULL)`, `expires_at (TIMESTAMPTZ NOT NULL)`, `revoked_at (TIMESTAMPTZ NULL)`, `revoke_reason (TEXT NULL)`, `created_at (TIMESTAMPTZ NOT NULL)`.  
Indexes: `UNIQUE(jti_hash)`, `INDEX(user_id, expires_at) WHERE revoked_at IS NULL`.

### `pulseroute.user_preferences` `[FUTURE]`
Multilingual & accessibility preferences (never blocks emergency care).  
`user_id (UUID PK, FK → users ON DELETE CASCADE)`, `preferred_language (TEXT NOT NULL DEFAULT 'en' CHECK IN ('en','te','hi','ur'))`, `font_scale (NUMERIC(3,2) NOT NULL DEFAULT 1.00 CHECK BETWEEN 0.90 AND 1.50)`, `high_contrast (BOOLEAN NOT NULL DEFAULT false)`, `reduced_motion (BOOLEAN NOT NULL DEFAULT false)`, `voice_input_opt_in (BOOLEAN NOT NULL DEFAULT false)`, `quiet_hours_start (TIME NULL)`, `quiet_hours_end (TIME NULL)`, `bypass_quiet_hours_emergency (BOOLEAN NOT NULL DEFAULT true)`, `updated_at (TIMESTAMPTZ NOT NULL)`.

### `pulseroute.rate_limit_buckets` `[ACTIVE-CORE]`
Replaces in-memory `slowapi` (`RATE_LIMIT_STORAGE_URI="memory://"`) — zero Redis needed for pilot!  
`bucket_key (TEXT PK — e.g. 'login:ip_hash')`, `window_start (TIMESTAMPTZ NOT NULL)`, `hit_count (INTEGER NOT NULL CHECK >= 0)`, `expires_at (TIMESTAMPTZ NOT NULL)`. Index: `INDEX(expires_at)`.

---

## 3. Patient Profiles & External Identity (3 tables)

### `pulseroute.patient_profiles` `[ACTIVE-CORE]`
`id (UUID PK)`, `user_id (UUID UNIQUE FK → users ON DELETE CASCADE)`, `date_of_birth (DATE NULL)`, `age_reported (SMALLINT NULL CHECK BETWEEN 0 AND 120)`, `blood_group (TEXT NULL CHECK IN ('A+','A-','B+','B-','AB+','AB-','O+','O-',''))`, `allergies (TEXT[] NOT NULL DEFAULT '{}')`, `conditions (TEXT[] NOT NULL DEFAULT '{}')`, `current_medications (TEXT[] NOT NULL DEFAULT '{}')`, `emergency_notes_enc (BYTEA NULL)`, `updated_at (TIMESTAMPTZ NOT NULL)`.

### `pulseroute.emergency_contacts` `[ACTIVE-CORE]`
`id (UUID PK)`, `patient_id (UUID FK → patient_profiles ON DELETE CASCADE)`, `name (TEXT NOT NULL)`, `relationship (TEXT NOT NULL)`, `phone_enc (BYTEA NOT NULL)`, `notify_sms (BOOLEAN NOT NULL DEFAULT true)`, `notify_whatsapp (BOOLEAN NOT NULL DEFAULT false)`, `priority_order (SMALLINT NOT NULL DEFAULT 1 CHECK >= 1)`, `created_at (TIMESTAMPTZ NOT NULL)`.

### `pulseroute.external_identity_links` `[FUTURE]`
ABHA/ABDM Health Locker readiness (not active without NHA sandbox/approval).  
`id (UUID PK)`, `patient_id (UUID FK → patient_profiles ON DELETE CASCADE)`, `provider (TEXT NOT NULL CHECK IN ('abdm_abha'))`, `external_id_enc (BYTEA NOT NULL)`, `external_id_bidx (TEXT UNIQUE NOT NULL)`, `verification_status (TEXT NOT NULL DEFAULT 'unverified' CHECK IN ('unverified','sandbox','verified'))`, `verified_at (TIMESTAMPTZ NULL)`.

---

## 4. Hospitals, Departments, Resources & Capacity (5 tables)

### `pulseroute.hospitals` `[ACTIVE-CORE]`
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `region_id (UUID FK → regions NOT NULL)`, `name (TEXT NOT NULL)`, `district (TEXT NOT NULL)`, `address (TEXT NOT NULL)`, `phone (TEXT NOT NULL)`, `tier (TEXT NOT NULL)`, `accreditation (TEXT NULL)`, `hfr_facility_id (TEXT UNIQUE NULL)`, `verification_status (TEXT NOT NULL DEFAULT 'unverified' CHECK IN ('unverified','pending_review','verified','suspended'))`, `data_source (TEXT NOT NULL DEFAULT 'simulated')`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `location (GEOGRAPHY(Point,4326) NOT NULL)`, `ambulance_bay_location (GEOGRAPHY(Point,4326) NULL)`, `total_beds`, `available_beds`, `icu_total`, `icu_available`, `er_capacity`, `er_available`, `ventilators_available`, `doctors_on_duty` (`INTEGER NOT NULL CHECK >= 0`), `nurses_on_duty (INTEGER NULL CHECK >= 0)`, `specialists_on_duty (INTEGER NULL CHECK >= 0)`, `doctor_availability (TEXT NULL)`, `acceptance_status (TEXT NOT NULL DEFAULT 'Pending Confirmation')`, `avg_response_mins (SMALLINT NULL CHECK >= 0)`, `operational_notes (TEXT NULL)`, `last_capacity_updated_at (TIMESTAMPTZ NULL)`, `updated_by (UUID FK → users NULL)`, `is_active (BOOLEAN NOT NULL DEFAULT true)`, `created_at`, `updated_at`.  
Checks: `available_beds <= total_beds`, `icu_available <= icu_total`, `er_available <= er_capacity`.  
Indexes: `GIST(location)`, `GIST(ambulance_bay_location)`, `INDEX(region_id, is_active, verification_status)`, `INDEX(last_capacity_updated_at)`.

### `pulseroute.hospital_departments` `[ACTIVE-CORE]`
`id (UUID PK)`, `hospital_id (UUID FK → hospitals ON DELETE CASCADE)`, `department_code (TEXT NOT NULL)`, `display_name (TEXT NOT NULL)`, `is_24x7 (BOOLEAN NOT NULL DEFAULT true)`, `operational_status (TEXT NOT NULL DEFAULT 'active' CHECK IN ('active','limited','unavailable'))`, `head_contact_phone (TEXT NULL)`, `updated_at`. `UNIQUE(hospital_id, department_code)`.

### `pulseroute.hospital_resources` `[ACTIVE-CORE]`
`id (UUID PK)`, `hospital_id (UUID FK → hospitals ON DELETE CASCADE)`, `resource_type (TEXT NOT NULL CHECK IN ('speciality','facility','equipment','specialist_role'))`, `code (TEXT NOT NULL)`, `label (TEXT NOT NULL)`, `status (TEXT NOT NULL DEFAULT 'available' CHECK IN ('available','busy','maintenance','unavailable'))`, `quantity_available (INTEGER NULL CHECK >= 0)`, `data_source (TEXT NOT NULL DEFAULT 'simulated')`, `updated_at`. `UNIQUE(hospital_id, resource_type, code)`.

### `pulseroute.hospital_capacity_snapshots` `[ACTIVE-CORE — Append-Only]`
`id (UUID PK)`, `hospital_id (UUID FK → hospitals ON DELETE RESTRICT)`, `available_beds`, `total_beds`, `icu_available`, `icu_total`, `er_available`, `er_capacity`, `ventilators_available`, `doctors_on_duty`, `nurses_on_duty (NULL)`, `data_source`, `recorded_by (UUID FK → users ON DELETE SET NULL)`, `recorded_at (TIMESTAMPTZ NOT NULL DEFAULT now())`.  
Checks: non-negative capacity values, `available_beds <= total_beds`, `icu_available <= icu_total`, `er_available <= er_capacity`.  
Index: `INDEX(hospital_id, recorded_at)`.

### `pulseroute.saved_hospitals` `[ACTIVE-CORE]`
Composite PK `(user_id FK → users ON DELETE CASCADE, hospital_id FK → hospitals ON DELETE CASCADE)`, `created_at (TIMESTAMPTZ NOT NULL)`.

---

## 5. Doctors, Staff & `Plan & Book` B2 Appointments (6 tables)

### `pulseroute.staff_profiles` `[ACTIVE-CORE]`
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `user_id (UUID UNIQUE FK → users NULL)`, `hospital_id (UUID FK → hospitals NOT NULL)`, `staff_type (TEXT NOT NULL DEFAULT 'doctor' CHECK IN ('doctor','nurse','emt','coordinator'))`, `full_name (TEXT NOT NULL)`, `speciality (TEXT NULL)`, `qualification (TEXT NULL)`, `registration_number (TEXT NULL — NMC/SMC/HPR)`, `verification_status (TEXT NOT NULL DEFAULT 'unverified' CHECK IN ('unverified','verified'))`, `experience_years (SMALLINT NULL CHECK >= 0)`, `languages (TEXT[] NOT NULL DEFAULT '{}')`, `availability_status (TEXT NOT NULL DEFAULT 'Simulated On-Call')`, `consultation_fee_inr (NUMERIC(12,2) NULL CHECK >= 0)`, `rating (NUMERIC(2,1) NULL CHECK BETWEEN 0 AND 5)`, `bio (TEXT NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `updated_at`.

### `pulseroute.doctor_schedules` `[FUTURE]`
`id (UUID PK)`, `staff_id (UUID FK → staff_profiles ON DELETE CASCADE)`, `hospital_id (UUID FK → hospitals NOT NULL)`, `day_of_week (SMALLINT CHECK BETWEEN 0 AND 6)`, `start_time (TIME NOT NULL)`, `end_time (TIME NOT NULL CHECK > start_time)`, `slot_duration_mins (SMALLINT NOT NULL DEFAULT 20 CHECK BETWEEN 10 AND 120)`, `timezone (TEXT NOT NULL DEFAULT 'Asia/Kolkata')`, `consultation_mode (TEXT NOT NULL CHECK IN ('in_person','video','both'))`, `is_active (BOOLEAN NOT NULL DEFAULT true)`.

### `pulseroute.appointment_slots` `[FUTURE — Double-Booking Lock]`
Transaction-safe slot allocation via `SELECT ... FOR UPDATE` + unique active constraint.  
`id (UUID PK)`, `schedule_id (UUID FK → doctor_schedules NULL)`, `staff_id (UUID FK → staff_profiles NOT NULL)`, `hospital_id (UUID FK → hospitals NOT NULL)`, `slot_start_at (TIMESTAMPTZ NOT NULL)`, `slot_end_at (TIMESTAMPTZ NOT NULL CHECK > slot_start_at)`, `consultation_mode (TEXT NOT NULL CHECK IN ('in_person','video'))`, `slot_status (TEXT NOT NULL DEFAULT 'available' CHECK IN ('available','hold_pending','booked','blocked'))`, `hold_expires_at (TIMESTAMPTZ NULL)`, `held_by_user_id (UUID FK → users NULL)`, `version (INTEGER NOT NULL DEFAULT 1)`.  
Constraint: `UNIQUE(staff_id, slot_start_at, consultation_mode)`.

### `pulseroute.consultations` `[ACTIVE-CORE]`
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `idempotency_key (TEXT NULL)`, `patient_id (UUID FK → users NOT NULL)`, `staff_id (UUID FK → staff_profiles NOT NULL)`, `hospital_id (UUID FK → hospitals NOT NULL)`, `reason (TEXT NOT NULL)`, `preferred_time_label (TEXT NULL)`, `preferred_start_at (TIMESTAMPTZ NULL)`, `status (TEXT NOT NULL DEFAULT 'requested')`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`, `updated_at`.  
Constraint: `UNIQUE(patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL`.

### `pulseroute.appointments` `[ACTIVE-CORE]`
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `idempotency_key (TEXT NULL)`, `consultation_id (UUID FK → consultations NULL)`, `slot_id (UUID FK → appointment_slots ON DELETE RESTRICT NULL)`, `patient_id (UUID FK → users NOT NULL)`, `staff_id (UUID FK → staff_profiles NOT NULL)`, `hospital_id (UUID FK → hospitals NOT NULL)`, `scheduled_at (TIMESTAMPTZ NULL)`, `display_time_legacy (TEXT NULL)`, `mode (TEXT NOT NULL CHECK IN ('in_person','video','legacy_follow_up'))`, `status (TEXT NOT NULL CHECK IN ('hold_pending','requested','confirmed','rescheduled','cancelled','no_show','completed','scheduled_demo'))`, `cancellation_reason (TEXT NULL)`, `cancelled_by (UUID FK → users NULL)`, `rescheduled_from_id (UUID FK → appointments NULL)`, `notes (TEXT NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`, `updated_at`.  
Constraint: `UNIQUE(patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL`, partial `UNIQUE(slot_id) WHERE slot_id IS NOT NULL AND status NOT IN ('cancelled','no_show')`.

### `pulseroute.video_sessions` `[FUTURE]`
Metadata only — requires external WebRTC SDK + Telemedicine Practice Guidelines (2020) consent.  
`id (UUID PK)`, `appointment_id (UUID UNIQUE FK → appointments ON DELETE CASCADE)`, `provider (TEXT NOT NULL)`, `room_ref (TEXT UNIQUE NOT NULL)`, `telemedicine_consent_id (UUID FK → consent_records NULL)`, `status (TEXT NOT NULL DEFAULT 'planned' CHECK IN ('planned','ready','active','ended','failed'))`, `started_at`, `ended_at`.

---

## 6. Emergency Requests, Routing & Ambulances (`Plan & Book` B1) (9 tables)

### `pulseroute.emergency_requests` `[ACTIVE-CORE]`
`id (UUID PK)`, `display_code (TEXT UNIQUE NOT NULL)`, `idempotency_key (TEXT NULL)`, `region_id (UUID FK → regions NOT NULL)`, `patient_id (UUID FK → users NOT NULL)`, `patient_profile_id (UUID FK → patient_profiles NULL)`, `patient_name_snapshot (TEXT NOT NULL)`, `age_snapshot (SMALLINT NULL CHECK BETWEEN 0 AND 120)`, `contact_phone_enc (BYTEA NOT NULL)`, `emergency_contact_enc (BYTEA NULL)`, `location_label (TEXT NOT NULL)`, `pickup_location (GEOGRAPHY(Point,4326) NOT NULL)`, `category (TEXT NOT NULL CHECK IN ('cardiac','trauma','breathing','stroke','maternity','burns','other'))`, `self_reported_urgency (TEXT NULL — non-diagnostic, never alters ranking)`, `required_speciality (TEXT NULL)`, `situation_summary (TEXT NOT NULL)`, `allergies_snapshot (TEXT NULL)`, `history_snapshot (TEXT NULL)`, `selected_hospital_id (UUID FK → hospitals NULL)`, `fallback_hospital_ids (UUID[] NOT NULL DEFAULT '{}')`, `match_score (SMALLINT NULL CHECK BETWEEN 0 AND 100)`, `transport_mode (TEXT NOT NULL CHECK IN ('ambulance','self'))`, `status (TEXT NOT NULL CHECK IN ('draft_local','submitted','pending_hospital','accepted','rejected','cancelled','completed'))`, `ack_sla_deadline (TIMESTAMPTZ NULL)`, `hospital_response_reason (TEXT NULL)`, `hospital_responded_by (UUID FK → users NULL)`, `hospital_responded_at (TIMESTAMPTZ NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `migration_notes (TEXT NULL)`, `created_at`, `updated_at`.  
Valid Transitions: `draft_local → submitted → pending_hospital → (accepted | rejected | cancelled)`; `accepted → (completed | cancelled)`. **Never auto-accepted!**  
Indexes: `UNIQUE(patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL`, `GIST(pickup_location)`, `INDEX(selected_hospital_id, status, created_at DESC)`, `INDEX(patient_id, created_at DESC)`.

### `pulseroute.emergency_status_events` `[ACTIVE-CORE — Append-Only]`
`id (UUID PK)`, `emergency_request_id (UUID FK → emergency_requests ON DELETE CASCADE)`, `from_status (TEXT NULL)`, `to_status (TEXT NOT NULL)`, `actor_id (UUID FK → users NULL)`, `reason (TEXT NULL)`, `created_at (TIMESTAMPTZ NOT NULL)`.

### `pulseroute.emergency_route_estimates` `[ACTIVE-CORE]`
`id (UUID PK)`, `emergency_request_id (UUID FK → emergency_requests ON DELETE CASCADE NULL)`, `hospital_id (UUID FK → hospitals NOT NULL)`, `origin_location (GEOGRAPHY(Point,4326) NOT NULL)`, `route_path (GEOGRAPHY(LineString,4326) NULL)`, `route_type (TEXT NOT NULL CHECK IN ('fastest','shortest','fallback_simulated'))`, `provider (TEXT NOT NULL)`, `traffic_aware (BOOLEAN NOT NULL DEFAULT false)`, `distance_meters (INTEGER NOT NULL CHECK >= 0)`, `duration_seconds (INTEGER NOT NULL CHECK >= 0)`, `computed_at (TIMESTAMPTZ NOT NULL)`.

### `pulseroute.ambulance_operators` `[FUTURE]`
`id (UUID PK)`, `region_id (UUID FK → regions NOT NULL)`, `name (TEXT NOT NULL)`, `operator_type (TEXT NOT NULL CHECK IN ('govt_108','hospital_owned','private_partner','simulated'))`, `license_number (TEXT NULL)`, `verification_status (TEXT NOT NULL DEFAULT 'unverified' CHECK IN ('unverified','verified','suspended'))`, `support_phone (TEXT NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `is_active (BOOLEAN NOT NULL DEFAULT true)`, `created_at`.

### `pulseroute.ambulance_units` `[ACTIVE-CORE]`
`id (UUID PK)`, `region_id (UUID FK → regions NOT NULL)`, `operator_id (UUID FK → ambulance_operators NULL)`, `unit_code (TEXT UNIQUE NOT NULL)`, `vehicle_tier (TEXT NOT NULL CHECK IN ('bls','als','cardiac','neonatal','patient_transport','wheelchair'))`, `vehicle_type_label (TEXT NOT NULL)`, `equipment_flags (TEXT[] NOT NULL DEFAULT '{}' — e.g. oxygen, ventilator, stretcher, defibrillator)`, `data_source (TEXT NOT NULL DEFAULT 'simulated')`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `last_known_location (GEOGRAPHY(Point,4326) NULL)`, `last_ping_at (TIMESTAMPTZ NULL)`, `operational_status (TEXT NOT NULL DEFAULT 'available' CHECK IN ('available','assigned','maintenance','offline'))`, `assigned_crew_user_id (UUID FK → users NULL)`.  
Index: `GIST(last_known_location)`.

### `pulseroute.ambulance_tariff_rules` `[FUTURE]`
`id (UUID PK)`, `operator_id (UUID FK → ambulance_operators ON DELETE CASCADE)`, `region_id (UUID FK → regions NOT NULL)`, `vehicle_tier (TEXT NOT NULL)`, `base_fare_inr (NUMERIC(12,2) NOT NULL CHECK >= 0)`, `per_km_inr (NUMERIC(12,2) NOT NULL CHECK >= 0)`, `wait_per_15m_inr (NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK >= 0)`, `equipment_addon_json (JSONB NOT NULL DEFAULT '{}')`, `night_surcharge_pct (NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK BETWEEN 0 AND 200)`, `effective_from (TIMESTAMPTZ NOT NULL)`, `effective_to (TIMESTAMPTZ NULL CHECK > effective_from)`.

### `pulseroute.scheduled_ambulance_bookings` `[FUTURE — Plan & Book B1]`
Completely decoupled from emergency assistance!  
`id (UUID PK)`, `display_code (TEXT UNIQUE NOT NULL)`, `idempotency_key (TEXT NULL)`, `region_id (UUID FK → regions NOT NULL)`, `patient_id (UUID FK → users NOT NULL)`, `operator_id (UUID FK → ambulance_operators NULL)`, `assigned_unit_id (UUID FK → ambulance_units NULL)`, `pickup_label (TEXT NOT NULL)`, `pickup_location (GEOGRAPHY(Point,4326) NOT NULL)`, `destination_label (TEXT NOT NULL)`, `destination_hospital_id (UUID FK → hospitals NULL)`, `destination_location (GEOGRAPHY(Point,4326) NOT NULL)`, `scheduled_pickup_at (TIMESTAMPTZ NOT NULL)`, `window_end_at (TIMESTAMPTZ NULL)`, `recurrence_rule (TEXT NULL — optional dialysis/chemo RFC 5545 RRULE)`, `vehicle_tier (TEXT NOT NULL)`, `required_equipment (TEXT[] NOT NULL DEFAULT '{}')`, `attendant_required (BOOLEAN NOT NULL DEFAULT false)`, `estimated_fare_inr (NUMERIC(12,2) NULL CHECK >= 0)`, `fare_breakdown_json (JSONB NULL — marked Estimate Only)`, `status (TEXT NOT NULL CHECK IN ('draft','estimated','requested','provider_confirmed','rejected','rescheduled','cancelled','en_route_pickup','arrived_pickup','in_transit','completed'))`, `cancellation_reason (TEXT NULL)`, `rescheduled_from_id (UUID FK → scheduled_ambulance_bookings NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`, `updated_at`.  
Constraint: `UNIQUE(patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL`. Indexes: `GIST(pickup_location)`, `GIST(destination_location)`, `INDEX(scheduled_pickup_at, status)`.

### `pulseroute.ambulance_dispatches` `[ACTIVE-CORE]`
Emergency dispatch trips (`NOT DISPATCHED` until real integration confirms).  
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `emergency_request_id (UUID FK → emergency_requests NULL)`, `ambulance_unit_id (UUID FK → ambulance_units NULL)`, `operator_id (UUID FK → ambulance_operators NULL)`, `patient_id (UUID FK → users NOT NULL)`, `destination_hospital_id (UUID FK → hospitals NOT NULL)`, `pickup_label (TEXT NOT NULL)`, `pickup_location (GEOGRAPHY(Point,4326) NOT NULL)`, `destination_location (GEOGRAPHY(Point,4326) NULL)`, `status (TEXT NOT NULL CHECK IN ('request_submitted','awaiting_confirmation','assigned','en_route','picked_up','arrived','cancelled'))`, `eta_mins (SMALLINT NULL CHECK >= 0)`, `driver_name_snapshot (TEXT NULL)`, `driver_phone_enc (BYTEA NULL)`, `paramedic_name_snapshot (TEXT NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`, `updated_at`.

### `pulseroute.ambulance_location_pings` `[ACTIVE-CORE]`
`id (UUID PK)`, `dispatch_id (UUID FK → ambulance_dispatches ON DELETE CASCADE NULL)`, `scheduled_booking_id (UUID FK → scheduled_ambulance_bookings ON DELETE CASCADE NULL)`, `location (GEOGRAPHY(Point,4326) NOT NULL)`, `speed_kmh (NUMERIC(5,2) NULL)`, `heading_deg (SMALLINT NULL CHECK BETWEEN 0 AND 360)`, `data_source (TEXT NOT NULL DEFAULT 'simulated')`, `recorded_at (TIMESTAMPTZ NOT NULL)`.  
Check: exactly one of `dispatch_id` / `scheduled_booking_id` is non-null. Indexes: `INDEX(dispatch_id, recorded_at DESC)`, `GIST(location)`.

---

## 7. Clinical Records, Prescriptions, Discharge & Feedback (5 tables)

### `pulseroute.prescriptions` `[ACTIVE-CORE]`
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `patient_id (UUID FK → users NOT NULL)`, `staff_id (UUID FK → staff_profiles NULL)`, `hospital_id (UUID FK → hospitals NULL)`, `appointment_id (UUID FK → appointments NULL)`, `doctor_name_snapshot (TEXT NOT NULL)`, `hospital_name_snapshot (TEXT NOT NULL)`, `issued_date (DATE NOT NULL)`, `summary (TEXT NULL)`, `digital_signature_ref (TEXT NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`.

### `pulseroute.prescription_items` `[ACTIVE-CORE]`
`id (UUID PK)`, `prescription_id (UUID FK → prescriptions ON DELETE CASCADE)`, `medicine_name (TEXT NOT NULL)`, `dosage_instruction (TEXT NOT NULL)`, `duration_text (TEXT NOT NULL)`, `sort_order (SMALLINT NOT NULL DEFAULT 0)`.

### `pulseroute.medical_documents` `[ACTIVE-CORE]`
Metadata only — binary bytes reside in private India-region encrypted object storage.  
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `patient_id (UUID FK → users NOT NULL)`, `original_filename (TEXT NOT NULL)`, `category (TEXT NOT NULL)`, `object_storage_key (TEXT UNIQUE NULL)`, `mime_type (TEXT NULL)`, `size_bytes (BIGINT NULL CHECK >= 0)`, `size_label_legacy (TEXT NULL)`, `sha256_checksum (TEXT NULL)`, `malware_scan_status (TEXT NOT NULL DEFAULT 'simulated' CHECK IN ('pending','clean','quarantined','simulated'))`, `uploaded_at (TIMESTAMPTZ NOT NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`.

### `pulseroute.discharge_plans` `[FUTURE]`
`id (UUID PK)`, `patient_id (UUID FK → users NOT NULL)`, `hospital_id (UUID FK → hospitals NOT NULL)`, `emergency_request_id (UUID FK → emergency_requests NULL)`, `scheduled_ambulance_id (UUID FK → scheduled_ambulance_bookings NULL)`, `followup_appointment_id (UUID FK → appointments NULL)`, `checklist_json (JSONB NOT NULL DEFAULT '[]')`, `milestones_json (JSONB NOT NULL DEFAULT '[]')`, `status (TEXT NOT NULL DEFAULT 'draft' CHECK IN ('draft','active','completed'))`, `created_at`, `updated_at`.

### `pulseroute.feedback_entries` `[FUTURE]`
`id (UUID PK)`, `user_id (UUID FK → users NOT NULL)`, `target_type (TEXT NOT NULL CHECK IN ('emergency_request','hospital','appointment','ambulance_dispatch','scheduled_ambulance'))`, `target_id (UUID NOT NULL)`, `rating (SMALLINT NOT NULL CHECK BETWEEN 1 AND 5)`, `comment (TEXT NULL)`, `is_safety_flag (BOOLEAN NOT NULL DEFAULT false)`, `created_at`.

---

## 8. Family Circle, Consent, WhatsApp & Notifications (7 tables)

### `pulseroute.family_circles` `[FUTURE]`
`id (UUID PK)`, `owner_patient_id (UUID UNIQUE FK → users ON DELETE CASCADE)`, `created_at`.

### `pulseroute.family_memberships` `[FUTURE]`
Independent caregiver accounts — zero shared passwords!  
`id (UUID PK)`, `circle_id (UUID FK → family_circles ON DELETE CASCADE)`, `member_user_id (UUID FK → users NULL)`, `invited_contact_bidx (TEXT NOT NULL)`, `relationship (TEXT NOT NULL)`, `invite_token_hash (TEXT UNIQUE NULL)`, `invite_expires_at (TIMESTAMPTZ NULL)`, `status (TEXT NOT NULL CHECK IN ('invited','active','revoked'))`, `revoked_at (TIMESTAMPTZ NULL)`, `created_at`.

### `pulseroute.family_permissions` `[FUTURE]`
`id (UUID PK)`, `membership_id (UUID FK → family_memberships ON DELETE RESTRICT)`, `permission_category (TEXT NOT NULL CHECK IN ('emergency_alerts','live_location','medical_summary','records_read','appointments','bookings_assist','billing'))`, `granted (BOOLEAN NOT NULL DEFAULT false)`, `granted_at (TIMESTAMPTZ NULL)`, `expires_at (TIMESTAMPTZ NULL CHECK > granted_at)`, `revoked_at (TIMESTAMPTZ NULL CHECK >= granted_at)`. `UNIQUE(membership_id, permission_category)`.

### `pulseroute.consent_records` `[ACTIVE-CORE — Append-Only Proof History]`
Immutable event log (withdrawals append a new `event_type='withdrawn'` row; zero `UPDATE`/`DELETE` grant for `pr_app_rw`!).  
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `user_id (UUID FK → users NOT NULL)`, `purpose (TEXT NOT NULL)`, `scope (TEXT[] NOT NULL)`, `language (TEXT NOT NULL DEFAULT 'en')`, `policy_version (TEXT NOT NULL)`, `event_type (TEXT NOT NULL CHECK IN ('granted','withdrawn'))`, `channel (TEXT NULL)`, `created_at (TIMESTAMPTZ NOT NULL)`.  
Index: `INDEX(user_id, purpose, created_at DESC)`.

### `pulseroute.whatsapp_bindings` `[FUTURE — Meta WhatsApp Business Platform]`
No messages sent in demo mode (`DEMO / NOT CONNECTED`).  
`id (UUID PK)`, `user_id (UUID UNIQUE FK → users ON DELETE CASCADE)`, `phone_enc (BYTEA NOT NULL)`, `phone_bidx (TEXT UNIQUE NOT NULL)`, `opt_in_status (TEXT NOT NULL DEFAULT 'not_connected' CHECK IN ('not_connected','pending_otp','opted_in','stopped'))`, `category_prefs_json (JSONB NOT NULL DEFAULT '{}')`, `consent_record_id (UUID FK → consent_records NULL)`, `opted_in_at (TIMESTAMPTZ NULL)`, `stopped_at (TIMESTAMPTZ NULL)`, `updated_at`.

### `pulseroute.notifications` `[ACTIVE-CORE]`
`id (UUID PK)`, `legacy_id (TEXT UNIQUE NULL)`, `recipient_user_id (UUID FK → users NULL)`, `recipient_role (TEXT NOT NULL)`, `hospital_id (UUID FK → hospitals NULL)`, `channel (TEXT NOT NULL CHECK IN ('in_app','web_push','sms','whatsapp','sms_sim','whatsapp_sim'))`, `title (TEXT NOT NULL)`, `message (TEXT NOT NULL)`, `severity (TEXT NOT NULL DEFAULT 'info')`, `is_read (BOOLEAN NOT NULL DEFAULT false)`, `read_at (TIMESTAMPTZ NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`.

### `pulseroute.notification_deliveries` `[FUTURE — Outbox Queue]`
Zero-PHI template deliveries + webhook receipts + expiring `/s/<token>` refs.  
`id (UUID PK)`, `notification_id (UUID FK → notifications ON DELETE CASCADE)`, `channel (TEXT NOT NULL)`, `template_id (TEXT NULL — approved DLT/Meta template)`, `action_token_hash (TEXT UNIQUE NULL — short-lived authenticated link)`, `action_token_expires_at (TIMESTAMPTZ NULL)`, `provider_message_id (TEXT NULL)`, `delivery_status (TEXT NOT NULL CHECK IN ('queued','sent','delivered','read','failed','simulated'))`, `attempt_count (SMALLINT NOT NULL DEFAULT 0)`, `next_retry_at (TIMESTAMPTZ NULL)`, `error_code (TEXT NULL)`, `updated_at`.

---

## 9. Pharmacy, Laboratory & Affordability (9 tables)

### `pulseroute.pharmacies` `[FUTURE]`
`id (UUID PK)`, `region_id (UUID FK → regions NOT NULL)`, `name (TEXT NOT NULL)`, `drug_license_number (TEXT NULL)`, `verification_status (TEXT NOT NULL DEFAULT 'unverified')`, `location (GEOGRAPHY(Point,4326) NOT NULL)`, `supports_delivery (BOOLEAN NOT NULL DEFAULT false)`, `is_24x7 (BOOLEAN NOT NULL DEFAULT false)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `is_active (BOOLEAN NOT NULL DEFAULT true)`. Index: `GIST(location)`.

### `pulseroute.pharmacy_orders` `[FUTURE]`
`id (UUID PK)`, `display_code (TEXT UNIQUE NOT NULL)`, `idempotency_key (TEXT NULL)`, `patient_id (UUID FK → users NOT NULL)`, `pharmacy_id (UUID FK → pharmacies NOT NULL)`, `prescription_id (UUID FK → prescriptions NULL)`, `consent_record_id (UUID FK → consent_records NULL)`, `fulfillment_mode (TEXT NOT NULL CHECK IN ('pickup','delivery'))`, `estimated_total_inr (NUMERIC(12,2) NULL CHECK >= 0)`, `status (TEXT NOT NULL CHECK IN ('requested','quoted','confirmed','ready','dispatched','completed','cancelled'))`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`, `updated_at`. `UNIQUE(patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL`.

### `pulseroute.laboratories` `[FUTURE]`
`id (UUID PK)`, `region_id (UUID FK → regions NOT NULL)`, `name (TEXT NOT NULL)`, `accreditation_ref (TEXT NULL — NABL)`, `verification_status (TEXT NOT NULL DEFAULT 'unverified')`, `location (GEOGRAPHY(Point,4326) NOT NULL)`, `supports_home_collection (BOOLEAN NOT NULL DEFAULT false)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `is_active (BOOLEAN NOT NULL DEFAULT true)`. Index: `GIST(location)`.

### `pulseroute.lab_orders` `[FUTURE]`
`id (UUID PK)`, `display_code (TEXT UNIQUE NOT NULL)`, `idempotency_key (TEXT NULL)`, `patient_id (UUID FK → users NOT NULL)`, `laboratory_id (UUID FK → laboratories NOT NULL)`, `ordered_by_staff_id (UUID FK → staff_profiles NULL)`, `test_codes (TEXT[] NOT NULL CHECK cardinality >= 1)`, `collection_mode (TEXT NOT NULL CHECK IN ('walk_in','home_collection'))`, `scheduled_at (TIMESTAMPTZ NULL)`, `estimated_total_inr (NUMERIC(12,2) NULL CHECK >= 0)`, `status (TEXT NOT NULL CHECK IN ('requested','confirmed','sample_collected','processing','report_ready','cancelled'))`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`, `updated_at`. `UNIQUE(patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL`.

### `pulseroute.lab_reports` `[FUTURE]`
Metadata only — encrypted report PDFs in object storage.  
`id (UUID PK)`, `lab_order_id (UUID FK → lab_orders ON DELETE CASCADE)`, `patient_id (UUID FK → users NOT NULL)`, `object_storage_key (TEXT UNIQUE NULL)`, `sha256_checksum (TEXT NULL)`, `has_abnormal_flag (BOOLEAN NOT NULL DEFAULT false)`, `verified_by_lab (BOOLEAN NOT NULL DEFAULT false)`, `issued_at (TIMESTAMPTZ NULL)`.

### `pulseroute.scheme_packages` `[FUTURE — PM-JAY & Telangana Aarogyasri]`
`id (UUID PK)`, `region_id (UUID FK → regions NOT NULL)`, `scheme_code (TEXT NOT NULL CHECK IN ('pmjay','aarogyasri','state_other'))`, `package_code (TEXT NOT NULL)`, `procedure_name (TEXT NOT NULL)`, `indicative_limit_inr (NUMERIC(12,2) NULL CHECK >= 0)`, `source_reference (TEXT NULL)`, `data_source (TEXT NOT NULL DEFAULT 'simulated')`, `updated_at`. `UNIQUE(scheme_code, package_code)`.

### `pulseroute.insurance_policies` `[FUTURE — Private & Employer Insurance]`
`id (UUID PK)`, `patient_id (UUID FK → users ON DELETE CASCADE)`, `payer_name (TEXT NOT NULL)`, `policy_type (TEXT NOT NULL CHECK IN ('private','employer','pmjay','aarogyasri'))`, `policy_number_enc (BYTEA NOT NULL)`, `policy_number_last4 (TEXT NULL)`, `valid_until (DATE NULL)`, `verification_status (TEXT NOT NULL DEFAULT 'unverified')`, `created_at`.

### `pulseroute.cost_estimates` `[FUTURE — Non-Blocking]`
`id (UUID PK)`, `region_id (UUID FK → regions NOT NULL)`, `hospital_id (UUID FK → hospitals NULL)`, `procedure_label (TEXT NOT NULL)`, `min_estimate_inr (NUMERIC(12,2) NOT NULL CHECK >= 0)`, `max_estimate_inr (NUMERIC(12,2) NOT NULL CHECK >= min_estimate_inr)`, `breakdown_json (JSONB NOT NULL DEFAULT '{}')`, `disclaimer (TEXT NOT NULL)`, `data_source (TEXT NOT NULL DEFAULT 'simulated')`, `updated_at`.

### `pulseroute.preauth_requests` `[FUTURE]`
Never blocks emergency admission!  
`id (UUID PK)`, `patient_id (UUID FK → users NOT NULL)`, `policy_id (UUID FK → insurance_policies NOT NULL)`, `hospital_id (UUID FK → hospitals NOT NULL)`, `appointment_id (UUID FK → appointments NULL)`, `requested_amount_inr (NUMERIC(12,2) NULL CHECK >= 0)`, `status (TEXT NOT NULL CHECK IN ('draft','submitted','query_raised','approved','rejected','cancelled'))`, `payer_ref (TEXT NULL)`, `created_at`, `updated_at`.

---

## 10. Handover QR, Offline Sync, Governance & Integrations (5 tables)

### `pulseroute.qr_tokens` `[FUTURE — PULSE PASS]`
Minimal emergency info only (blood group, critical allergies, emergency contacts) — **never full PHI**.  
`id (UUID PK)`, `patient_id (UUID FK → users ON DELETE CASCADE)`, `token_hash (TEXT UNIQUE NOT NULL — SHA-256 of opaque token)`, `allowed_scope (TEXT[] NOT NULL DEFAULT '{blood_group,allergies,emergency_contacts}')`, `expires_at (TIMESTAMPTZ NOT NULL)`, `revoked_at (TIMESTAMPTZ NULL)`, `last_scanned_at (TIMESTAMPTZ NULL)`, `scan_count (INTEGER NOT NULL DEFAULT 0)`, `created_at`.

### `pulseroute.er_handover_packets` `[FUTURE — PULSE BRIDGE]`
Structured SBAR pre-arrival summary & ER acknowledgement.  
`id (UUID PK)`, `emergency_request_id (UUID FK → emergency_requests ON DELETE CASCADE)`, `authored_by_user_id (UUID FK → users NULL)`, `sbar_json (JSONB NOT NULL)`, `verified_verbally_by_staff (BOOLEAN NOT NULL DEFAULT false)`, `acknowledged_by_staff_id (UUID FK → staff_profiles NULL)`, `acknowledged_at (TIMESTAMPTZ NULL)`, `is_simulated (BOOLEAN NOT NULL DEFAULT false)`, `created_at`.

### `pulseroute.offline_sync_events` `[FUTURE — PULSE LITE]`
`id (UUID PK)`, `user_id (UUID FK → users NOT NULL)`, `client_device_id (TEXT NOT NULL)`, `idempotency_key (TEXT NOT NULL)`, `entity_type (TEXT NOT NULL)`, `entity_id (UUID NULL)`, `sync_status (TEXT NOT NULL CHECK IN ('queued','sent','confirmed','conflict','failed'))`, `received_at (TIMESTAMPTZ NOT NULL)`. `UNIQUE(user_id, idempotency_key)`.

### `pulseroute.audit_logs` `[ACTIVE-CORE — Append-Only]`
Covers security events, PHI reads, admin actions, QR scans, and **family activity & access auditing**.  
`id (UUID PK)`, `event_id (TEXT UNIQUE NOT NULL)`, `occurred_at (TIMESTAMPTZ NOT NULL)`, `event_type (TEXT NOT NULL)`, `action (TEXT NOT NULL)`, `outcome (TEXT NOT NULL)`, `actor_user_id (UUID FK → users NULL)`, `actor_role (TEXT NULL)`, `subject_user_id (UUID FK → users NULL — enables family/patient access history)`, `resource_type (TEXT NULL)`, `resource_id (TEXT NULL)`, `ip_address (INET NULL)`, `metadata_sanitized (JSONB NOT NULL DEFAULT '{}')`.  
*Never contains passwords, tokens, raw cookies, or full clinical free-text.*

### `pulseroute.integration_connections` `[ACTIVE-CORE]`
`id (UUID PK)`, `region_id (UUID FK → regions NULL)`, `hospital_id (UUID FK → hospitals NULL)`, `provider_type (TEXT NOT NULL CHECK IN ('hmis_fhir','ems_dispatch','abdm_abha','routing_traffic','sms_dlt','whatsapp','video_webrtc','insurance_nhcx','pharmacy','laboratory','blood_bank'))`, `provider_name (TEXT NOT NULL)`, `environment (TEXT NOT NULL CHECK IN ('sandbox','production'))`, `secret_ref (TEXT NOT NULL — vault key ID only)`, `status (TEXT NOT NULL DEFAULT 'inactive' CHECK IN ('inactive','testing','active','error'))`, `last_sync_at (TIMESTAMPTZ NULL)`, `created_at`, `updated_at`.

---

## 11. Row Level Security (RLS) Policy Matrix (Defense-in-Depth)

All tables live in private schema `pulseroute` (`anon`/`authenticated`/`PUBLIC` revoked) with `ENABLE` + `FORCE ROW LEVEL SECURITY`. FastAPI sets transaction-local `app.current_user_id`, `app.current_role`, `app.current_hospital_id`, `app.current_operator_id` via `set_config(..., true)`.

| Table Group | `patient` | `family_caregiver` | `ambulance_operator` | `hospital_admin` | `doctor` | `pharmacy_staff` | `lab_staff` | `insurance_support` | `platform_admin` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `users`, `user_sessions`, `user_preferences` | Own | Own | Own | Own | Own | Own | Own | Own | Admin read (no hashes) |
| `patient_profiles`, `emergency_contacts` | Own | If `medical_summary` perm | Assigned trip snapshot | Handover on active req | Assigned patient | Denied | Denied | Denied | Audited read |
| `hospitals`, `departments`, `resources` | Public read | Public read | Public read | Update **own `hospital_id`** | Public read | Public read | Public read | Public read | Full |
| `emergency_requests`, `er_handover_packets` | Own | If `emergency_alerts` perm | Assigned dispatch | **Own `hospital_id`** | **Own `hospital_id`** | Denied | Denied | Denied | Full |
| `scheduled_ambulance_bookings`, `ambulance_dispatches` | Own | If `bookings_assist`/`live_location` | **Own `operator_id`** | Dest `hospital_id` read | Dest read | Denied | Denied | Denied | Full |
| `doctor_schedules`, `appointment_slots`, `appointments` | Own/public slots | If `appointments` perm | Denied | **Own `hospital_id`** | **Own `staff_id`** | Denied | Denied | Denied | Full |
| `prescriptions`, `medical_documents` | Own | If `records_read` perm | Denied | Denied | Assigned | Consented `pharmacy_order` | Denied | Denied | Audited read |
| `pharmacy_orders` | Own | If permitted | Denied | Denied | Read own Rx | **Own `pharmacy_id`** | Denied | Denied | Full |
| `lab_orders`, `lab_reports` | Own | If permitted | Denied | Own ordering | Ordered by self | Denied | **Own `laboratory_id`** | Denied | Full |
| `insurance_policies`, `preauth_requests` | Own | If `billing` perm | Denied | Own preauth | Denied | Denied | Denied | **Own `payer_code`** | Full |
| `consent_records`, `whatsapp_bindings`, `qr_tokens` | Own | Denied | Denied | Denied | Denied | Denied | Denied | Denied | Read-only (no raw tokens) |
| `audit_logs` | Read own `subject_user_id` access events (sanitized) | Denied | Denied | Denied | Denied | Denied | Denied | Denied | **Read-only (`INSERT` via app)** |
