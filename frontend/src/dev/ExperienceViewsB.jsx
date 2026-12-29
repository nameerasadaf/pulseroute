import React, { useState } from 'react';
import {
  CalendarClock,
  CheckCircle2,
  FileText,
  FlaskConical,
  Lock,
  MessageSquareHeart,
  Pill,
  QrCode,
  ReceiptIndianRupee,
  RefreshCcw,
  Search,
  ShieldCheck,
  Stethoscope,
  Users,
  Video,
} from 'lucide-react';
import MetricCard from '../components/ui/MetricCard';
import { SimulatedBadge } from '../components/StatusBadge';
import WhatsAppAlertCard from '../components/WhatsAppAlertCard';
import {
  AffordLedgerIllustration,
  CareConsultIllustration,
  FamilyCircleIllustration,
  PassBridgeIllustration,
  PharmacyRxIllustration,
} from './DomainIllustrations';

export function CareExperience() {
  const [consultMode, setConsultMode] = useState('in_person');
  const [selectedSlot, setSelectedSlot] = useState('10:30 AM');
  const [booked, setBooked] = useState(false);
  const [recoveryDone, setRecoveryDone] = useState({ meds: true, followUp: false, lab: false });
  const [feedback, setFeedback] = useState('');

  const slots = ['10:00 AM', '10:30 AM', '11:15 AM', '02:00 PM', '04:30 PM'];

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-domain-doctor-border bg-gradient-to-br from-domain-doctor-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-doctor-border bg-white text-domain-doctor-text">
                <Stethoscope className="h-3.5 w-3.5" aria-hidden="true" /> PULSE CARE · Plan &amp; Book (Flow 2)
              </span>
              <SimulatedBadge label="SAMPLE DOCTORS & SLOTS" />
            </div>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">
              Doctor Appointments, Labs &amp; Recovery
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              Dedicated appointment studio separate from emergency care. Real slot locking, video consultations, and verified rosters require backend/partner integration. AI never diagnoses or prescribes.
            </p>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <CareConsultIllustration className="h-32 w-full max-w-[230px] sm:h-36" />
          </div>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Appointment Booking Studio */}
        <div className="card space-y-4 p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold">Doctor &amp; Hospital Appointment Booking</h2>
            <div className="inline-flex rounded-xl border border-domain-doctor-border bg-domain-doctor-soft p-1">
              <button
                type="button"
                aria-pressed={consultMode === 'in_person'}
                onClick={() => setConsultMode('in_person')}
                className={`min-h-[34px] rounded-lg px-3 text-xs font-semibold ${
                  consultMode === 'in_person' ? 'bg-domain-doctor text-white' : 'text-domain-doctor-text'
                }`}
              >
                In-Person
              </button>
              <button
                type="button"
                aria-pressed={consultMode === 'video'}
                onClick={() => setConsultMode('video')}
                className={`inline-flex min-h-[34px] items-center gap-1 rounded-lg px-3 text-xs font-semibold ${
                  consultMode === 'video' ? 'bg-domain-doctor text-white' : 'text-domain-doctor-text'
                }`}
              >
                <Video className="h-3.5 w-3.5" aria-hidden="true" /> Video (Planned)
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-domain-doctor-border/70 bg-domain-doctor-soft/40 p-4">
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-domain-doctor text-sm font-bold text-white">KR</div>
              <div>
                <h3 className="text-sm font-bold">Dr. Kavitha Reddy (Sample Profile)</h3>
                <p className="text-xs opacity-85">Cardiology · Pulse Demo Heart Centre · EN / TE / HI</p>
              </div>
            </div>
            <span className="badge border border-domain-afford-border bg-domain-afford-soft text-domain-afford-text">
              Est. ₹800 (Sample)
            </span>
          </div>

          <div>
            <div className="text-[11px] font-bold uppercase tracking-wide opacity-80">
              Select Sample Slot (Not Real Calendar Availability)
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              {slots.map((s) => (
                <button
                  key={s}
                  type="button"
                  aria-pressed={selectedSlot === s}
                  onClick={() => {
                    setSelectedSlot(s);
                    setBooked(false);
                  }}
                  className={`min-h-[40px] rounded-xl border px-3.5 text-xs font-semibold transition ${
                    selectedSlot === s
                      ? 'border-domain-doctor bg-domain-doctor text-white shadow-soft'
                      : 'border-slate-200 bg-white hover:border-domain-doctor-border'
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          {!booked ? (
            <button type="button" onClick={() => setBooked(true)} className="btn-doctor w-full text-xs">
              <CalendarClock className="h-4 w-4" aria-hidden="true" />
              Request {consultMode === 'video' ? 'Video' : 'In-Person'} Slot — {selectedSlot} (Demo)
            </button>
          ) : (
            <div className="rounded-xl border border-domain-hospital-border bg-domain-hospital-soft p-3.5 text-xs text-domain-hospital-text">
              <strong>Demo Status: REQUESTED (NOT CONFIRMED)</strong> — {selectedSlot} ({consultMode === 'video' ? 'Video SDK Planned' : 'In-Person'}). Automated reminders require Phase 6 job queue.
            </div>
          )}
        </div>

        {/* Recovery, Labs & Feedback */}
        <div className="space-y-4 lg:col-span-5">
          <div className="card space-y-3 p-5">
            <h2 className="text-sm font-bold">RECOVERY Checklist (Post-Discharge Demo)</h2>
            {[
              { k: 'meds', label: 'Review discharge medication schedule (Sample)' },
              { k: 'followUp', label: 'Book cardiology follow-up (Plan & Book)' },
              { k: 'lab', label: 'Complete lipid/ECG lab follow-up (Lab Partner Planned)' },
            ].map((item) => (
              <label key={item.k} htmlFor={`rec-${item.k}`} className="flex min-h-[40px] cursor-pointer items-center gap-2.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs">
                <input
                  id={`rec-${item.k}`}
                  type="checkbox"
                  checked={recoveryDone[item.k]}
                  onChange={() => setRecoveryDone((p) => ({ ...p, [item.k]: !p[item.k] }))}
                  className="h-4 w-4 rounded border-slate-300 text-domain-doctor"
                />
                <span className={recoveryDone[item.k] ? 'line-through opacity-70' : ''}>{item.label}</span>
              </label>
            ))}
          </div>

          <div className="card p-5 text-xs">
            <div className="flex items-center gap-2 font-bold">
              <FlaskConical className="h-4 w-4 text-domain-records" aria-hidden="true" />
              Laboratory Services &amp; Reports
            </div>
            <p className="mt-1 opacity-85">Home sample collection and accredited report upload require NABL lab partner integration.</p>
            <span className="mt-2 inline-flex badge border border-slate-300 bg-slate-100 text-slate-700">PLANNED</span>
          </div>

          <div className="card p-5 text-xs">
            <div className="flex items-center gap-2 font-bold">
              <MessageSquareHeart className="h-4 w-4 text-domain-doctor" aria-hidden="true" />
              FEEDBACK (Demo Completion Check)
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              {['Clear', 'Needs Work', 'Confusing'].map((f) => (
                <button
                  key={f}
                  type="button"
                  aria-pressed={feedback === f}
                  onClick={() => setFeedback(f)}
                  className={`min-h-[34px] rounded-full border px-3 text-[11px] font-semibold ${
                    feedback === f ? 'border-domain-doctor bg-domain-doctor text-white' : 'border-slate-300 bg-white'
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function PharmacyExperience() {
  const [medSearch, setMedSearch] = useState('');
  const [refills, setRefills] = useState({});

  const items = [
    { id: 'rx-1', name: 'Sample Medication Item A', form: 'Placeholder tablet entry', pharmacy: 'City Demo Pharmacy (Unverified)', stock: 'SIMULATED — Not Live' },
    { id: 'rx-2', name: 'Sample Medication Item B', form: 'Placeholder capsule entry', pharmacy: 'Secunderabad Demo Meds (Unverified)', stock: 'SIMULATED — Not Live' },
    { id: 'rx-3', name: 'Sample Care Supply Item C', form: 'Non-Rx placeholder', pharmacy: 'Gachibowli Demo Store (Unverified)', stock: 'Unknown / Check Store' },
  ].filter((m) => !medSearch.trim() || m.name.toLowerCase().includes(medSearch.toLowerCase()));

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-domain-pharmacy-border bg-gradient-to-br from-domain-pharmacy-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-pharmacy-border bg-white text-domain-pharmacy-text">
                <Pill className="h-3.5 w-3.5" aria-hidden="true" /> PULSE PHARMACY
              </span>
              <SimulatedBadge label="DEMO — NO LIVE INVENTORY" />
            </div>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">
              Medicines, E-Rx Continuity &amp; Pharmacies
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              No prescription is validated and no stock count is live. Real pharmacy ordering requires licensed partner drug-license verification and API integration.
            </p>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <PharmacyRxIllustration className="h-32 w-full max-w-[230px] sm:h-36" />
          </div>
        </div>
      </section>

      {/* 4-Step Prescription Workflow */}
      <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {['1. Select Sample E-Rx', '2. Patient Consent Share', '3. Pharmacist Validation (Partner)', '4. Pickup or Delivery (Planned)'].map((st) => (
          <li key={st} className="pr-theme-band rounded-2xl border p-3.5 text-xs font-semibold">{st}</li>
        ))}
      </ol>

      <div className="relative max-w-lg">
        <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 opacity-60" aria-hidden="true" />
        <label htmlFor="pv-med-search" className="sr-only">Search sample medicines</label>
        <input id="pv-med-search" className="input-field pl-9" value={medSearch} onChange={(e) => setMedSearch(e.target.value)} placeholder="Search placeholder medicine entries..." />
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {items.map((m) => (
          <div key={m.id} className="card flex flex-col justify-between border-t-4 border-t-domain-pharmacy p-5">
            <div>
              <span className="badge border border-slate-300 bg-slate-100 text-slate-700">{m.stock}</span>
              <h2 className="mt-2.5 text-base font-bold">{m.name}</h2>
              <p className="text-xs opacity-85">{m.form}</p>
              <p className="mt-2 text-xs font-semibold text-domain-pharmacy-text">{m.pharmacy}</p>
            </div>
            <button
              type="button"
              onClick={() => setRefills((p) => ({ ...p, [m.id]: !p[m.id] }))}
              className={`mt-4 w-full text-xs ${refills[m.id] ? 'btn-soft-pharmacy' : 'btn-pharmacy'}`}
            >
              <RefreshCcw className="h-3.5 w-3.5" aria-hidden="true" />
              {refills[m.id] ? 'Refill Requested (Demo Only)' : 'Preview Refill Request'}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

export function AffordExperience() {
  const [proc, setProc] = useState('cardiac_eval');
  const estimates = {
    cardiac_eval: { label: 'Initial ER Cardiac Evaluation', range: '₹4,000 – ₹12,000 (Est.)', parts: [['ER & Consult', 25], ['Diagnostics (ECG/Labs)', 40], ['Observation & Meds', 35]] },
    maternity_pkg: { label: 'Planned Maternity Stay', range: '₹35,000 – ₹90,000 (Est.)', parts: [['Room & Nursing', 40], ['Procedure & OT', 42], ['Meds & Lab', 18]] },
    ortho_consult: { label: 'Fracture Imaging & Cast', range: '₹2,500 – ₹8,500 (Est.)', parts: [['Consult', 20], ['X-Ray / Imaging', 45], ['Splint / Cast & Meds', 35]] },
  };
  const active = estimates[proc];

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-domain-afford-border bg-gradient-to-br from-domain-afford-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-afford-border bg-white text-domain-afford-text">
                <ReceiptIndianRupee className="h-3.5 w-3.5" aria-hidden="true" /> PULSE AFFORD
              </span>
              <SimulatedBadge label="ILLUSTRATIVE ESTIMATES ONLY" />
            </div>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">
              Cost Transparency &amp; Scheme Guidance
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              <strong>Emergency care is never delayed by cost checking.</strong> Figures below are illustrative UI ranges — never guaranteed prices or confirmed insurance coverage.
            </p>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <AffordLedgerIllustration className="h-32 w-full max-w-[230px] sm:h-36" />
          </div>
        </div>
      </section>

      <div className="card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold">COST CHECK — Itemised Estimate Breakdown (Demo)</h2>
            <p className="text-xs opacity-80">Compare illustrative proportional splits before planned care.</p>
          </div>
          <select aria-label="Select illustrative procedure" className="input-field w-auto text-xs" value={proc} onChange={(e) => setProc(e.target.value)}>
            <option value="cardiac_eval">Initial ER Cardiac Evaluation</option>
            <option value="maternity_pkg">Planned Maternity Stay</option>
            <option value="ortho_consult">Fracture Imaging &amp; Cast</option>
          </select>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <MetricCard domain="afford" label={active.label} value={active.range} sub="Estimate only — not a hospital quote" icon={ReceiptIndianRupee} />
          <div className="pr-theme-band space-y-2.5 rounded-2xl border p-4">
            {active.parts.map(([label, pct]) => (
              <div key={label}>
                <div className="mb-1 flex justify-between text-xs font-semibold"><span>{label}</span><span className="tabular-nums">{pct}%</span></div>
                <div className="h-2 overflow-hidden rounded-full bg-white">
                  <div className="h-full rounded-full bg-domain-afford" style={{ width: `${pct}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {[
          { title: 'PM-JAY (Ayushman Bharat)', desc: 'Central scheme eligibility verification requires official NHA API integration.', badge: 'EXTERNAL API REQUIRED' },
          { title: 'Telangana Aarogyasri', desc: 'Empanelled hospital discovery and pre-auth depend on official state datasets.', badge: 'EXTERNAL API REQUIRED' },
          { title: 'Private / Employer Insurance', desc: 'Policy wallet, cashless desk queries, and claim tracking are planned for Phase 8.', badge: 'PLANNED' },
        ].map((sc) => (
          <div key={sc.title} className="card p-5">
            <span className="badge border border-slate-300 bg-slate-100 text-slate-700">{sc.badge}</span>
            <h3 className="mt-3 text-base font-bold">{sc.title}</h3>
            <p className="mt-1.5 text-xs leading-relaxed opacity-85">{sc.desc}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

export function PassBridgeExperience() {
  const [ttl, setTtl] = useState('15m');
  const [revoked, setRevoked] = useState(false);
  const [filterCat, setFilterCat] = useState('All');

  const records = [
    { date: '18 Dec 2026', title: 'Sample Discharge Summary (Placeholder)', cat: 'Discharge', status: 'Sample' },
    { date: '12 Dec 2026', title: 'Sample Lab Report Metadata', cat: 'Lab Reports', status: 'Sample' },
    { date: '05 Dec 2026', title: 'Sample E-Prescription', cat: 'Prescriptions', status: 'Demo Only' },
  ].filter((r) => filterCat === 'All' || r.cat === filterCat);

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-domain-records-border bg-gradient-to-br from-domain-records-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-records-border bg-white text-domain-records-text">
                <FileText className="h-3.5 w-3.5" aria-hidden="true" /> PULSE PASS / BRIDGE
              </span>
              <SimulatedBadge label="CONCEPT — NO PHI IN QR/URL" />
            </div>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">
              Medical Records Timeline &amp; Consent Vault
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              Privacy-first record architecture combining chronological timeline, revocable consent, audit trail, expiring QR sharing concept, and ER handover packets.
            </p>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <PassBridgeIllustration className="h-32 w-full max-w-[230px] sm:h-36" />
          </div>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-12">
        <div className="card space-y-4 p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold">Record Categories &amp; Timeline</h2>
            <div className="flex flex-wrap gap-1.5">
              {['All', 'Prescriptions', 'Lab Reports', 'Discharge'].map((c) => (
                <button
                  key={c}
                  type="button"
                  aria-pressed={filterCat === c}
                  onClick={() => setFilterCat(c)}
                  className={`min-h-[34px] rounded-full border px-3 text-[11px] font-semibold ${
                    filterCat === c ? 'border-domain-records-text bg-domain-records-text text-white' : 'border-domain-records-border bg-white text-domain-records-text'
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>

          <ol className="space-y-3 border-l-2 border-domain-records-border pl-4">
            {records.map((r) => (
              <li key={r.title} className="rounded-xl border border-slate-200 bg-white p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-semibold text-domain-records-text">{r.date}</span>
                  <SimulatedBadge label={r.status} />
                </div>
                <div className="mt-1 font-bold">{r.title}</div>
                <div className="text-[11px] opacity-80">Category: {r.cat} · Encrypted object storage pending (Phase 5)</div>
              </li>
            ))}
          </ol>

          <div className="rounded-xl border border-dashed border-domain-records-border bg-domain-records-soft/60 p-3.5 text-xs">
            <strong>Upload Status:</strong> Prototype picker keeps files in browser memory only — never uploaded externally.
          </div>
        </div>

        <div className="space-y-4 lg:col-span-5">
          <div className="card space-y-3 p-5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <h2 className="flex items-center gap-1.5 text-sm font-bold">
                <QrCode className="h-4 w-4 text-domain-records" aria-hidden="true" /> Expiring Emergency QR (Concept)
              </h2>
              <span className={`badge border ${revoked ? 'border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text' : 'border-slate-300 bg-slate-100 text-slate-700'}`}>
                {revoked ? 'REVOKED' : `TTL: ${ttl}`}
              </span>
            </div>
            <div className="flex items-center gap-3 rounded-xl border border-domain-records-border bg-domain-records-soft/50 p-3">
              <div className={`flex h-16 w-16 shrink-0 items-center justify-center rounded-xl border bg-white ${revoked ? 'opacity-30' : ''}`}>
                <QrCode className="h-10 w-10 text-domain-records-text" aria-hidden="true" />
              </div>
              <p className="text-[11px] leading-snug">
                Opaque token concept only — <strong>no health data stored in QR or URL</strong>. Requires authenticated scan and audit log in production.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {['15m', '2h', '24h'].map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => { setTtl(t); setRevoked(false); }}
                  className={`min-h-[34px] rounded-lg border px-3 font-semibold ${ttl === t && !revoked ? 'border-domain-records-text bg-domain-records-text text-white' : 'border-slate-300 bg-white'}`}
                >
                  {t}
                </button>
              ))}
              <button type="button" onClick={() => setRevoked(true)} className="btn-soft-emergency px-3 py-1.5 text-xs">
                Revoke Now
              </button>
            </div>
          </div>

          <div className="card space-y-2 p-5 text-xs">
            <h2 className="flex items-center gap-1.5 text-sm font-bold">
              <Lock className="h-4 w-4 text-domain-records" aria-hidden="true" /> Access Audit Trail (Backend API Exists)
            </h2>
            <div className="rounded-lg bg-slate-50 p-2.5 text-[11px]">
              <strong>record.read</strong> · actor: patient (self) · Outcome: success · No PHI logged
            </div>
            <div className="rounded-lg bg-slate-50 p-2.5 text-[11px]">
              <strong>consent.api</strong> · UI wiring planned in Phase 2
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function FamilyExperience({ compact = false }) {
  const [perms, setPerms] = useState({
    spouse: { emergency: true, location: true, appointments: true, docs: false },
    brother: { emergency: true, location: false, appointments: false, docs: false },
  });

  const toggle = (member, key) => {
    setPerms((p) => ({ ...p, [member]: { ...p[member], [key]: !p[member][key] } }));
  };

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-domain-family-border bg-gradient-to-br from-domain-family-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-family-border bg-white text-domain-family-text">
                <Users className="h-3.5 w-3.5" aria-hidden="true" /> PULSE FAMILY · CAREGIVER
              </span>
              <SimulatedBadge label="SIMULATED CIRCLE" />
            </div>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">
              Family Circle &amp; Consent Permissions
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              Relationship-focused coordination hub for invited caregivers, granular permission control, instant revocation, and consent-based WhatsApp alerts.
            </p>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <FamilyCircleIllustration className="h-32 w-full max-w-[230px] sm:h-36" />
          </div>
        </div>
      </section>

      <div className={compact ? 'space-y-4' : 'grid gap-5 md:grid-cols-2'}>
        {[
          { id: 'spouse', name: 'Sample Caregiver A (Spouse)', initials: 'CA', role: 'Primary Caregiver (Demo)' },
          { id: 'brother', name: 'Sample Caregiver B (Sibling)', initials: 'CB', role: 'Emergency Contact (Demo)' },
        ].map((m) => (
          <div key={m.id} className="card space-y-3 p-5">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-domain-family text-sm font-bold text-white">{m.initials}</div>
              <div>
                <h2 className="text-sm font-bold">{m.name}</h2>
                <p className="text-xs opacity-80">{m.role}</p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              {[
                ['emergency', 'Emergency Alerts'],
                ['location', 'Location w/ Consent'],
                ['appointments', 'Appointments'],
                ['docs', 'Documents'],
              ].map(([k, lbl]) => {
                const on = perms[m.id][k];
                return (
                  <button
                    key={k}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggle(m.id, k)}
                    className={`flex min-h-[40px] items-center justify-between rounded-xl border px-3 text-left text-[11px] font-semibold transition ${
                      on ? 'border-domain-family bg-domain-family-soft text-domain-family-text' : 'border-slate-200 bg-slate-50 text-slate-600'
                    }`}
                  >
                    <span>{lbl}</span>
                    {on && <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      <WhatsAppAlertCard compact={compact} />

      <div className="pr-theme-band flex flex-wrap items-center justify-between gap-2 rounded-2xl border px-4 py-3 text-xs">
        <span className="inline-flex items-center gap-2 font-semibold">
          <ShieldCheck className="h-4 w-4 text-domain-family" aria-hidden="true" />
          Individual Family Accounts &amp; Invite Revocation require Phase 5 backend roles.
        </span>
        <span className="badge border border-slate-300 bg-slate-100 text-slate-700">PLANNED</span>
      </div>
    </div>
  );
}
