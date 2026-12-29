"""Core clinical, emergency, ambulance, and governance tables (15 tables)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0002"
down_revision = '0001'
branch_labels = None
depends_on = None


def _assert_tables_empty(table_names: tuple[str, ...]) -> None:
    """Refuse destructive downgrade when any target table has FORCE RLS enabled or contains rows."""
    names_sql = ", ".join(f"'{t}'" for t in table_names)
    checks = " UNION ALL ".join(
        f"SELECT '{t}' AS tbl WHERE EXISTS (SELECT 1 FROM pulseroute.{t} LIMIT 1)"
        for t in table_names
    )
    op.execute(
        f"""
        DO $$
        DECLARE
            rls_forced text;
            non_empty  text;
        BEGIN
            SELECT string_agg(c.relname, ', ') INTO rls_forced
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'pulseroute'
              AND c.relname IN ({names_sql})
              AND c.relforcerowsecurity = true;
            IF rls_forced IS NOT NULL THEN
                RAISE EXCEPTION
                    'Refusing destructive downgrade: FORCE ROW LEVEL SECURITY active on: %. '
                    'Downgrade revision 0004 safely first so row checks cannot be hidden by RLS.',
                    rls_forced;
            END IF;
            SELECT string_agg(tbl, ', ') INTO non_empty
            FROM (
                {checks}
            ) s;
            IF non_empty IS NOT NULL THEN
                RAISE EXCEPTION
                    'Refusing destructive downgrade: non-empty table(s): %. '
                    'Data-bearing tables cannot be dropped by Alembic downgrade.',
                    non_empty;
            END IF;
        END $$;
        """
    )


def upgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    op.execute(
        """
CREATE TABLE pulseroute.consultations (
	patient_id UUID NOT NULL, 
	staff_id UUID NOT NULL, 
	hospital_id UUID NOT NULL, 
	reason TEXT NOT NULL, 
	preferred_time_label TEXT, 
	preferred_start_at TIMESTAMP WITH TIME ZONE, 
	status VARCHAR(32) DEFAULT 'requested' NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_consultations PRIMARY KEY (id), 
	CONSTRAINT fk_consultations_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_consultations_staff_id_staff_profiles FOREIGN KEY(staff_id) REFERENCES pulseroute.staff_profiles (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_consultations_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_consultations_legacy_id ON pulseroute.consultations (legacy_id);")
    op.execute("CREATE INDEX ix_pulseroute_consultations_patient_id ON pulseroute.consultations (patient_id);")
    op.execute("CREATE UNIQUE INDEX uq_consultations_patient_idempotency ON pulseroute.consultations (patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.medical_documents (
	patient_id UUID NOT NULL, 
	original_filename TEXT NOT NULL, 
	category TEXT NOT NULL, 
	object_storage_key TEXT, 
	mime_type VARCHAR(128), 
	size_bytes BIGINT, 
	size_label_legacy VARCHAR(32), 
	sha256_checksum VARCHAR(64), 
	malware_scan_status VARCHAR(24) DEFAULT 'simulated' NOT NULL, 
	uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	CONSTRAINT pk_medical_documents PRIMARY KEY (id), 
	CONSTRAINT ck_medical_documents_valid_size_bytes CHECK (size_bytes IS NULL OR size_bytes >= 0), 
	CONSTRAINT ck_medical_documents_valid_scan_status CHECK (malware_scan_status IN ('pending', 'clean', 'quarantined', 'simulated')), 
	CONSTRAINT fk_medical_documents_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_medical_documents_object_storage_key UNIQUE (object_storage_key)
);
        """
    )
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_medical_documents_legacy_id ON pulseroute.medical_documents (legacy_id);")
    op.execute("CREATE INDEX ix_pulseroute_medical_documents_patient_id ON pulseroute.medical_documents (patient_id);")
    op.execute(
        """
CREATE TABLE pulseroute.emergency_requests (
	display_code VARCHAR(64) NOT NULL, 
	region_id UUID NOT NULL, 
	patient_id UUID NOT NULL, 
	patient_profile_id UUID, 
	patient_name_snapshot TEXT NOT NULL, 
	age_snapshot SMALLINT, 
	contact_phone_enc BYTEA NOT NULL, 
	emergency_contact_enc BYTEA, 
	location_label TEXT NOT NULL, 
	pickup_location geography(POINT,4326) NOT NULL, 
	category VARCHAR(32) NOT NULL, 
	self_reported_urgency TEXT, 
	required_speciality TEXT, 
	situation_summary TEXT NOT NULL, 
	allergies_snapshot TEXT, 
	history_snapshot TEXT, 
	selected_hospital_id UUID, 
	fallback_hospital_ids UUID[] DEFAULT '{}' NOT NULL, 
	match_score SMALLINT, 
	transport_mode VARCHAR(16) NOT NULL, 
	status VARCHAR(32) DEFAULT 'pending_hospital' NOT NULL, 
	ack_sla_deadline TIMESTAMP WITH TIME ZONE, 
	hospital_response_reason TEXT, 
	hospital_responded_by UUID, 
	hospital_responded_at TIMESTAMP WITH TIME ZONE, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	migration_notes TEXT, 
	id UUID NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_emergency_requests PRIMARY KEY (id), 
	CONSTRAINT ck_emergency_requests_valid_age_snapshot CHECK (age_snapshot IS NULL OR (age_snapshot BETWEEN 0 AND 120)), 
	CONSTRAINT ck_emergency_requests_valid_category CHECK (category IN ('cardiac', 'trauma', 'breathing', 'stroke', 'maternity', 'burns', 'other')), 
	CONSTRAINT ck_emergency_requests_valid_match_score CHECK (match_score IS NULL OR (match_score BETWEEN 0 AND 100)), 
	CONSTRAINT ck_emergency_requests_valid_transport_mode CHECK (transport_mode IN ('ambulance', 'self')), 
	CONSTRAINT ck_emergency_requests_valid_status CHECK (status IN ('draft_local', 'submitted', 'pending_hospital', 'accepted', 'rejected', 'cancelled', 'completed')), 
	CONSTRAINT uq_emergency_requests_display_code UNIQUE (display_code), 
	CONSTRAINT fk_emergency_requests_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_emergency_requests_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_emergency_requests_patient_profile_id_patient_profiles FOREIGN KEY(patient_profile_id) REFERENCES pulseroute.patient_profiles (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_emergency_requests_selected_hospital_id_hospitals FOREIGN KEY(selected_hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_emergency_requests_hospital_responded_by_users FOREIGN KEY(hospital_responded_by) REFERENCES pulseroute.users (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX idx_emergency_requests_pickup_location ON pulseroute.emergency_requests USING gist (pickup_location);")
    op.execute("CREATE INDEX ix_emergency_requests_hospital_status_created ON pulseroute.emergency_requests (selected_hospital_id, status, created_at);")
    op.execute("CREATE INDEX ix_emergency_requests_patient_created ON pulseroute.emergency_requests (patient_id, created_at);")
    op.execute("CREATE UNIQUE INDEX uq_emergency_requests_patient_idempotency ON pulseroute.emergency_requests (patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.ambulance_units (
	region_id UUID NOT NULL, 
	operator_id UUID, 
	unit_code VARCHAR(64) NOT NULL, 
	vehicle_tier VARCHAR(32) DEFAULT 'als' NOT NULL, 
	vehicle_type_label TEXT NOT NULL, 
	equipment_flags TEXT[] DEFAULT '{}' NOT NULL, 
	last_known_location geography(POINT,4326), 
	last_ping_at TIMESTAMP WITH TIME ZONE, 
	operational_status VARCHAR(24) DEFAULT 'available' NOT NULL, 
	assigned_crew_user_id UUID, 
	id UUID NOT NULL, 
	data_source TEXT DEFAULT 'simulated' NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	CONSTRAINT pk_ambulance_units PRIMARY KEY (id), 
	CONSTRAINT ck_ambulance_units_valid_vehicle_tier CHECK (vehicle_tier IN ('bls', 'als', 'cardiac', 'neonatal', 'patient_transport', 'wheelchair')), 
	CONSTRAINT ck_ambulance_units_valid_data_source CHECK (data_source IN ('live_hmis', 'verified_manual', 'partner_api', 'test', 'simulated')), 
	CONSTRAINT ck_ambulance_units_valid_operational_status CHECK (operational_status IN ('available', 'assigned', 'maintenance', 'offline')), 
	CONSTRAINT fk_ambulance_units_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_ambulance_units_operator_id_ambulance_operators FOREIGN KEY(operator_id) REFERENCES pulseroute.ambulance_operators (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_ambulance_units_unit_code UNIQUE (unit_code), 
	CONSTRAINT fk_ambulance_units_assigned_crew_user_id_users FOREIGN KEY(assigned_crew_user_id) REFERENCES pulseroute.users (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX idx_ambulance_units_last_known_location ON pulseroute.ambulance_units USING gist (last_known_location);")
    op.execute("CREATE INDEX ix_pulseroute_ambulance_units_operator_id ON pulseroute.ambulance_units (operator_id);")
    op.execute("CREATE INDEX ix_pulseroute_ambulance_units_region_id ON pulseroute.ambulance_units (region_id);")
    op.execute(
        """
CREATE TABLE pulseroute.consent_records (
	user_id UUID NOT NULL, 
	purpose TEXT NOT NULL, 
	scope TEXT[] NOT NULL, 
	language VARCHAR(16) DEFAULT 'en' NOT NULL, 
	policy_version VARCHAR(32) NOT NULL, 
	event_type VARCHAR(16) NOT NULL, 
	channel VARCHAR(32), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	CONSTRAINT pk_consent_records PRIMARY KEY (id), 
	CONSTRAINT ck_consent_records_valid_consent_event_type CHECK (event_type IN ('granted', 'withdrawn')), 
	CONSTRAINT fk_consent_records_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_consent_records_user_purpose_time ON pulseroute.consent_records (user_id, purpose, created_at);")
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_consent_records_legacy_id ON pulseroute.consent_records (legacy_id);")
    op.execute(
        """
CREATE TABLE pulseroute.notifications (
	recipient_user_id UUID, 
	recipient_role VARCHAR(32) NOT NULL, 
	hospital_id UUID, 
	channel VARCHAR(24) DEFAULT 'in_app' NOT NULL, 
	title TEXT NOT NULL, 
	message TEXT NOT NULL, 
	severity VARCHAR(16) DEFAULT 'info' NOT NULL, 
	is_read BOOLEAN DEFAULT 'false' NOT NULL, 
	read_at TIMESTAMP WITH TIME ZONE, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	CONSTRAINT pk_notifications PRIMARY KEY (id), 
	CONSTRAINT ck_notifications_valid_channel CHECK (channel IN ('in_app', 'web_push', 'sms', 'whatsapp', 'sms_sim', 'whatsapp_sim')), 
	CONSTRAINT fk_notifications_recipient_user_id_users FOREIGN KEY(recipient_user_id) REFERENCES pulseroute.users (id) ON DELETE SET NULL, 
	CONSTRAINT fk_notifications_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_notifications_hospital_role_time ON pulseroute.notifications (hospital_id, recipient_role, created_at);")
    op.execute("CREATE INDEX ix_notifications_recipient_read_time ON pulseroute.notifications (recipient_user_id, is_read, created_at);")
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_notifications_legacy_id ON pulseroute.notifications (legacy_id);")
    op.execute(
        """
CREATE TABLE pulseroute.audit_logs (
	event_id VARCHAR(128) NOT NULL, 
	occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	event_type VARCHAR(64) NOT NULL, 
	action VARCHAR(64) NOT NULL, 
	outcome VARCHAR(32) NOT NULL, 
	actor_user_id UUID, 
	actor_role VARCHAR(32), 
	subject_user_id UUID, 
	resource_type VARCHAR(64), 
	resource_id VARCHAR(128), 
	ip_address INET, 
	metadata_sanitized JSONB DEFAULT '{}' NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_audit_logs PRIMARY KEY (id), 
	CONSTRAINT uq_audit_logs_event_id UNIQUE (event_id), 
	CONSTRAINT fk_audit_logs_actor_user_id_users FOREIGN KEY(actor_user_id) REFERENCES pulseroute.users (id) ON DELETE SET NULL, 
	CONSTRAINT fk_audit_logs_subject_user_id_users FOREIGN KEY(subject_user_id) REFERENCES pulseroute.users (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX ix_audit_logs_actor_time ON pulseroute.audit_logs (actor_user_id, occurred_at);")
    op.execute("CREATE INDEX ix_audit_logs_occurred_at ON pulseroute.audit_logs (occurred_at);")
    op.execute("CREATE INDEX ix_audit_logs_subject_time ON pulseroute.audit_logs (subject_user_id, occurred_at);")
    op.execute(
        """
CREATE TABLE pulseroute.integration_connections (
	region_id UUID, 
	hospital_id UUID, 
	provider_type VARCHAR(32) NOT NULL, 
	provider_name TEXT NOT NULL, 
	environment VARCHAR(16) DEFAULT 'sandbox' NOT NULL, 
	secret_ref TEXT NOT NULL, 
	status VARCHAR(16) DEFAULT 'inactive' NOT NULL, 
	last_sync_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_integration_connections PRIMARY KEY (id), 
	CONSTRAINT ck_integration_connections_valid_provider_type CHECK (provider_type IN ('hmis_fhir', 'ems_dispatch', 'abdm_abha', 'routing_traffic', 'sms_dlt', 'whatsapp', 'video_webrtc', 'insurance_nhcx', 'pharmacy', 'laboratory', 'blood_bank')), 
	CONSTRAINT ck_integration_connections_valid_environment CHECK (environment IN ('sandbox', 'production')), 
	CONSTRAINT ck_integration_connections_valid_status CHECK (status IN ('inactive', 'testing', 'active', 'error')), 
	CONSTRAINT fk_integration_connections_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_integration_connections_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT
);
        """
    )
    op.execute(
        """
CREATE TABLE pulseroute.appointments (
	consultation_id UUID, 
	slot_id UUID, 
	patient_id UUID NOT NULL, 
	staff_id UUID NOT NULL, 
	hospital_id UUID NOT NULL, 
	scheduled_at TIMESTAMP WITH TIME ZONE, 
	display_time_legacy TEXT, 
	mode VARCHAR(32) DEFAULT 'in_person' NOT NULL, 
	status VARCHAR(32) DEFAULT 'requested' NOT NULL, 
	cancellation_reason TEXT, 
	cancelled_by UUID, 
	rescheduled_from_id UUID, 
	notes TEXT, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_appointments PRIMARY KEY (id), 
	CONSTRAINT ck_appointments_valid_mode CHECK (mode IN ('in_person', 'video', 'legacy_follow_up')), 
	CONSTRAINT ck_appointments_valid_status CHECK (status IN ('hold_pending', 'requested', 'confirmed', 'rescheduled', 'cancelled', 'no_show', 'completed', 'scheduled_demo')), 
	CONSTRAINT fk_appointments_consultation_id_consultations FOREIGN KEY(consultation_id) REFERENCES pulseroute.consultations (id) ON DELETE SET NULL, 
	CONSTRAINT fk_appointments_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_appointments_staff_id_staff_profiles FOREIGN KEY(staff_id) REFERENCES pulseroute.staff_profiles (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_appointments_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_appointments_cancelled_by_users FOREIGN KEY(cancelled_by) REFERENCES pulseroute.users (id) ON DELETE SET NULL, 
	CONSTRAINT fk_appointments_rescheduled_from_id_appointments FOREIGN KEY(rescheduled_from_id) REFERENCES pulseroute.appointments (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_appointments_hospital_id ON pulseroute.appointments (hospital_id);")
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_appointments_legacy_id ON pulseroute.appointments (legacy_id);")
    op.execute("CREATE INDEX ix_pulseroute_appointments_patient_id ON pulseroute.appointments (patient_id);")
    op.execute("CREATE INDEX ix_pulseroute_appointments_slot_id ON pulseroute.appointments (slot_id);")
    op.execute("CREATE INDEX ix_pulseroute_appointments_staff_id ON pulseroute.appointments (staff_id);")
    op.execute("CREATE UNIQUE INDEX uq_appointments_active_slot ON pulseroute.appointments (slot_id) WHERE slot_id IS NOT NULL AND status NOT IN ('cancelled', 'no_show');")
    op.execute("CREATE UNIQUE INDEX uq_appointments_patient_idempotency ON pulseroute.appointments (patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.emergency_status_events (
	emergency_request_id UUID NOT NULL, 
	from_status VARCHAR(32), 
	to_status VARCHAR(32) NOT NULL, 
	actor_id UUID, 
	reason TEXT, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_emergency_status_events PRIMARY KEY (id), 
	CONSTRAINT ck_emergency_status_events_valid_to_status CHECK (to_status IN ('draft_local', 'submitted', 'pending_hospital', 'accepted', 'rejected', 'cancelled', 'completed')), 
	CONSTRAINT ck_emergency_status_events_valid_from_status CHECK (from_status IS NULL OR from_status IN ('draft_local', 'submitted', 'pending_hospital', 'accepted', 'rejected', 'cancelled', 'completed')), 
	CONSTRAINT fk_emergency_status_events_emergency_request_id_emergen_1277 FOREIGN KEY(emergency_request_id) REFERENCES pulseroute.emergency_requests (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_emergency_status_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES pulseroute.users (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX ix_emergency_status_events_req_created ON pulseroute.emergency_status_events (emergency_request_id, created_at);")
    op.execute(
        """
CREATE TABLE pulseroute.emergency_route_estimates (
	emergency_request_id UUID, 
	hospital_id UUID NOT NULL, 
	origin_location geography(POINT,4326) NOT NULL, 
	route_path geography(LINESTRING,4326), 
	route_type VARCHAR(24) DEFAULT 'fastest' NOT NULL, 
	provider VARCHAR(64) NOT NULL, 
	traffic_aware BOOLEAN DEFAULT 'false' NOT NULL, 
	distance_meters INTEGER NOT NULL, 
	duration_seconds INTEGER NOT NULL, 
	computed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_emergency_route_estimates PRIMARY KEY (id), 
	CONSTRAINT ck_emergency_route_estimates_valid_route_type CHECK (route_type IN ('fastest', 'shortest', 'fallback_simulated')), 
	CONSTRAINT ck_emergency_route_estimates_valid_distance_meters CHECK (distance_meters >= 0), 
	CONSTRAINT ck_emergency_route_estimates_valid_duration_seconds CHECK (duration_seconds >= 0), 
	CONSTRAINT fk_emergency_route_estimates_emergency_request_id_emerg_543a FOREIGN KEY(emergency_request_id) REFERENCES pulseroute.emergency_requests (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_emergency_route_estimates_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX idx_emergency_route_estimates_origin_location ON pulseroute.emergency_route_estimates USING gist (origin_location);")
    op.execute("CREATE INDEX idx_emergency_route_estimates_route_path ON pulseroute.emergency_route_estimates USING gist (route_path);")
    op.execute("CREATE INDEX ix_pulseroute_emergency_route_estimates_emergency_request_id ON pulseroute.emergency_route_estimates (emergency_request_id);")
    op.execute("CREATE INDEX ix_pulseroute_emergency_route_estimates_hospital_id ON pulseroute.emergency_route_estimates (hospital_id);")
    op.execute(
        """
CREATE TABLE pulseroute.ambulance_dispatches (
	emergency_request_id UUID, 
	ambulance_unit_id UUID, 
	operator_id UUID, 
	patient_id UUID NOT NULL, 
	destination_hospital_id UUID NOT NULL, 
	pickup_label TEXT NOT NULL, 
	pickup_location geography(POINT,4326) NOT NULL, 
	destination_location geography(POINT,4326), 
	status VARCHAR(32) DEFAULT 'request_submitted' NOT NULL, 
	eta_mins SMALLINT, 
	driver_name_snapshot TEXT, 
	driver_phone_enc BYTEA, 
	paramedic_name_snapshot TEXT, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_ambulance_dispatches PRIMARY KEY (id), 
	CONSTRAINT ck_ambulance_dispatches_valid_dispatch_status CHECK (status IN ('request_submitted', 'awaiting_confirmation', 'assigned', 'en_route', 'picked_up', 'arrived', 'cancelled')), 
	CONSTRAINT ck_ambulance_dispatches_valid_eta_mins CHECK (eta_mins IS NULL OR eta_mins >= 0), 
	CONSTRAINT fk_ambulance_dispatches_emergency_request_id_emergency_requests FOREIGN KEY(emergency_request_id) REFERENCES pulseroute.emergency_requests (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_ambulance_dispatches_ambulance_unit_id_ambulance_units FOREIGN KEY(ambulance_unit_id) REFERENCES pulseroute.ambulance_units (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_ambulance_dispatches_operator_id_ambulance_operators FOREIGN KEY(operator_id) REFERENCES pulseroute.ambulance_operators (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_ambulance_dispatches_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_ambulance_dispatches_destination_hospital_id_hospitals FOREIGN KEY(destination_hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX idx_ambulance_dispatches_destination_location ON pulseroute.ambulance_dispatches USING gist (destination_location);")
    op.execute("CREATE INDEX idx_ambulance_dispatches_pickup_location ON pulseroute.ambulance_dispatches USING gist (pickup_location);")
    op.execute("CREATE INDEX ix_pulseroute_ambulance_dispatches_destination_hospital_id ON pulseroute.ambulance_dispatches (destination_hospital_id);")
    op.execute("CREATE INDEX ix_pulseroute_ambulance_dispatches_emergency_request_id ON pulseroute.ambulance_dispatches (emergency_request_id);")
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_ambulance_dispatches_legacy_id ON pulseroute.ambulance_dispatches (legacy_id);")
    op.execute("CREATE INDEX ix_pulseroute_ambulance_dispatches_operator_id ON pulseroute.ambulance_dispatches (operator_id);")
    op.execute("CREATE INDEX ix_pulseroute_ambulance_dispatches_patient_id ON pulseroute.ambulance_dispatches (patient_id);")
    op.execute(
        """
CREATE TABLE pulseroute.prescriptions (
	patient_id UUID NOT NULL, 
	staff_id UUID, 
	hospital_id UUID, 
	appointment_id UUID, 
	doctor_name_snapshot TEXT NOT NULL, 
	hospital_name_snapshot TEXT NOT NULL, 
	issued_date DATE NOT NULL, 
	summary TEXT, 
	digital_signature_ref TEXT, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	CONSTRAINT pk_prescriptions PRIMARY KEY (id), 
	CONSTRAINT fk_prescriptions_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_prescriptions_staff_id_staff_profiles FOREIGN KEY(staff_id) REFERENCES pulseroute.staff_profiles (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_prescriptions_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_prescriptions_appointment_id_appointments FOREIGN KEY(appointment_id) REFERENCES pulseroute.appointments (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_prescriptions_legacy_id ON pulseroute.prescriptions (legacy_id);")
    op.execute("CREATE INDEX ix_pulseroute_prescriptions_patient_id ON pulseroute.prescriptions (patient_id);")
    op.execute(
        """
CREATE TABLE pulseroute.ambulance_location_pings (
	dispatch_id UUID, 
	scheduled_booking_id UUID, 
	location geography(POINT,4326) NOT NULL, 
	speed_kmh NUMERIC(5, 2), 
	heading_deg SMALLINT, 
	data_source TEXT DEFAULT 'simulated' NOT NULL, 
	recorded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_ambulance_location_pings PRIMARY KEY (id), 
	CONSTRAINT ck_ambulance_location_pings_exactly_one_trip_ref CHECK ((dispatch_id IS NOT NULL) <> (scheduled_booking_id IS NOT NULL)), 
	CONSTRAINT ck_ambulance_location_pings_valid_heading_deg CHECK (heading_deg IS NULL OR (heading_deg BETWEEN 0 AND 360)), 
	CONSTRAINT ck_ambulance_location_pings_valid_data_source CHECK (data_source IN ('live_hmis', 'verified_manual', 'partner_api', 'test', 'simulated')), 
	CONSTRAINT fk_ambulance_location_pings_dispatch_id_ambulance_dispatches FOREIGN KEY(dispatch_id) REFERENCES pulseroute.ambulance_dispatches (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX idx_ambulance_location_pings_location ON pulseroute.ambulance_location_pings USING gist (location);")
    op.execute("CREATE INDEX ix_amb_pings_dispatch_time ON pulseroute.ambulance_location_pings (dispatch_id, recorded_at);")
    op.execute("CREATE INDEX ix_pulseroute_ambulance_location_pings_scheduled_booking_id ON pulseroute.ambulance_location_pings (scheduled_booking_id);")
    op.execute(
        """
CREATE TABLE pulseroute.prescription_items (
	prescription_id UUID NOT NULL, 
	medicine_name TEXT NOT NULL, 
	dosage_instruction TEXT NOT NULL, 
	duration_text TEXT NOT NULL, 
	sort_order SMALLINT DEFAULT '0' NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_prescription_items PRIMARY KEY (id), 
	CONSTRAINT fk_prescription_items_prescription_id_prescriptions FOREIGN KEY(prescription_id) REFERENCES pulseroute.prescriptions (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_prescription_items_prescription_id ON pulseroute.prescription_items (prescription_id);")


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    _assert_tables_empty(('prescription_items', 'ambulance_location_pings', 'prescriptions', 'ambulance_dispatches', 'emergency_route_estimates', 'emergency_status_events', 'appointments', 'integration_connections', 'audit_logs', 'notifications', 'consent_records', 'ambulance_units', 'emergency_requests', 'medical_documents', 'consultations',))

    op.execute("DROP TABLE IF EXISTS pulseroute.prescription_items RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.ambulance_location_pings RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.prescriptions RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.ambulance_dispatches RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.emergency_route_estimates RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.emergency_status_events RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.appointments RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.integration_connections RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.audit_logs RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.notifications RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.consent_records RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.ambulance_units RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.emergency_requests RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.medical_documents RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.consultations RESTRICT")
