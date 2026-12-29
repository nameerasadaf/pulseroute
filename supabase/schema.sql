-- Optional Supabase schema for PULSEROUTE
-- Run in Supabase SQL Editor if connecting a live Supabase project.
-- All tables enable Row Level Security (RLS) to protect sensitive medical data.

create extension if not exists "pgcrypto";

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  role text not null check (role in ('patient', 'hospital_admin', 'doctor', 'platform_admin')),
  full_name text not null,
  phone text,
  hospital_id text,
  blood_group text,
  allergies text[] default '{}',
  conditions text[] default '{}',
  emergency_contacts jsonb default '[]'::jsonb,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists public.hospitals (
  id text primary key,
  name text not null,
  district text not null,
  address text not null,
  phone text not null,
  lat double precision not null,
  lng double precision not null,
  accreditation text,
  specialities text[] default '{}',
  facilities text[] default '{}',
  equipment text[] default '{}',
  total_beds integer not null default 0,
  available_beds integer not null default 0,
  icu_total integer not null default 0,
  icu_available integer not null default 0,
  er_capacity integer not null default 0,
  er_available integer not null default 0,
  ventilators_available integer not null default 0,
  doctors_on_duty integer not null default 0,
  acceptance_status text not null default 'Pending Confirmation',
  avg_response_mins integer not null default 5,
  is_simulated boolean not null default true,
  updated_at timestamptz default now()
);

create table if not exists public.emergency_requests (
  id text primary key,
  patient_id text not null,
  patient_name text not null,
  age integer not null,
  contact_number text not null,
  location_label text not null,
  lat double precision not null,
  lng double precision not null,
  category text not null,
  required_speciality text,
  description text not null,
  medical_history text,
  allergies text,
  emergency_contact text,
  selected_hospital_id text references public.hospitals(id),
  status text not null default 'Submitted',
  hospital_response_reason text,
  hospital_responded_at timestamptz,
  transport_mode text not null default 'ambulance',
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists public.ambulance_requests (
  id text primary key,
  emergency_request_id text references public.emergency_requests(id) on delete cascade,
  patient_id text not null,
  pickup_label text not null,
  pickup_lat double precision not null,
  pickup_lng double precision not null,
  destination_hospital_id text references public.hospitals(id),
  status text not null default 'Request submitted',
  unit_code text,
  vehicle_type text,
  driver_name text,
  driver_phone text,
  current_lat double precision,
  current_lng double precision,
  eta_mins integer,
  is_simulated boolean not null default true,
  updated_at timestamptz default now()
);

create table if not exists public.notifications (
  id text primary key,
  recipient_role text not null,
  recipient_id text,
  channel text not null default 'in_app',
  title text not null,
  message text not null,
  severity text not null default 'info',
  is_read boolean not null default false,
  is_simulated boolean not null default false,
  created_at timestamptz default now()
);

alter table public.profiles enable row level security;
alter table public.hospitals enable row level security;
alter table public.emergency_requests enable row level security;
alter table public.ambulance_requests enable row level security;
alter table public.notifications enable row level security;

-- Public read access for hospital directory metadata (non-sensitive)
create policy "Public can view hospitals"
  on public.hospitals for select using (true);

-- Hospital admins can update only their assigned hospital
create policy "Hospital admins update own hospital"
  on public.hospitals for update using (
    exists (
      select 1 from public.profiles p
      where p.id = auth.uid()
        and p.role = 'hospital_admin'
        and p.hospital_id = hospitals.id
    )
  );

-- Patients view/update only their own profile
create policy "Users read own profile"
  on public.profiles for select using (auth.uid() = id);
create policy "Users update own profile"
  on public.profiles for update using (auth.uid() = id);

-- Emergency requests visible to owning patient, target hospital admin, or platform admin
create policy "Scoped emergency request read"
  on public.emergency_requests for select using (
    patient_id = auth.uid()::text
    or exists (
      select 1 from public.profiles p
      where p.id = auth.uid()
        and (
          p.role = 'platform_admin'
          or (p.role = 'hospital_admin' and p.hospital_id = emergency_requests.selected_hospital_id)
        )
    )
  );

create policy "Patients create own emergency requests"
  on public.emergency_requests for insert with check (patient_id = auth.uid()::text);
