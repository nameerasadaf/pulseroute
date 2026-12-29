import React from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  BedDouble,
  Bookmark,
  BookmarkCheck,
  CheckCircle2,
  MapPin,
  PhoneCall,
  ShieldCheck,
  Stethoscope,
  Wrench,
  AlertCircle,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import LeafletMap from '../components/LeafletMap';
import { AcceptanceBadge, FreshnessBadge, SimulatedBadge } from '../components/StatusBadge';

export default function HospitalDetailPage() {
  const { id } = useParams();
  const { store, patientLocation, toggleSavedHospital } = useApp();

  const hospital = store.hospitals.find((h) => h.id === id);
  const docs = store.doctors.filter((d) => d.hospital_id === id);
  const isSaved = (store.saved_hospitals || []).includes(id);

  if (!hospital) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-16 text-center">
        <h1 className="text-2xl font-bold text-[var(--pr-theme-heading)]">Hospital Not Found</h1>
        <p className="mt-2 text-sm text-[var(--pr-theme-body)]">
          No hospital matches ID <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-[var(--pr-theme-heading)]">{id}</code>. No substitute hospital is shown.
        </p>
        <Link to="/hospitals" className="btn-primary mt-4">Back to Directory</Link>
      </div>
    );
  }

  const bars = [
    { label: 'General Beds Open', avail: hospital.available_beds, total: hospital.total_beds, color: 'bg-domain-capacity', track: 'bg-domain-capacity-soft' },
    { label: 'ICU Beds Open', avail: hospital.icu_available, total: hospital.icu_total, color: 'bg-domain-hospital', track: 'bg-domain-hospital-soft' },
    { label: 'ER Bays Available', avail: hospital.er_available, total: hospital.er_capacity, color: 'bg-domain-doctor', track: 'bg-domain-doctor-soft' },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <Link to="/hospitals" className="inline-flex items-center gap-1.5 text-xs font-semibold text-domain-hospital-text hover:underline">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Hospital Directory
      </Link>

      <div className="mt-4 card border-t-4 border-t-domain-hospital p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <FreshnessBadge hospital={hospital} />
              <span className="badge border border-slate-200 bg-slate-100 text-slate-700">{hospital.accreditation}</span>
              <AcceptanceBadge status={hospital.acceptance_status || 'Pending Confirmation'} />
            </div>
            <h1 className="mt-3 font-display text-3xl font-bold text-[var(--pr-theme-heading)]">{hospital.name}</h1>
            <p className="mt-1 flex flex-wrap items-center gap-3 text-sm text-[var(--pr-theme-muted)]">
              <span className="inline-flex items-center gap-1"><MapPin className="h-4 w-4 text-domain-hospital" /> {hospital.address}</span>
              <span className="inline-flex items-center gap-1"><PhoneCall className="h-4 w-4 text-domain-hospital" /> {hospital.phone}</span>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={() => toggleSavedHospital(hospital.id)} className="btn-secondary text-xs">
              {isSaved ? <BookmarkCheck className="h-4 w-4 text-domain-hospital" /> : <Bookmark className="h-4 w-4" />}
              {isSaved ? 'Saved' : 'Save Hospital'}
            </button>
            <Link to={`/emergency?hospitalId=${encodeURIComponent(hospital.id)}`} className="btn-emergency text-xs">
              <AlertCircle className="h-4 w-4" /> Request Emergency Slot
            </Link>
          </div>
        </div>

        <p className="pr-theme-surface-tint mt-4 rounded-xl border p-4 text-xs leading-relaxed text-[var(--pr-theme-body)]">
          {hospital.notes}
        </p>

        {/* Capacity Bars */}
        <div className="mt-6 grid gap-4 md:grid-cols-3">
          {bars.map((b) => {
            const pct = b.total > 0 ? Math.round((b.avail / b.total) * 100) : 0;
            return (
              <div key={b.label} className="rounded-2xl border border-[var(--pr-theme-border)] bg-[var(--pr-theme-surface-tint)] p-4">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-[var(--pr-theme-muted)]">{b.label}</span>
                  <span className="font-bold tabular-nums text-[var(--pr-theme-heading)]">{b.avail} / {b.total}</span>
                </div>
                <div className={`mt-2 h-2 overflow-hidden rounded-full ${b.track}`}>
                  <div className={`h-full rounded-full ${b.color}`} style={{ width: `${pct}%` }} />
                </div>
                <div className="mt-1.5 text-[11px] text-[var(--pr-theme-muted)]">{pct}% reported open (simulated)</div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-6">
          <div className="card p-6">
            <h2 className="flex items-center gap-2 text-base font-bold text-[var(--pr-theme-heading)]">
              <ShieldCheck className="h-4 w-4 text-domain-hospital" /> Medical Specialities
            </h2>
            <div className="mt-3 flex flex-wrap gap-2">
              {(hospital.specialities || []).map((s) => (
                <span key={s} className="badge border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text">{s}</span>
              ))}
            </div>
          </div>

          <div className="card p-6">
            <h2 className="flex items-center gap-2 text-base font-bold text-[var(--pr-theme-heading)]">
              <Wrench className="h-4 w-4 text-domain-capacity" /> Facilities &amp; Critical Equipment
            </h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div>
                <h3 className="text-xs font-bold uppercase text-[var(--pr-theme-muted)]">Facilities</h3>
                <ul className="mt-2 space-y-1.5 text-xs text-[var(--pr-theme-body)]">
                  {(hospital.facilities || []).map((f) => (
                    <li key={f} className="flex items-center gap-1.5">
                      <CheckCircle2 className="h-3.5 w-3.5 text-domain-hospital" /> {f}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="text-xs font-bold uppercase text-[var(--pr-theme-muted)]">Equipment</h3>
                <ul className="mt-2 space-y-1.5 text-xs text-[var(--pr-theme-body)]">
                  {(hospital.equipment || []).map((e) => (
                    <li key={e} className="flex items-center gap-1.5">
                      <CheckCircle2 className="h-3.5 w-3.5 text-domain-capacity" /> {e}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          <div className="card border-t-4 border-t-domain-doctor p-6">
            <h2 className="flex items-center gap-2 text-base font-bold text-[var(--pr-theme-heading)]">
              <Stethoscope className="h-4 w-4 text-domain-doctor" /> Doctor Availability
            </h2>
            <p className="mt-1 text-xs text-[var(--pr-theme-muted)]">{hospital.doctor_availability} · <strong>{hospital.doctors_on_duty}</strong> doctors on duty (simulated)</p>
            {docs.length > 0 && (
              <div className="mt-4 space-y-2.5">
                {docs.map((d) => (
                  <div key={d.id} className="flex items-center justify-between rounded-xl border border-domain-doctor-border/70 bg-domain-doctor-soft/45 px-4 py-3 text-xs">
                    <div>
                      <div className="font-bold text-[var(--pr-theme-heading)]">{d.name}</div>
                      <div className="text-[var(--pr-theme-muted)]">{d.speciality} · {d.qualification}</div>
                    </div>
                    <span className="badge border border-slate-300 bg-slate-100 text-slate-700">{d.availability}</span>
                  </div>
                ))}
              </div>
            )}
            <div className="mt-4 flex items-center gap-2 text-xs text-[var(--pr-theme-muted)]">
              <BedDouble className="h-4 w-4 text-domain-capacity" /> Ventilators reported available: <strong className="text-[var(--pr-theme-heading)]">{hospital.ventilators_available}</strong>
            </div>
          </div>
        </div>

        <div className="lg:col-span-6">
          <LeafletMap
            patientLocation={patientLocation}
            hospitals={[hospital]}
            selectedHospitalId={hospital.id}
            height="460px"
            showRoute
          />
        </div>
      </div>
    </div>
  );
}
