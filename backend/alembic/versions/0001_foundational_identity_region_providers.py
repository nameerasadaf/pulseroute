"""Foundational identity, regional, hospital, staff, and provider tables (16 tables)

Revision ID: 0001
Revises: None
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0001"
down_revision = None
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
CREATE TABLE pulseroute.regions (
	code VARCHAR(32) NOT NULL, 
	name TEXT NOT NULL, 
	state_code VARCHAR(16) NOT NULL, 
	country_code VARCHAR(2) DEFAULT 'IN' NOT NULL, 
	emergency_number VARCHAR(16) DEFAULT '112' NOT NULL, 
	ambulance_reference TEXT, 
	supported_languages TEXT[] DEFAULT '{en}' NOT NULL, 
	default_schemes TEXT[] DEFAULT '{}' NOT NULL, 
	road_multiplier NUMERIC(4, 2) DEFAULT '1.35' NOT NULL, 
	avg_emergency_speed_kmh NUMERIC(5, 2) DEFAULT '24.0' NOT NULL, 
	center_point geography(POINT,4326) NOT NULL, 
	boundary geography(MULTIPOLYGON,4326), 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_regions PRIMARY KEY (id), 
	CONSTRAINT ck_regions_road_multiplier_positive CHECK (road_multiplier > 0), 
	CONSTRAINT ck_regions_avg_speed_positive CHECK (avg_emergency_speed_kmh > 0)
);
        """
    )
    op.execute("CREATE INDEX idx_regions_boundary ON pulseroute.regions USING gist (boundary);")
    op.execute("CREATE INDEX idx_regions_center_point ON pulseroute.regions USING gist (center_point);")
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_regions_code ON pulseroute.regions (code);")
    op.execute(
        """
CREATE TABLE pulseroute.users (
	email CITEXT NOT NULL, 
	phone_enc BYTEA, 
	phone_bidx TEXT, 
	password_hash TEXT, 
	full_name TEXT NOT NULL, 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	is_email_verified BOOLEAN DEFAULT 'false' NOT NULL, 
	is_phone_verified BOOLEAN DEFAULT 'false' NOT NULL, 
	mfa_enabled BOOLEAN DEFAULT 'false' NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	last_login_at TIMESTAMP WITH TIME ZONE, 
	deleted_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_users PRIMARY KEY (id), 
	CONSTRAINT uq_users_email UNIQUE (email), 
	CONSTRAINT uq_users_phone_bidx UNIQUE (phone_bidx)
);
        """
    )
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_users_legacy_id ON pulseroute.users (legacy_id);")
    op.execute("CREATE INDEX ix_users_active_not_deleted ON pulseroute.users (is_active) WHERE deleted_at IS NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.rate_limit_buckets (
	bucket_key TEXT NOT NULL, 
	window_start TIMESTAMP WITH TIME ZONE NOT NULL, 
	hit_count INTEGER DEFAULT '0' NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	CONSTRAINT pk_rate_limit_buckets PRIMARY KEY (bucket_key), 
	CONSTRAINT ck_rate_limit_buckets_hit_count_non_negative CHECK (hit_count >= 0)
);
        """
    )
    op.execute("CREATE INDEX ix_rate_limit_buckets_expires_at ON pulseroute.rate_limit_buckets (expires_at);")
    op.execute(
        """
CREATE TABLE pulseroute.user_sessions (
	user_id UUID NOT NULL, 
	jti_hash TEXT NOT NULL, 
	refresh_token_hash TEXT, 
	device_label TEXT, 
	user_agent TEXT, 
	ip_address INET, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	revoke_reason TEXT, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_user_sessions PRIMARY KEY (id), 
	CONSTRAINT fk_user_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE CASCADE, 
	CONSTRAINT uq_user_sessions_jti_hash UNIQUE (jti_hash), 
	CONSTRAINT uq_user_sessions_refresh_token_hash UNIQUE (refresh_token_hash)
);
        """
    )
    op.execute("CREATE INDEX ix_user_sessions_user_active ON pulseroute.user_sessions (user_id, expires_at) WHERE revoked_at IS NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.patient_profiles (
	user_id UUID NOT NULL, 
	date_of_birth DATE, 
	age_reported SMALLINT, 
	blood_group TEXT, 
	allergies TEXT[] DEFAULT '{}' NOT NULL, 
	conditions TEXT[] DEFAULT '{}' NOT NULL, 
	current_medications TEXT[] DEFAULT '{}' NOT NULL, 
	emergency_notes_enc BYTEA, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_patient_profiles PRIMARY KEY (id), 
	CONSTRAINT ck_patient_profiles_valid_age_reported CHECK (age_reported IS NULL OR (age_reported BETWEEN 0 AND 120)), 
	CONSTRAINT ck_patient_profiles_valid_blood_group CHECK (blood_group IS NULL OR blood_group IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', '')), 
	CONSTRAINT uq_patient_profiles_user_id UNIQUE (user_id), 
	CONSTRAINT fk_patient_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT
);
        """
    )
    op.execute(
        """
CREATE TABLE pulseroute.hospitals (
	region_id UUID NOT NULL, 
	name TEXT NOT NULL, 
	district TEXT NOT NULL, 
	address TEXT NOT NULL, 
	phone TEXT NOT NULL, 
	tier TEXT NOT NULL, 
	accreditation TEXT, 
	hfr_facility_id VARCHAR(64), 
	verification_status VARCHAR(32) DEFAULT 'unverified' NOT NULL, 
	location geography(POINT,4326) NOT NULL, 
	ambulance_bay_location geography(POINT,4326), 
	total_beds INTEGER DEFAULT '0' NOT NULL, 
	available_beds INTEGER DEFAULT '0' NOT NULL, 
	icu_total INTEGER DEFAULT '0' NOT NULL, 
	icu_available INTEGER DEFAULT '0' NOT NULL, 
	er_capacity INTEGER DEFAULT '0' NOT NULL, 
	er_available INTEGER DEFAULT '0' NOT NULL, 
	ventilators_available INTEGER DEFAULT '0' NOT NULL, 
	doctors_on_duty INTEGER DEFAULT '0' NOT NULL, 
	nurses_on_duty INTEGER, 
	specialists_on_duty INTEGER, 
	doctor_availability TEXT, 
	acceptance_status TEXT DEFAULT 'Pending Confirmation' NOT NULL, 
	avg_response_mins SMALLINT, 
	operational_notes TEXT, 
	last_capacity_updated_at TIMESTAMP WITH TIME ZONE, 
	updated_by UUID, 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	data_source TEXT DEFAULT 'simulated' NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_hospitals PRIMARY KEY (id), 
	CONSTRAINT ck_hospitals_valid_verification_status CHECK (verification_status IN ('unverified', 'pending_review', 'verified', 'suspended')), 
	CONSTRAINT ck_hospitals_valid_data_source CHECK (data_source IN ('live_hmis', 'verified_manual', 'partner_api', 'test', 'simulated')), 
	CONSTRAINT ck_hospitals_valid_general_beds CHECK (total_beds >= 0 AND available_beds >= 0 AND available_beds <= total_beds), 
	CONSTRAINT ck_hospitals_valid_icu_beds CHECK (icu_total >= 0 AND icu_available >= 0 AND icu_available <= icu_total), 
	CONSTRAINT ck_hospitals_valid_er_bays CHECK (er_capacity >= 0 AND er_available >= 0 AND er_available <= er_capacity), 
	CONSTRAINT ck_hospitals_valid_ventilators CHECK (ventilators_available >= 0), 
	CONSTRAINT ck_hospitals_valid_doctors_on_duty CHECK (doctors_on_duty >= 0), 
	CONSTRAINT ck_hospitals_valid_nurses_on_duty CHECK (nurses_on_duty IS NULL OR nurses_on_duty >= 0), 
	CONSTRAINT ck_hospitals_valid_specialists_on_duty CHECK (specialists_on_duty IS NULL OR specialists_on_duty >= 0), 
	CONSTRAINT ck_hospitals_valid_avg_response_mins CHECK (avg_response_mins IS NULL OR avg_response_mins >= 0), 
	CONSTRAINT fk_hospitals_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT, 
	CONSTRAINT uq_hospitals_hfr_facility_id UNIQUE (hfr_facility_id), 
	CONSTRAINT fk_hospitals_updated_by_users FOREIGN KEY(updated_by) REFERENCES pulseroute.users (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX idx_hospitals_ambulance_bay_location ON pulseroute.hospitals USING gist (ambulance_bay_location);")
    op.execute("CREATE INDEX idx_hospitals_location ON pulseroute.hospitals USING gist (location);")
    op.execute("CREATE INDEX ix_hospitals_last_capacity_updated ON pulseroute.hospitals (last_capacity_updated_at);")
    op.execute("CREATE INDEX ix_hospitals_region_active_verif ON pulseroute.hospitals (region_id, is_active, verification_status);")
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_hospitals_legacy_id ON pulseroute.hospitals (legacy_id);")
    op.execute(
        """
CREATE TABLE pulseroute.ambulance_operators (
	region_id UUID NOT NULL, 
	name TEXT NOT NULL, 
	operator_type VARCHAR(32) NOT NULL, 
	license_number VARCHAR(64), 
	verification_status VARCHAR(24) DEFAULT 'unverified' NOT NULL, 
	support_phone TEXT, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_ambulance_operators PRIMARY KEY (id), 
	CONSTRAINT ck_ambulance_operators_valid_operator_type CHECK (operator_type IN ('govt_108', 'hospital_owned', 'private_partner', 'simulated')), 
	CONSTRAINT ck_ambulance_operators_valid_verification_status CHECK (verification_status IN ('unverified', 'verified', 'suspended')), 
	CONSTRAINT fk_ambulance_operators_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_ambulance_operators_region_active ON pulseroute.ambulance_operators (region_id, is_active);")
    op.execute(
        """
CREATE TABLE pulseroute.pharmacies (
	region_id UUID NOT NULL, 
	name TEXT NOT NULL, 
	drug_license_number VARCHAR(64), 
	verification_status VARCHAR(32) DEFAULT 'unverified' NOT NULL, 
	location geography(POINT,4326) NOT NULL, 
	supports_delivery BOOLEAN DEFAULT 'false' NOT NULL, 
	is_24x7 BOOLEAN DEFAULT 'false' NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_pharmacies PRIMARY KEY (id), 
	CONSTRAINT ck_pharmacies_valid_verification_status CHECK (verification_status IN ('unverified', 'pending_review', 'verified', 'suspended')), 
	CONSTRAINT fk_pharmacies_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX idx_pharmacies_location ON pulseroute.pharmacies USING gist (location);")
    op.execute("CREATE INDEX ix_pharmacies_region_active ON pulseroute.pharmacies (region_id, is_active);")
    op.execute(
        """
CREATE TABLE pulseroute.laboratories (
	region_id UUID NOT NULL, 
	name TEXT NOT NULL, 
	accreditation_ref VARCHAR(64), 
	verification_status VARCHAR(32) DEFAULT 'unverified' NOT NULL, 
	location geography(POINT,4326) NOT NULL, 
	supports_home_collection BOOLEAN DEFAULT 'false' NOT NULL, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	is_active BOOLEAN DEFAULT 'true' NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_laboratories PRIMARY KEY (id), 
	CONSTRAINT ck_laboratories_valid_verification_status CHECK (verification_status IN ('unverified', 'pending_review', 'verified', 'suspended')), 
	CONSTRAINT fk_laboratories_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX idx_laboratories_location ON pulseroute.laboratories USING gist (location);")
    op.execute("CREATE INDEX ix_laboratories_region_active ON pulseroute.laboratories (region_id, is_active);")
    op.execute(
        """
CREATE TABLE pulseroute.user_role_assignments (
	user_id UUID NOT NULL, 
	role VARCHAR(32) NOT NULL, 
	sub_role VARCHAR(32), 
	hospital_id UUID, 
	operator_id UUID, 
	pharmacy_id UUID, 
	laboratory_id UUID, 
	payer_code VARCHAR(64), 
	region_id UUID, 
	granted_by UUID, 
	granted_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	id UUID NOT NULL, 
	CONSTRAINT pk_user_role_assignments PRIMARY KEY (id), 
	CONSTRAINT ck_user_role_assignments_valid_canonical_role CHECK (role IN ('patient', 'family_caregiver', 'ambulance_operator', 'hospital_admin', 'doctor', 'pharmacy_staff', 'lab_staff', 'insurance_support', 'platform_admin')), 
	CONSTRAINT fk_user_role_assignments_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_role_assignments_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_role_assignments_operator_id_ambulance_operators FOREIGN KEY(operator_id) REFERENCES pulseroute.ambulance_operators (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_role_assignments_pharmacy_id_pharmacies FOREIGN KEY(pharmacy_id) REFERENCES pulseroute.pharmacies (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_role_assignments_laboratory_id_laboratories FOREIGN KEY(laboratory_id) REFERENCES pulseroute.laboratories (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_role_assignments_region_id_regions FOREIGN KEY(region_id) REFERENCES pulseroute.regions (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_user_role_assignments_granted_by_users FOREIGN KEY(granted_by) REFERENCES pulseroute.users (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_user_role_assignments_laboratory_id ON pulseroute.user_role_assignments (laboratory_id);")
    op.execute("CREATE INDEX ix_pulseroute_user_role_assignments_operator_id ON pulseroute.user_role_assignments (operator_id);")
    op.execute("CREATE INDEX ix_pulseroute_user_role_assignments_pharmacy_id ON pulseroute.user_role_assignments (pharmacy_id);")
    op.execute("CREATE INDEX ix_pulseroute_user_role_assignments_user_id ON pulseroute.user_role_assignments (user_id);")
    op.execute("CREATE INDEX ix_user_role_assignments_hospital_id ON pulseroute.user_role_assignments (hospital_id);")
    op.execute("CREATE UNIQUE INDEX uq_user_role_active_scope ON pulseroute.user_role_assignments (user_id, role, COALESCE(hospital_id, '00000000-0000-0000-0000-000000000000'::uuid), COALESCE(operator_id, '00000000-0000-0000-0000-000000000000'::uuid), COALESCE(pharmacy_id, '00000000-0000-0000-0000-000000000000'::uuid), COALESCE(laboratory_id, '00000000-0000-0000-0000-000000000000'::uuid)) WHERE revoked_at IS NULL;")
    op.execute(
        """
CREATE TABLE pulseroute.emergency_contacts (
	patient_id UUID NOT NULL, 
	name TEXT NOT NULL, 
	relationship TEXT NOT NULL, 
	phone_enc BYTEA NOT NULL, 
	notify_sms BOOLEAN DEFAULT 'true' NOT NULL, 
	notify_whatsapp BOOLEAN DEFAULT 'false' NOT NULL, 
	priority_order SMALLINT DEFAULT '1' NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_emergency_contacts PRIMARY KEY (id), 
	CONSTRAINT ck_emergency_contacts_priority_order_positive CHECK (priority_order >= 1), 
	CONSTRAINT fk_emergency_contacts_patient_id_patient_profiles FOREIGN KEY(patient_id) REFERENCES pulseroute.patient_profiles (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_emergency_contacts_patient_id ON pulseroute.emergency_contacts (patient_id);")
    op.execute(
        """
CREATE TABLE pulseroute.hospital_departments (
	hospital_id UUID NOT NULL, 
	department_code VARCHAR(64) NOT NULL, 
	display_name TEXT NOT NULL, 
	is_24x7 BOOLEAN DEFAULT 'true' NOT NULL, 
	operational_status VARCHAR(24) DEFAULT 'active' NOT NULL, 
	head_contact_phone TEXT, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_hospital_departments PRIMARY KEY (id), 
	CONSTRAINT uq_hospital_dept_code UNIQUE (hospital_id, department_code), 
	CONSTRAINT ck_hospital_departments_valid_op_status CHECK (operational_status IN ('active', 'limited', 'unavailable')), 
	CONSTRAINT fk_hospital_departments_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE CASCADE
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_hospital_departments_hospital_id ON pulseroute.hospital_departments (hospital_id);")
    op.execute(
        """
CREATE TABLE pulseroute.hospital_resources (
	hospital_id UUID NOT NULL, 
	resource_type VARCHAR(32) NOT NULL, 
	code VARCHAR(64) NOT NULL, 
	label TEXT NOT NULL, 
	status VARCHAR(24) DEFAULT 'available' NOT NULL, 
	quantity_available INTEGER, 
	data_source TEXT DEFAULT 'simulated' NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_hospital_resources PRIMARY KEY (id), 
	CONSTRAINT uq_hospital_resource UNIQUE (hospital_id, resource_type, code), 
	CONSTRAINT ck_hospital_resources_valid_resource_type CHECK (resource_type IN ('speciality', 'facility', 'equipment', 'specialist_role')), 
	CONSTRAINT ck_hospital_resources_valid_resource_status CHECK (status IN ('available', 'busy', 'maintenance', 'unavailable')), 
	CONSTRAINT ck_hospital_resources_valid_quantity CHECK (quantity_available IS NULL OR quantity_available >= 0), 
	CONSTRAINT ck_hospital_resources_valid_data_source CHECK (data_source IN ('live_hmis', 'verified_manual', 'partner_api', 'test', 'simulated')), 
	CONSTRAINT fk_hospital_resources_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE CASCADE
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_hospital_resources_hospital_id ON pulseroute.hospital_resources (hospital_id);")
    op.execute(
        """
CREATE TABLE pulseroute.hospital_capacity_snapshots (
	hospital_id UUID NOT NULL, 
	available_beds INTEGER NOT NULL, 
	total_beds INTEGER NOT NULL, 
	icu_available INTEGER NOT NULL, 
	icu_total INTEGER NOT NULL, 
	er_available INTEGER NOT NULL, 
	er_capacity INTEGER NOT NULL, 
	ventilators_available INTEGER NOT NULL, 
	doctors_on_duty INTEGER NOT NULL, 
	nurses_on_duty INTEGER, 
	data_source TEXT DEFAULT 'simulated' NOT NULL, 
	recorded_by UUID, 
	recorded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	CONSTRAINT pk_hospital_capacity_snapshots PRIMARY KEY (id), 
	CONSTRAINT ck_hospital_capacity_snapshots_valid_data_source CHECK (data_source IN ('live_hmis', 'verified_manual', 'partner_api', 'test', 'simulated')), 
	CONSTRAINT ck_hospital_capacity_snapshots_valid_general_beds CHECK (total_beds >= 0 AND available_beds >= 0 AND available_beds <= total_beds), 
	CONSTRAINT ck_hospital_capacity_snapshots_valid_icu_beds CHECK (icu_total >= 0 AND icu_available >= 0 AND icu_available <= icu_total), 
	CONSTRAINT ck_hospital_capacity_snapshots_valid_er_bays CHECK (er_capacity >= 0 AND er_available >= 0 AND er_available <= er_capacity), 
	CONSTRAINT ck_hospital_capacity_snapshots_valid_ventilators CHECK (ventilators_available >= 0), 
	CONSTRAINT ck_hospital_capacity_snapshots_valid_doctors_on_duty CHECK (doctors_on_duty >= 0), 
	CONSTRAINT ck_hospital_capacity_snapshots_valid_nurses_on_duty CHECK (nurses_on_duty IS NULL OR nurses_on_duty >= 0), 
	CONSTRAINT fk_hospital_capacity_snapshots_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT, 
	CONSTRAINT fk_hospital_capacity_snapshots_recorded_by_users FOREIGN KEY(recorded_by) REFERENCES pulseroute.users (id) ON DELETE SET NULL
);
        """
    )
    op.execute("CREATE INDEX ix_capacity_snapshots_hospital_time ON pulseroute.hospital_capacity_snapshots (hospital_id, recorded_at);")
    op.execute(
        """
CREATE TABLE pulseroute.saved_hospitals (
	user_id UUID NOT NULL, 
	hospital_id UUID NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	CONSTRAINT pk_saved_hospitals PRIMARY KEY (user_id, hospital_id), 
	CONSTRAINT fk_saved_hospitals_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE CASCADE, 
	CONSTRAINT fk_saved_hospitals_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE CASCADE
);
        """
    )
    op.execute(
        """
CREATE TABLE pulseroute.staff_profiles (
	user_id UUID, 
	hospital_id UUID NOT NULL, 
	staff_type VARCHAR(24) DEFAULT 'doctor' NOT NULL, 
	full_name TEXT NOT NULL, 
	speciality TEXT, 
	qualification TEXT, 
	registration_number VARCHAR(64), 
	verification_status VARCHAR(24) DEFAULT 'unverified' NOT NULL, 
	experience_years SMALLINT, 
	languages TEXT[] DEFAULT '{}' NOT NULL, 
	availability_status TEXT DEFAULT 'Simulated On-Call' NOT NULL, 
	consultation_fee_inr NUMERIC(12, 2), 
	rating NUMERIC(2, 1), 
	bio TEXT, 
	is_simulated BOOLEAN DEFAULT 'false' NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	id UUID NOT NULL, 
	legacy_id VARCHAR(128), 
	CONSTRAINT pk_staff_profiles PRIMARY KEY (id), 
	CONSTRAINT ck_staff_profiles_valid_staff_type CHECK (staff_type IN ('doctor', 'nurse', 'emt', 'coordinator')), 
	CONSTRAINT ck_staff_profiles_valid_verification_status CHECK (verification_status IN ('unverified', 'verified')), 
	CONSTRAINT ck_staff_profiles_valid_experience_years CHECK (experience_years IS NULL OR experience_years >= 0), 
	CONSTRAINT ck_staff_profiles_valid_fee_inr CHECK (consultation_fee_inr IS NULL OR consultation_fee_inr >= 0), 
	CONSTRAINT ck_staff_profiles_valid_rating CHECK (rating IS NULL OR (rating BETWEEN 0 AND 5)), 
	CONSTRAINT uq_staff_profiles_user_id UNIQUE (user_id), 
	CONSTRAINT fk_staff_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES pulseroute.users (id) ON DELETE SET NULL, 
	CONSTRAINT fk_staff_profiles_hospital_id_hospitals FOREIGN KEY(hospital_id) REFERENCES pulseroute.hospitals (id) ON DELETE RESTRICT
);
        """
    )
    op.execute("CREATE INDEX ix_pulseroute_staff_profiles_hospital_id ON pulseroute.staff_profiles (hospital_id);")
    op.execute("CREATE UNIQUE INDEX ix_pulseroute_staff_profiles_legacy_id ON pulseroute.staff_profiles (legacy_id);")


def downgrade() -> None:
    op.execute("SET LOCAL search_path = pulseroute, extensions")
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '60s'")
    _assert_tables_empty(('staff_profiles', 'saved_hospitals', 'hospital_capacity_snapshots', 'hospital_resources', 'hospital_departments', 'emergency_contacts', 'user_role_assignments', 'laboratories', 'pharmacies', 'ambulance_operators', 'hospitals', 'patient_profiles', 'user_sessions', 'rate_limit_buckets', 'users', 'regions',))

    op.execute("DROP TABLE IF EXISTS pulseroute.staff_profiles RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.saved_hospitals RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.hospital_capacity_snapshots RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.hospital_resources RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.hospital_departments RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.emergency_contacts RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.user_role_assignments RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.laboratories RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.pharmacies RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.ambulance_operators RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.hospitals RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.patient_profiles RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.user_sessions RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.rate_limit_buckets RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.users RESTRICT")
    op.execute("DROP TABLE IF EXISTS pulseroute.regions RESTRICT")
