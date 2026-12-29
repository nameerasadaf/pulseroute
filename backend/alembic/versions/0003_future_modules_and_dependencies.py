"""Future-module schema foundations (24 tables) and deferred cross-revision FKs (2)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0003"
down_revision = '0002'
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
CREATE TABLE pulseroute.user_preferences (
	user_id UUID NOT NULL, 
	preferred_language VARCHAR(16) DEFAULT 'en' NOT NULL, 
	font_scale NUMERIC(3, 2) DEFAULT '1.00' NOT NULL, 
	high_contrast BOOLEAN DEFAULT 'false' NOT NULL, 
	reduced_motion BOOLEAN DEFAULT 'false' NOT NULL, 
	voice_input_opt_in BOOLEAN DEFAULT 'false' NOT NULL, 
	quiet_hours_start TIME WITHOUT TIME ZONE, 
	quiet_hours_end TIME WITHOUT TIME ZONE, 
	bypass_quiet_hours_emergency BOOLEAN DEFAULT 'true' NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_user_preferences PRIMARY KEY (user_id), 
	CONSTRAINT ck_user_preferences_valid_preferred_language CHECK (preferred_language IN ('en', 'te', 'hi', 'ur')), 
	CONSTRAINT ck_user_preferences_valid_font_scale CHECK (font_scale BETWEEN 0.90 AND 1.50), 
	CONSTRAINT fk_user_preferences_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE CASCADE
);
        """
    )
    op.execute(
        """
CREATE TABLE pulseroute.external_identity_links (
	patient_id UUID NOT NULL, 
	provider VARCHAR(32) NOT NULL, 
	external_id_enc BYTEA NOT NULL, 
	external_id_bidx TEXT NOT NULL, 
	verification_status VARCHAR(24) DEFAULT 'unverified' NOT NULL, 
	verified_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	CONSTRAINT pk_external_identity_links PRIMARY KEY (id), 
	CONSTRAINT ck_external_identity_links_valid_provider CHECK (provider IN ('abdm_abha')), 
	CONSTRAINT ck_external_identity_links_valid_verification_status CHECK (verification_status IN ('unverified', 'sandbox', 'verified')), 
	CONSTRAINT fk_external_identity_links_patient_id_patient_profiles FOREIGN KEY(patient_id) REFERENCES pulseroute.patient_profiles (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_external_identity_links_external_id_bidx UNIQUE (external_id_bidx)
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_external_identity_links_patient_id ON pulseroute.external_identity_links (patient_id);")
    op.execute(
        """
CREATE TABLE pulseroute.doctor_schedules (
	staff_id UUID NOT NULL, 
	hospital_id UUID NOT NULL, 
	day_of_week SMALLINT NOT NULL, 
	start_time TIME WITHOUT TIME ZONE NOT NULL, 
	end_time TIME WITHOUT TIME ZONE NOT NULL, 
	slot_duration_mins SMALLINT DEFAULT '20' NOT NULL, 
	timezone VARCHAR(64) DEFAULT 'Asia/Kolkata' NOT NULL, 
	consultation_mode VARCHAR(24) NOT NULL, 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_doctor_schedules PRIMARY KEY (id), 
	CONSTRAINT ck_doctor_schedules_valid_day_of_week CHECK (day_of_week BETWEEN 0 AND 6), 
	CONSTRAINT ck_doctor_schedules_valid_time_window CHECK (end_time > start_time), 
	CONSTRAINT ck_doctor_schedules_valid_slot_duration CHECK (slot_duration_mins BETWEEN 10 AND 120), 
	CONSTRAINT ck_doctor_schedules_valid_consultation_mode CHECK (consultation_mode IN ('in_person', 'video', 'both')), 
	CONSTRAINT fk_doctor_schedules_staff_id_staff_profiles FOREIGN KEY(staff_id) REFERENCES pulseroute.staff_profiles (id) ON DELETE CASCADE, 
	CONSTRAINT fk_doctor_schedules_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_doctor_schedules_staff_hospital ON pulseroute.doctor_schedules (staff_id, hospital_id);")
    op.execute(
        """
CREATE TABLE pulseroute.video_sessions (
	appointment_id UUID NOT NULL, 
	provider VARCHAR(64) NOT NULL, 
	room_ref TEXT NOT NULL, 
	telemedicine_consent_id UUID, 
	status VARCHAR(24) DEFAULT 'planned' NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE, 
	ended_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	CONSTRAINT pk_video_sessions PRIMARY KEY (id), 
	CONSTRAINT ck_video_sessions_valid_status CHECK (status IN ('planned', 'ready', 'active', 'ended', 'failed')), 
	CONSTRAINT ck_video_sessions_valid_session_period CHECK (ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at), 
	CONSTRAINT uq_video_sessions_appointment_id UNIQUE (appointment_id), 
	CONSTRAINT fk_video_sessions_appointment_id_appointments FOREIGN KEY(appointment_id) REFERENCES pulseroute.appointments (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_video_sessions_room_ref UNIQUE (room_ref), 
	CONSTRAINT fk_video_sessions_telemedicine_consent_id_consent_records FOREIGN KEY(telemedicine_consent_id) REFERENCES pulseroute.consent_records (id) ON DELETE RESTRICT
);
        """
    )
    op.execute(
        """
CREATE TABLE pulseroute.feedback_entries (
	user_id UUID NOT NULL, 
	target_type VARCHAR(32) NOT NULL, 
	target_id UUID NOT NULL, 
	rating SMALLINT NOT NULL, 
	comment TEXT, 
	is_safety_flag BOOLEAN DEFAULT 'false' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_feedback_entries PRIMARY KEY (id), 
	CONSTRAINT ck_feedback_entries_valid_target_type CHECK (target_type IN ('emergency_request', 'hospital', 'appointment', 'ambulance_dispatch', 'scheduled_ambulance')), 
	CONSTRAINT ck_feedback_entries_valid_rating CHECK (rating BETWEEN 1 AND 5), 
	CONSTRAINT fk_feedback_entries_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_feedback_entries_safety_flag ON pulseroute.feedback_entries (is_safety_flag, created_at);")
    op.execute("CREATE INDEX ix_feedback_entries_target ON pulseroute.feedback_entries (target_type, target_id);")
    op.execute("CREATE INDEX ix_pulseroute_feedback_entries_user_id ON pulseroute.feedback_entries (user_id);")
    op.execute(
        """
CREATE TABLE pulseroute.ambulance_tariff_rules (
	operator_id UUID NOT NULL, 
	region_id UUID NOT NULL, 
	vehicle_tier VARCHAR(32) NOT NULL, 
	base_fare_inr NUMERIC(12, 2) NOT NULL, 
	per_km_inr NUMERIC(12, 2) NOT NULL, 
	wait_per_15m_inr NUMERIC(12, 2) DEFAULT '0.00' NOT NULL, 
	equipment_addon_json JSONB DEFAULT '{}' NOT NULL, 
	night_surcharge_pct NUMERIC(5, 2) DEFAULT '0.00' NOT NULL, 
	effective_from TIMESTAMP WITH TIME ZONE NOT NULL, 
	effective_to TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	CONSTRAINT pk_ambulance_tariff_rules PRIMARY KEY (id), 
	CONSTRAINT ck_ambulance_tariff_rules_valid_vehicle_tier CHECK (vehicle_tier IN ('bls', 'als', 'cardiac', 'neonatal', 'patient_transport', 'wheelchair')), 
	CONSTRAINT ck_ambulance_tariff_rules_non_negative_base_fare CHECK (base_fare_inr >= 0), 
	CONSTRAINT ck_ambulance_tariff_rules_non_negative_per_km CHECK (per_km_inr >= 0), 
	CONSTRAINT ck_ambulance_tariff_rules_non_negative_wait_fare CHECK (wait_per_15m_inr >= 0), 
	CONSTRAINT ck_ambulance_tariff_rules_valid_night_surcharge CHECK (night_surcharge_pct >= 0 AND night_surcharge_pct <= 200), 
	CONSTRAINT ck_ambulance_tariff_rules_valid_effective_period CHECK (effective_to IS NULL OR effective_to > effective_from), 
	CONSTRAINT fk_ambulance_tariff_rules_operator_id_ambulance_operators FOREIGN KEY(operator_id) REFERENCES pulseroute.ambulance_operators (id) ON DELETE CASCADE, 
	CONSTRAINT fk_ambulance_tariff_rules_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_ambulance_tariff_lookup ON pulseroute.ambulance_tariff_rules (operator_id, region_id, vehicle_tier);")
    op.execute(
        """
CREATE TABLE pulseroute.scheduled_ambulance_bookings (
	display_code VARCHAR(64) NOT NULL, 
	region_id UUID NOT NULL, 
	patient_id UUID NOT NULL, 
	operator_id UUID, 
	assigned_unit_id UUID, 
	pickup_label TEXT NOT NULL, 
	pickup_location geography(POINT,4326) NOT NULL, 
	destination_label TEXT NOT NULL, 
	destination_hospital_id UUID, 
	destination_location geography(POINT,4326) NOT NULL, 
	scheduled_pickup_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	window_end_at TIMESTAMP WITH TIME ZONE, 
	recurrence_rule TEXT, 
	vehicle_tier VARCHAR(32) NOT NULL, 
	required_equipment TEXT[] DEFAULT '{}' NOT NULL, 
	attendant_required BOOLEAN DEFAULT 'false' NOT NULL, 
	estimated_fare_inr NUMERIC(12, 2), 
	fare_breakdown_json JSONB, 
	status VARCHAR(32) DEFAULT 'draft' NOT NULL, 
	cancellation_reason TEXT, 
	rescheduled_from_id UUID, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	id UUID NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_scheduled_ambulance_bookings PRIMARY KEY (id), 
	CONSTRAINT ck_scheduled_ambulance_bookings_valid_vehicle_tier CHECK (vehicle_tier IN ('bls', 'als', 'cardiac', 'neonatal', 'patient_transport', 'wheelchair')), 
	CONSTRAINT ck_scheduled_ambulance_bookings_non_negative_estimated_fare CHECK (estimated_fare_inr IS NULL OR estimated_fare_inr >= 0), 
	CONSTRAINT ck_scheduled_ambulance_bookings_valid_pickup_window CHECK (window_end_at IS NULL OR window_end_at > scheduled_pickup_at), 
	CONSTRAINT ck_scheduled_ambulance_bookings_valid_status CHECK (status IN ('draft', 'estimated', 'requested', 'provider_confirmed', 'rejected', 'rescheduled', 'cancelled', 'en_route_pickup', 'arrived_pickup', 'in_transit', 'completed')), 
	CONSTRAINT uq_scheduled_ambulance_bookings_display_code UNIQUE (display_code), 
	CONSTRAINT fk_scheduled_ambulance_bookings_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_scheduled_ambulance_bookings_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_scheduled_ambulance_bookings_operator_id_ambulance_operators FOREIGN KEY(operator_id) REFERENCES pulseroute.ambulance_operators (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_scheduled_ambulance_bookings_assigned_unit_id_ambula_1ac3 FOREIGN KEY(assigned_unit_id) REFERENCES pulseroute.ambulance_units (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_scheduled_ambulance_bookings_destination_hospital_id_aa38 FOREIGN KEY(destination_hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_scheduled_ambulance_bookings_rescheduled_from_id_sch_a4e6 FOREIGN KEY(rescheduled_from_id) REFERENCES pulseroute.scheduled_ambulance_bookings (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX idx_scheduled_ambulance_bookings_destination_location ON pulseroute.scheduled_ambulance_bookings USING gist (destination_location);")
    op.execute("CREATE INDEX idx_scheduled_ambulance_bookings_pickup_location ON pulseroute.scheduled_ambulance_bookings USING gist (pickup_location);")
    op.execute("CREATE INDEX ix_pulseroute_scheduled_ambulance_bookings_operator_id ON pulseroute.scheduled_ambulance_bookings (operator_id);")
    op.execute("CREATE INDEX ix_pulseroute_scheduled_ambulance_bookings_patient_id ON pulseroute.scheduled_ambulance_bookings (patient_id);")
    op.execute("CREATE INDEX ix_scheduled_ambulance_pickup_status ON pulseroute.scheduled_ambulance_bookings (scheduled_pickup_at, status);")
    op.execute("CREATE UNIQUE INDEX uq_scheduled_ambulance_patient_idempotency ON pulseroute.scheduled_ambulance_bookings (patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.family_circles (
	owner_patient_id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_family_circles PRIMARY KEY (id), 
	CONSTRAINT uq_family_circles_owner_patient_id UNIQUE (owner_patient_id), 
	CONSTRAINT fk_family_circles_owner_patient_id_users FOREIGN KEY(owner_patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT
);
        """
    )
    op.execute(
        """
CREATE TABLE pulseroute.whatsapp_bindings (
	user_id UUID NOT NULL, 
	phone_enc BYTEA NOT NULL, 
	phone_bidx TEXT NOT NULL, 
	opt_in_status VARCHAR(24) DEFAULT 'not_connected' NOT NULL, 
	category_prefs_json JSONB DEFAULT '{}' NOT NULL, 
	consent_record_id UUID, 
	opted_in_at TIMESTAMP WITH TIME ZONE, 
	stopped_at TIMESTAMP WITH TIME ZONE, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_whatsapp_bindings PRIMARY KEY (id), 
	CONSTRAINT ck_whatsapp_bindings_valid_opt_in_status CHECK (opt_in_status IN ('not_connected', 'pending_otp', 'opted_in', 'stopped')), 
	CONSTRAINT uq_whatsapp_bindings_user_id UNIQUE (user_id), 
	CONSTRAINT fk_whatsapp_bindings_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_whatsapp_bindings_phone_bidx UNIQUE (phone_bidx), 
	CONSTRAINT fk_whatsapp_bindings_consent_record_id_consent_records FOREIGN KEY(consent_record_id) REFERENCES pulseroute.consent_records (id) ON DELETE RESTRICT
);
        """
    )
    op.execute(
        """
CREATE TABLE pulseroute.notification_deliveries (
	notification_id UUID NOT NULL, 
	channel VARCHAR(24) NOT NULL, 
	template_id VARCHAR(128), 
	action_token_hash TEXT, 
	action_token_expires_at TIMESTAMP WITH TIME ZONE, 
	provider_message_id VARCHAR(128), 
	delivery_status VARCHAR(24) DEFAULT 'queued' NOT NULL, 
	attempt_count SMALLINT DEFAULT '0' NOT NULL, 
	next_retry_at TIMESTAMP WITH TIME ZONE, 
	error_code VARCHAR(64), 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_notification_deliveries PRIMARY KEY (id), 
	CONSTRAINT ck_notification_deliveries_valid_channel CHECK (channel IN ('in_app', 'web_push', 'sms', 'whatsapp', 'sms_sim', 'whatsapp_sim')), 
	CONSTRAINT ck_notification_deliveries_valid_delivery_status CHECK (delivery_status IN ('queued', 'sent', 'delivered', 'read', 'failed', 'simulated')), 
	CONSTRAINT ck_notification_deliveries_non_negative_attempts CHECK (attempt_count >= 0), 
	CONSTRAINT fk_notification_deliveries_notification_id_notifications FOREIGN KEY(notification_id) REFERENCES pulseroute.notifications (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_notification_deliveries_action_token_hash UNIQUE (action_token_hash)
);
        """
    )
    op.execute("CREATE INDEX ix_notification_deliveries_notification_id ON pulseroute.notification_deliveries (notification_id);")
    op.execute("CREATE INDEX ix_notification_deliveries_status_retry ON pulseroute.notification_deliveries (delivery_status, next_retry_at);")
    op.execute(
        """
CREATE TABLE pulseroute.pharmacy_orders (
	display_code VARCHAR(64) NOT NULL, 
	patient_id UUID NOT NULL, 
	pharmacy_id UUID NOT NULL, 
	prescription_id UUID, 
	consent_record_id UUID, 
	fulfillment_mode VARCHAR(16) NOT NULL, 
	estimated_total_inr NUMERIC(12, 2), 
	status VARCHAR(24) DEFAULT 'requested' NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	id UUID NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_pharmacy_orders PRIMARY KEY (id), 
	CONSTRAINT ck_pharmacy_orders_valid_fulfillment_mode CHECK (fulfillment_mode IN ('pickup', 'delivery')), 
	CONSTRAINT ck_pharmacy_orders_non_negative_estimated_total CHECK (estimated_total_inr IS NULL OR estimated_total_inr >= 0), 
	CONSTRAINT ck_pharmacy_orders_valid_status CHECK (status IN ('requested', 'quoted', 'confirmed', 'ready', 'dispatched', 'completed', 'cancelled')), 
	CONSTRAINT uq_pharmacy_orders_display_code UNIQUE (display_code), 
	CONSTRAINT fk_pharmacy_orders_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_pharmacy_orders_pharmacy_id_pharmacies FOREIGN KEY(pharmacy_id) REFERENCES pulseroute.pharmacies (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_pharmacy_orders_prescription_id_prescriptions FOREIGN KEY(prescription_id) REFERENCES pulseroute.prescriptions (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_pharmacy_orders_consent_record_id_consent_records FOREIGN KEY(consent_record_id) REFERENCES pulseroute.consent_records (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_pharmacy_orders_pharmacy_status ON pulseroute.pharmacy_orders (pharmacy_id, status);")
    op.execute("CREATE INDEX ix_pulseroute_pharmacy_orders_patient_id ON pulseroute.pharmacy_orders (patient_id);")
    op.execute("CREATE UNIQUE INDEX uq_pharmacy_orders_patient_idempotency ON pulseroute.pharmacy_orders (patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.lab_orders (
	display_code VARCHAR(64) NOT NULL, 
	patient_id UUID NOT NULL, 
	laboratory_id UUID NOT NULL, 
	ordered_by_staff_id UUID, 
	test_codes TEXT[] NOT NULL, 
	collection_mode VARCHAR(24) NOT NULL, 
	scheduled_at TIMESTAMP WITH TIME ZONE, 
	estimated_total_inr NUMERIC(12, 2), 
	status VARCHAR(24) DEFAULT 'requested' NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	id UUID NOT NULL, 
	idempotency_key VARCHAR(128), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_lab_orders PRIMARY KEY (id), 
	CONSTRAINT ck_lab_orders_valid_collection_mode CHECK (collection_mode IN ('walk_in', 'home_collection')), 
	CONSTRAINT ck_lab_orders_non_negative_estimated_total CHECK (estimated_total_inr IS NULL OR estimated_total_inr >= 0), 
	CONSTRAINT ck_lab_orders_valid_status CHECK (status IN ('requested', 'confirmed', 'sample_collected', 'processing', 'report_ready', 'cancelled')), 
	CONSTRAINT ck_lab_orders_non_empty_test_codes CHECK (cardinality(test_codes) >= 1), 
	CONSTRAINT uq_lab_orders_display_code UNIQUE (display_code), 
	CONSTRAINT fk_lab_orders_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_lab_orders_laboratory_id_laboratories FOREIGN KEY(laboratory_id) REFERENCES pulseroute.laboratories (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_lab_orders_ordered_by_staff_id_staff_profiles FOREIGN KEY(ordered_by_staff_id) REFERENCES pulseroute.staff_profiles (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_lab_orders_laboratory_status ON pulseroute.lab_orders (laboratory_id, status);")
    op.execute("CREATE INDEX ix_pulseroute_lab_orders_patient_id ON pulseroute.lab_orders (patient_id);")
    op.execute("CREATE UNIQUE INDEX uq_lab_orders_patient_idempotency ON pulseroute.lab_orders (patient_id, idempotency_key) WHERE idempotency_key IS NOT NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.scheme_packages (
	region_id UUID NOT NULL, 
	scheme_code VARCHAR(32) NOT NULL, 
	package_code VARCHAR(64) NOT NULL, 
	procedure_name TEXT NOT NULL, 
	indicative_limit_inr NUMERIC(12, 2), 
	source_reference TEXT, 
	data_source TEXT DEFAULT 'simulated' NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_scheme_packages PRIMARY KEY (id), 
	CONSTRAINT uq_scheme_package_code UNIQUE (scheme_code, package_code), 
	CONSTRAINT ck_scheme_packages_valid_scheme_code CHECK (scheme_code IN ('pmjay', 'aarogyasri', 'state_other')), 
	CONSTRAINT ck_scheme_packages_non_negative_indicative_limit CHECK (indicative_limit_inr IS NULL OR indicative_limit_inr >= 0), 
	CONSTRAINT ck_scheme_packages_valid_data_source CHECK (data_source IN ('live_hmis', 'verified_manual', 'partner_api', 'test', 'simulated')), 
	CONSTRAINT fk_scheme_packages_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_scheme_packages_region_scheme ON pulseroute.scheme_packages (region_id, scheme_code);")
    op.execute(
        """
CREATE TABLE pulseroute.insurance_policies (
	patient_id UUID NOT NULL, 
	payer_name TEXT NOT NULL, 
	policy_type VARCHAR(24) NOT NULL, 
	policy_number_enc BYTEA NOT NULL, 
	policy_number_last4 VARCHAR(8), 
	valid_until DATE, 
	verification_status VARCHAR(32) DEFAULT 'unverified' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_insurance_policies PRIMARY KEY (id), 
	CONSTRAINT ck_insurance_policies_valid_policy_type CHECK (policy_type IN ('private', 'employer', 'pmjay', 'aarogyasri')), 
	CONSTRAINT ck_insurance_policies_valid_verification_status CHECK (verification_status IN ('unverified', 'pending_review', 'verified', 'suspended')), 
	CONSTRAINT fk_insurance_policies_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_insurance_policies_patient_id ON pulseroute.insurance_policies (patient_id);")
    op.execute(
        """
CREATE TABLE pulseroute.cost_estimates (
	region_id UUID NOT NULL, 
	hospital_id UUID, 
	procedure_label TEXT NOT NULL, 
	min_estimate_inr NUMERIC(12, 2) NOT NULL, 
	max_estimate_inr NUMERIC(12, 2) NOT NULL, 
	breakdown_json JSONB DEFAULT '{}' NOT NULL, 
	disclaimer TEXT NOT NULL, 
	data_source TEXT DEFAULT 'simulated' NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_cost_estimates PRIMARY KEY (id), 
	CONSTRAINT ck_cost_estimates_non_negative_min_estimate CHECK (min_estimate_inr >= 0), 
	CONSTRAINT ck_cost_estimates_valid_estimate_range CHECK (max_estimate_inr >= min_estimate_inr), 
	CONSTRAINT ck_cost_estimates_valid_data_source CHECK (data_source IN ('live_hmis', 'verified_manual', 'partner_api', 'test', 'simulated')), 
	CONSTRAINT fk_cost_estimates_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_cost_estimates_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_cost_estimates_region_hospital ON pulseroute.cost_estimates (region_id, hospital_id);")
    op.execute(
        """
CREATE TABLE pulseroute.qr_tokens (
	patient_id UUID NOT NULL, 
	token_hash TEXT NOT NULL, 
	allowed_scope TEXT[] DEFAULT '{blood_group,allergies,emergency_contacts}' NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	last_scanned_at TIMESTAMP WITH TIME ZONE, 
	scan_count INTEGER DEFAULT '0' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_qr_tokens PRIMARY KEY (id), 
	CONSTRAINT ck_qr_tokens_valid_expiry_period CHECK (expires_at > created_at), 
	CONSTRAINT ck_qr_tokens_non_negative_scan_count CHECK (scan_count >= 0), 
	CONSTRAINT fk_qr_tokens_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_qr_tokens_token_hash UNIQUE (token_hash)
);
        """
    )
    op.execute("CREATE INDEX ix_qr_tokens_patient_expires ON pulseroute.qr_tokens (patient_id, expires_at);")
    op.execute(
        """
CREATE TABLE pulseroute.er_handover_packets (
	emergency_request_id UUID NOT NULL, 
	authored_by_user_id UUID, 
	sbar_json JSONB NOT NULL, 
	verified_verbally_by_staff BOOLEAN DEFAULT 'false' NOT NULL, 
	acknowledged_by_staff_id UUID, 
	acknowledged_at TIMESTAMP WITH TIME ZONE, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_er_handover_packets PRIMARY KEY (id), 
	CONSTRAINT fk_er_handover_packets_emergency_request_id_emergency_requests FOREIGN KEY(emergency_request_id) REFERENCES pulseroute.emergency_requests (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_er_handover_packets_authored_by_user_id_users FOREIGN KEY(authored_by_user_id) REFERENCES pulseroute.users (id) ON DELETE SET NULL, 
	CONSTRAINT fk_er_handover_packets_acknowledged_by_staff_id_staff_profiles FOREIGN KEY(acknowledged_by_staff_id) REFERENCES pulseroute.staff_profiles (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX ix_er_handover_packets_request ON pulseroute.er_handover_packets (emergency_request_id);")
    op.execute(
        """
CREATE TABLE pulseroute.offline_sync_events (
	user_id UUID NOT NULL, 
	client_device_id VARCHAR(128) NOT NULL, 
	idempotency_key VARCHAR(128) NOT NULL, 
	entity_type VARCHAR(64) NOT NULL, 
	entity_id UUID, 
	sync_status VARCHAR(16) DEFAULT 'queued' NOT NULL, 
	received_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_offline_sync_events PRIMARY KEY (id), 
	CONSTRAINT uq_offline_sync_user_idem UNIQUE (user_id, idempotency_key), 
	CONSTRAINT ck_offline_sync_events_valid_sync_status CHECK (sync_status IN ('queued', 'sent', 'confirmed', 'conflict', 'failed')), 
	CONSTRAINT fk_offline_sync_events_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_offline_sync_events_status_received ON pulseroute.offline_sync_events (sync_status, received_at);")
    op.execute(
        """
CREATE TABLE pulseroute.appointment_slots (
	schedule_id UUID, 
	staff_id UUID NOT NULL, 
	hospital_id UUID NOT NULL, 
	slot_start_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	slot_end_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	consultation_mode VARCHAR(24) NOT NULL, 
	slot_status VARCHAR(24) DEFAULT 'available' NOT NULL, 
	hold_expires_at TIMESTAMP WITH TIME ZONE, 
	held_by_user_id UUID, 
	version INTEGER DEFAULT '1' NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_appointment_slots PRIMARY KEY (id), 
	CONSTRAINT uq_slot_staff_start_mode UNIQUE (staff_id, slot_start_at, consultation_mode), 
	CONSTRAINT ck_appointment_slots_valid_slot_period CHECK (slot_end_at > slot_start_at), 
	CONSTRAINT ck_appointment_slots_valid_consultation_mode CHECK (consultation_mode IN ('in_person', 'video')), 
	CONSTRAINT ck_appointment_slots_valid_slot_status CHECK (slot_status IN ('available', 'hold_pending', 'booked', 'blocked')), 
	CONSTRAINT ck_appointment_slots_valid_version CHECK (version >= 1), 
	CONSTRAINT fk_appointment_slots_schedule_id_doctor_schedules FOREIGN KEY(schedule_id) REFERENCES pulseroute.doctor_schedules (id) ON DELETE SET NULL, 
	CONSTRAINT fk_appointment_slots_staff_id_staff_profiles FOREIGN KEY(staff_id) REFERENCES pulseroute.staff_profiles (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_appointment_slots_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_appointment_slots_held_by_user_id_users FOREIGN KEY(held_by_user_id) REFERENCES pulseroute.users (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX ix_appointment_slots_hospital_start ON pulseroute.appointment_slots (hospital_id, slot_start_at);")
    op.execute("CREATE INDEX ix_appointment_slots_status_start ON pulseroute.appointment_slots (slot_status, slot_start_at);")
    op.execute(
        """
CREATE TABLE pulseroute.discharge_plans (
	patient_id UUID NOT NULL, 
	hospital_id UUID NOT NULL, 
	emergency_request_id UUID, 
	scheduled_ambulance_id UUID, 
	followup_appointment_id UUID, 
	checklist_json JSONB DEFAULT '[]' NOT NULL, 
	milestones_json JSONB DEFAULT '[]' NOT NULL, 
	status VARCHAR(24) DEFAULT 'draft' NOT NULL, 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_discharge_plans PRIMARY KEY (id), 
	CONSTRAINT ck_discharge_plans_valid_status CHECK (status IN ('draft', 'active', 'completed')), 
	CONSTRAINT fk_discharge_plans_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_discharge_plans_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_discharge_plans_emergency_request_id_emergency_requests FOREIGN KEY(emergency_request_id) REFERENCES pulseroute.emergency_requests (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_discharge_plans_scheduled_ambulance_id_scheduled_amb_9a5f FOREIGN KEY(scheduled_ambulance_id) REFERENCES pulseroute.scheduled_ambulance_bookings (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_discharge_plans_followup_appointment_id_appointments FOREIGN KEY(followup_appointment_id) REFERENCES pulseroute.appointments (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_discharge_plans_patient_status ON pulseroute.discharge_plans (patient_id, status);")
    op.execute(
        """
CREATE TABLE pulseroute.family_memberships (
	circle_id UUID NOT NULL, 
	member_user_id UUID, 
	invited_contact_bidx TEXT NOT NULL, 
	relationship TEXT NOT NULL, 
	invite_token_hash TEXT, 
	invite_expires_at TIMESTAMP WITH TIME ZONE, 
	status VARCHAR(16) DEFAULT 'invited' NOT NULL, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_family_memberships PRIMARY KEY (id), 
	CONSTRAINT ck_family_memberships_valid_status CHECK (status IN ('invited', 'active', 'revoked')), 
	CONSTRAINT ck_family_memberships_valid_invite_expiry CHECK (invite_expires_at IS NULL OR invite_expires_at > created_at), 
	CONSTRAINT fk_family_memberships_circle_id_family_circles FOREIGN KEY(circle_id) REFERENCES pulseroute.family_circles (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_family_memberships_member_user_id_users FOREIGN KEY(member_user_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_family_memberships_invite_token_hash UNIQUE (invite_token_hash)
);
        """
    )
    op.execute("CREATE INDEX ix_family_memberships_circle_status ON pulseroute.family_memberships (circle_id, status);")
    op.execute("CREATE INDEX ix_family_memberships_member_user ON pulseroute.family_memberships (member_user_id);")
    op.execute(
        """
CREATE TABLE pulseroute.lab_reports (
	lab_order_id UUID NOT NULL, 
	patient_id UUID NOT NULL, 
	object_storage_key TEXT, 
	sha256_checksum VARCHAR(64), 
	has_abnormal_flag BOOLEAN DEFAULT 'false' NOT NULL, 
	verified_by_lab BOOLEAN DEFAULT 'false' NOT NULL, 
	issued_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	CONSTRAINT pk_lab_reports PRIMARY KEY (id), 
	CONSTRAINT fk_lab_reports_lab_order_id_lab_orders FOREIGN KEY(lab_order_id) REFERENCES pulseroute.lab_orders (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_lab_reports_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_lab_reports_object_storage_key UNIQUE (object_storage_key)
);
        """
    )
    op.execute("CREATE INDEX ix_lab_reports_patient_issued ON pulseroute.lab_reports (patient_id, issued_at);")
    op.execute("CREATE INDEX ix_pulseroute_lab_reports_lab_order_id ON pulseroute.lab_reports (lab_order_id);")
    op.execute(
        """
CREATE TABLE pulseroute.preauth_requests (
	patient_id UUID NOT NULL, 
	policy_id UUID NOT NULL, 
	hospital_id UUID NOT NULL, 
	appointment_id UUID, 
	requested_amount_inr NUMERIC(12, 2), 
	status VARCHAR(24) DEFAULT 'draft' NOT NULL, 
	payer_ref VARCHAR(128), 
	id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_preauth_requests PRIMARY KEY (id), 
	CONSTRAINT ck_preauth_requests_non_negative_requested_amount CHECK (requested_amount_inr IS NULL OR requested_amount_inr >= 0), 
	CONSTRAINT ck_preauth_requests_valid_status CHECK (status IN ('draft', 'submitted', 'query_raised', 'approved', 'rejected', 'cancelled')), 
	CONSTRAINT fk_preauth_requests_patient_id_users FOREIGN KEY(patient_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_preauth_requests_policy_id_insurance_policies FOREIGN KEY(policy_id) REFERENCES pulseroute.insurance_policies (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_preauth_requests_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_preauth_requests_appointment_id_appointments FOREIGN KEY(appointment_id) REFERENCES pulseroute.appointments (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_preauth_requests_hospital_status ON pulseroute.preauth_requests (hospital_id, status);")
    op.execute("CREATE INDEX ix_preauth_requests_patient_status ON pulseroute.preauth_requests (patient_id, status);")
    op.execute(
        """
CREATE TABLE pulseroute.family_permissions (
	membership_id UUID NOT NULL, 
	permission_category VARCHAR(32) NOT NULL, 
	granted BOOLEAN DEFAULT 'false' NOT NULL, 
	granted_at TIMESTAMP WITH TIME ZONE, 
	expires_at TIMESTAMP WITH TIME ZONE, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	CONSTRAINT pk_family_permissions PRIMARY KEY (id), 
	CONSTRAINT uq_family_perm_member_cat UNIQUE (membership_id, permission_category), 
	CONSTRAINT ck_family_permissions_valid_permission_category CHECK (permission_category IN ('emergency_alerts', 'live_location', 'medical_summary', 'records_read', 'appointments', 'bookings_assist', 'billing')), 
	CONSTRAINT ck_family_permissions_valid_permission_expiry CHECK (expires_at IS NULL OR granted_at IS NULL OR expires_at > granted_at), 
	CONSTRAINT ck_family_permissions_valid_permission_revocation CHECK (revoked_at IS NULL OR granted_at IS NULL OR revoked_at >= granted_at), 
	CONSTRAINT fk_family_permissions_membership_id_family_memberships FOREIGN KEY(membership_id) REFERENCES pulseroute.family_memberships (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_family_permissions_membership_id ON pulseroute.family_permissions (membership_id);")
    op.execute("ALTER TABLE pulseroute.appointments ADD CONSTRAINT fk_appointments_slot_id_appointment_slots FOREIGN KEY (slot_id) REFERENCES pulseroute.appointment_slots (id) ON DELETE RESTRICT;")
    op.execute("ALTER TABLE pulseroute.ambulance_location_pings ADD CONSTRAINT fk_amb_pings_scheduled_booking_id FOREIGN KEY (scheduled_booking_id) REFERENCES pulseroute.scheduled_ambulance_bookings (id) ON DELETE RESTRICT;")


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    _assert_tables_empty(('family_permissions', 'preauth_requests', 'lab_reports', 'family_memberships', 'discharge_plans', 'appointment_slots', 'offline_sync_events', 'er_handover_packets', 'qr_tokens', 'cost_estimates', 'insurance_policies', 'scheme_packages', 'lab_orders', 'pharmacy_orders', 'notification_deliveries', 'whatsapp_bindings', 'family_circles', 'scheduled_ambulance_bookings', 'ambulance_tariff_rules', 'feedback_entries', 'video_sessions', 'doctor_schedules', 'external_identity_links', 'user_preferences',))
    op.execute("ALTER TABLE pulseroute.ambulance_location_pings DROP CONSTRAINT IF EXISTS fk_amb_pings_scheduled_booking_id RESTRICT;")
    op.execute("ALTER TABLE pulseroute.appointments DROP CONSTRAINT IF EXISTS fk_appointments_slot_id_appointment_slots RESTRICT;")
    op.execute("DROP TABLE IF EXISTS pulseroute.family_permissions RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.preauth_requests RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.lab_reports RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.family_memberships RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.discharge_plans RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.appointment_slots RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.offline_sync_events RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.er_handover_packets RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.qr_tokens RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.cost_estimates RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.insurance_policies RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.scheme_packages RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.lab_orders RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.pharmacy_orders RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.notification_deliveries RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.whatsapp_bindings RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.family_circles RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.scheduled_ambulance_bookings RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.ambulance_tariff_rules RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.feedback_entries RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.video_sessions RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.doctor_schedules RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.external_identity_links RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.user_preferences RESTRICT")
