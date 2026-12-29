import React from 'react';
import { Link } from 'react-router-dom';
import {
  Ambulance,
  ArrowRight,
  BedDouble,
  Building2,
  FileHeart,
  HeartPulse,
  IndianRupee,
  Pill,
  PlayCircle,
  QrCode,
  ShieldAlert,
  ShieldCheck,
  Stethoscope,
  Users,
} from 'lucide-react';
import { SimulatedBadge } from '../components/StatusBadge';
import { useApp } from '../context/AppContext';

const DOMAIN_EXPLORER = [
  { key: 'emergency', title: 'Emergency', desc: 'Clinical hospital matching & triage prep', to: '/emergency', icon: HeartPulse, cls: 'border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text hover:border-domain-emergency' },
  { key: 'route', title: 'Ambulance & Transport', desc: 'Ambulance or own transport + 112/108 contacts', to: '/ambulance', icon: Ambulance, cls: 'border-domain-route-border bg-domain-route-soft text-domain-route-text hover:border-domain-route' },
  { key: 'hospital', title: 'Hospitals', desc: 'Browse specialities, capacity & readiness', to: '/hospitals', icon: Building2, cls: 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text hover:border-domain-hospital' },
  { key: 'capacity', title: 'Beds & Capacity', desc: 'Staff readiness portal & snapshot history', to: '/hospital-portal', icon: BedDouble, cls: 'border-domain-capacity-border bg-domain-capacity-soft text-domain-capacity-text hover:border-domain-capacity' },
  { key: 'doctor', title: 'Doctors & Appointments', desc: 'Book online or in-person consultations', to: '/plan-book?tab=doctors', icon: Stethoscope, cls: 'border-domain-doctor-border bg-domain-doctor-soft text-domain-doctor-text hover:border-domain-doctor' },
  { key: 'pharmacy', title: 'Pharmacy, Diet & Labs', desc: 'Medicines, nutrition, tests & blood lookup', to: '/services', icon: Pill, cls: 'border-domain-pharmacy-border bg-domain-pharmacy-soft text-domain-pharmacy-text hover:border-domain-pharmacy' },
  { key: 'afford', title: 'Affordability & Schemes', desc: 'INR estimates, PM-JAY, Aarogyasri & insurance', to: '/services', icon: IndianRupee, cls: 'border-domain-afford-border bg-domain-afford-soft text-domain-afford-text hover:border-domain-afford' },
  { key: 'records', title: 'Records & QR Pass', desc: 'Hospital + uploaded reports & time-limited QR', to: '/care?tab=records', icon: FileHeart, cls: 'border-domain-records-border bg-domain-records-soft text-domain-records-text hover:border-domain-records' },
  { key: 'family', title: 'Family Circle', desc: 'Independent accounts & granular consent', to: '/family', icon: Users, cls: 'border-domain-family-border bg-domain-family-soft text-domain-family-text hover:border-domain-family' },
];

export default function LandingPage() {
  const { store } = useApp();
  const isPostgres = store?.meta?.storage_backend === 'postgres';
  const isPublicReadOnly = store?.meta?.public_demo_mode === true && store?.meta?.read_only === true;
  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 sm:py-12 space-y-14">
      {/* HERO: Centered around Two Clear Journeys */}
      <section aria-label="Choose your healthcare journey" className="space-y-6">
        <div className="mx-auto max-w-3xl text-center space-y-3">
          <div className="inline-flex items-center gap-2">
            <SimulatedBadge
              label={
                isPostgres
                  ? 'External Messaging & Video Not Connected'
                  : isPublicReadOnly
                  ? 'Public Read-Only Showcase · Synthetic Data Only'
                  : 'Simulated Healthcare Demo'
              }
            />
          </div>
          <h1 className="font-display text-4xl font-extrabold tracking-tight text-[var(--pr-theme-heading)] sm:text-5xl">
            Right Care. Right Hospital.<br />Right Route. Right Time.
          </h1>
          <p className="text-sm text-[var(--pr-theme-muted)] sm:text-base">
            Calm, transparent healthcare coordination across India — choose urgent emergency assistance or everyday care below.
          </p>
          {!isPostgres && (
            <div className="flex flex-col items-center gap-2.5 pt-2">
              <div className="flex flex-wrap items-center justify-center gap-3">
                <Link
                  to="/login#demo-roles"
                  className="btn-primary px-6 py-3 text-sm font-bold shadow-md hover:-translate-y-0.5 hover:shadow-lg"
                >
                  <PlayCircle className="h-4 w-4" aria-hidden="true" />
                  Explore Demo
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </div>
              <p className="inline-flex max-w-2xl items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3.5 py-1 text-[11px] font-medium text-amber-900">
                <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-700" aria-hidden="true" />
                <span>
                  {isPublicReadOnly
                    ? 'Synthetic data only · Read-only public showcase (edits, uploads & live dispatch disabled) · Do not enter real medical details.'
                    : 'Synthetic data only · Hospital capacity, routing & dispatch are simulated · Call 112 for real emergencies.'}
                </span>
              </p>
            </div>
          )}
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          {/* JOURNEY 1: Emergency Assistance */}
          <div className="pr-journey-emergency group relative overflow-hidden rounded-3xl border p-7 shadow-soft transition duration-200 hover:-translate-y-0.5 hover:shadow-[var(--pr-theme-shadow-hover)] sm:p-9">
            <div className="relative z-10 space-y-4">
              <div className="pr-hero-pill inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[11px] font-bold uppercase tracking-wide">
                <HeartPulse className="h-3.5 w-3.5" aria-hidden="true" /> Journey 1 · Urgent
              </div>
              <h2 className="pr-hero-title font-display text-2xl font-extrabold sm:text-3xl">
                Emergency Assistance
              </h2>
              <p className="pr-hero-sub max-w-md text-sm leading-relaxed">
                Match hospitals by clinical suitability — speciality, ICU/ER readiness, and travel estimate — then choose Ambulance or Own Transport.
              </p>

              {/* Inline vector ECG heartbeat illustration (works offline, retina crisp) */}
              <svg viewBox="0 0 360 56" className="pr-hero-art h-12 w-full max-w-xs" aria-hidden="true">
                <path
                  d="M0 32 H70 L86 10 L102 48 L118 18 L132 32 H195 L210 20 L224 40 L238 32 H360"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="3"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  opacity="0.8"
                />
              </svg>

              <div className="flex flex-wrap gap-3 pt-1">
                <Link to="/emergency" className="btn-emergency px-5 py-3 text-sm">
                  Find Emergency Hospital <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link to="/ambulance" className="btn-secondary border-domain-emergency-border text-domain-emergency-text hover:bg-rose-50">
                  Transport &amp; 112/108
                </Link>
                <Link to="/emergency-offline" className="btn-secondary text-xs">
                  Offline Mode
                </Link>
              </div>
            </div>
          </div>

          {/* JOURNEY 2: Everyday Healthcare */}
          <div className="pr-journey-care group relative overflow-hidden rounded-3xl border p-7 shadow-soft transition duration-200 hover:-translate-y-0.5 hover:shadow-[var(--pr-theme-shadow-hover)] sm:p-9">
            <div className="relative z-10 space-y-4">
              <div className="pr-hero-pill inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[11px] font-bold uppercase tracking-wide">
                <Stethoscope className="h-3.5 w-3.5" aria-hidden="true" /> Journey 2 · Planned &amp; Ongoing
              </div>
              <h2 className="pr-hero-title font-display text-2xl font-extrabold sm:text-3xl">
                Everyday Healthcare
              </h2>
              <p className="pr-hero-sub max-w-md text-sm leading-relaxed">
                Book online or in-person doctor appointments independently, manage records, medicines, diet, family consent, and affordability in one calm space.
              </p>

              {/* Inline vector connected-care illustration */}
              <svg viewBox="0 0 360 56" className="pr-hero-art h-12 w-full max-w-xs" aria-hidden="true">
                <line x1="28" y1="28" x2="332" y2="28" stroke="currentColor" strokeWidth="2" strokeDasharray="5 5" opacity="0.45" />
                {[28, 128, 228, 332].map((cx) => (
                  <g key={cx}>
                    <circle cx={cx} cy="28" r="14" fill="currentColor" opacity="0.14" />
                    <circle cx={cx} cy="28" r="6" fill="currentColor" />
                  </g>
                ))}
              </svg>

              <div className="flex flex-wrap gap-3 pt-1">
                <Link to="/plan-book?tab=doctors" className="btn-teal px-5 py-3 text-sm">
                  Book a Doctor <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link to="/care?tab=records" className="btn-secondary border-domain-hospital-border text-domain-hospital-text hover:bg-teal-50">
                  Care Hub &amp; Records
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 9-Domain Visual Identity Explorer */}
      <section id="services" aria-label="Explore all nine PULSEROUTE care domains" className="space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="font-display text-2xl font-bold text-[var(--pr-theme-heading)] sm:text-3xl">
              Nine Connected Care Domains
            </h2>
            <p className="mt-1 text-sm text-[var(--pr-theme-muted)]">
              Every module carries its own distinct visual identity, security boundary, and purpose.
            </p>
          </div>
          <Link to="/support" className="text-xs font-bold text-domain-hospital-text hover:underline">
            Language (EN / HI / TE) &amp; Help →
          </Link>
        </div>

        <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
          {DOMAIN_EXPLORER.map((d) => (
            <Link
              key={d.key}
              to={d.to}
              className={`group flex items-start gap-3.5 rounded-2xl border p-4 transition duration-150 hover:-translate-y-0.5 hover:shadow-soft ${d.cls}`}
            >
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/90 shadow-sm">
                <d.icon className="h-5 w-5" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 font-display text-sm font-bold">
                  <span>{d.title}</span>
                  <ArrowRight className="h-3.5 w-3.5 opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" aria-hidden="true" />
                </div>
                <p className="mt-0.5 text-xs opacity-85">{d.desc}</p>
              </div>
            </Link>
          ))}
        </div>
      </section>

      {/* Calm Trust & Safety Strip */}
      <section id="how-it-works" className="grid gap-4 rounded-3xl border border-[var(--pr-theme-border)] bg-[var(--pr-theme-surface)] p-6 shadow-soft sm:grid-cols-3 sm:p-8">
        <div className="flex items-start gap-3">
          <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-domain-hospital" aria-hidden="true" />
          <div>
            <h3 className="text-sm font-bold text-navy-800">Consent &amp; Privacy First</h3>
            <p className="mt-1 text-xs text-slate-600">Independent accounts, granular caregiver permissions, encrypted records, and append-only audit logs.</p>
          </div>
        </div>
        <div className="flex items-start gap-3">
          <QrCode className="mt-0.5 h-5 w-5 shrink-0 text-domain-records" aria-hidden="true" />
          <div>
            <h3 className="text-sm font-bold text-navy-800">Zero-PHI QR Sharing</h3>
            <p className="mt-1 text-xs text-slate-600">PULSE PASS stores only a SHA-256 token hash — never medical data inside the QR code itself.</p>
          </div>
        </div>
        <div className="flex items-start gap-3">
          <HeartPulse className="mt-0.5 h-5 w-5 shrink-0 text-domain-emergency" aria-hidden="true" />
          <div>
            <h3 className="text-sm font-bold text-navy-800">Honest Simulation Status</h3>
            <p className="mt-1 text-xs text-slate-600">Demo capacities and dispatches are never presented as live or confirmed. Call <strong>112</strong> for real emergencies.</p>
          </div>
        </div>
      </section>
    </div>
  );
}
