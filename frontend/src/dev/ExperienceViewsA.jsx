import React, { useState } from 'react';
import {
  Activity,
  Ambulance,
  Baby,
  BedDouble,
  Building2,
  Calendar,
  Car,
  CheckCircle2,
  Clock,
  Droplets,
  Flame,
  HeartPulse,
  MapPin,
  PhoneCall,
  Search,
  ShieldAlert,
  Stethoscope,
  Users,
  Wind,
  Wrench,
  Brain,
} from 'lucide-react';
import {
  CapacityBar,
  OccupancyRing,
  ScoreBar,
  SegmentedBedStrip,
} from '../components/ui/CapacityVisuals';
import {
  AcceptanceBadge,
  NotDispatchedBadge,
  SimulatedBadge,
  VerifiedBadge,
} from '../components/StatusBadge';
import {
  CapacityBedIllustration,
  EmergencyPulseIllustration,
  HospitalReadinessIllustration,
  PathCorridorIllustration,
} from './DomainIllustrations';

const EMG_CATEGORIES = [
  { id: 'cardiac', label: 'Cardiac', icon: HeartPulse },
  { id: 'trauma', label: 'Accident / Trauma', icon: Car },
  { id: 'breathing', label: 'Breathing', icon: Wind },
  { id: 'stroke', label: 'Stroke Signs', icon: Brain },
  { id: 'maternity', label: 'Maternity', icon: Baby },
  { id: 'burns', label: 'Burns', icon: Flame },
];

export function EmergencyExperience({ offlineMode, syncLabel }) {
  const [cat, setCat] = useState('cardiac');
  const [urgency, setUrgency] = useState('');
  const [reqStage, setReqStage] = useState('pending'); // 'not_dispatched' | 'pending' | 'accepted'

  return (
    <div className="space-y-6">
      {/* Calm Urgent Hero with custom SVG pulse illustration */}
      <section className="rounded-3xl border border-domain-emergency-border bg-gradient-to-br from-domain-emergency-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-emergency-border bg-white text-domain-emergency-text">
                <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" /> PULSE EMERGENCY
              </span>
              <SimulatedBadge label="SIMULATED DEMO" />
              <span className={`badge border ${offlineMode ? 'border-domain-route-border bg-domain-route-soft text-domain-route-text' : 'border-slate-300 bg-slate-100 text-slate-700'}`}>
                Sync: {syncLabel}
              </span>
            </div>
            <h1 className="font-display text-2xl font-extrabold leading-tight sm:text-4xl">
              Emergency Help. Every Second Counts.
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              Do not delay urgent medical care completing forms. Payment, insurance, and scheduling are <strong>never</strong> required to request emergency help.
            </p>
            <div className="flex flex-col gap-2.5 pt-1 sm:flex-row sm:flex-wrap">
              <a href="tel:112" className="btn-emergency px-6 py-3 text-sm">
                <PhoneCall className="h-4 w-4" aria-hidden="true" /> Call 112 Immediately
              </a>
              <button
                type="button"
                onClick={() => setReqStage((s) => (s === 'not_dispatched' ? 'pending' : s === 'pending' ? 'accepted' : 'not_dispatched'))}
                className="btn-soft-emergency text-xs"
              >
                Preview Status: {reqStage === 'not_dispatched' ? 'NOT DISPATCHED' : reqStage === 'pending' ? 'PENDING' : 'ACCEPTED'}
              </button>
            </div>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <EmergencyPulseIllustration className="h-32 w-full max-w-[230px] sm:h-36" />
          </div>
        </div>
      </section>

      {/* Honest Emergency Flow Step Rail */}
      <ol aria-label="Emergency coordination stages" className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {[
          { step: '1', label: 'SOS / 112', state: 'Ready' },
          { step: '2', label: 'Request', state: offlineMode ? 'NOT SENT' : 'Demo Form' },
          { step: '3', label: 'Ambulance', state: 'NOT DISPATCHED' },
          { step: '4', label: 'Match', state: 'SIMULATED' },
          { step: '5', label: 'Hospital', state: reqStage === 'accepted' ? 'ACCEPTED (Sim)' : 'PENDING' },
          { step: '6', label: 'Family & ER', state: 'Handover Ready' },
        ].map((s) => (
          <li key={s.step} className="card p-3 text-xs">
            <span className="font-mono text-[11px] font-bold text-domain-emergency-text">0{s.step}</span>
            <div className="mt-0.5 font-bold">{s.label}</div>
            <div className="text-[11px] opacity-80">{s.state}</div>
          </li>
        ))}
      </ol>

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left: Calm Fast Intake */}
        <div className="card space-y-5 p-5 lg:col-span-5">
          <div>
            <h2 className="text-base font-bold">1. Emergency Category</h2>
            <p className="text-xs opacity-80">Icon tiles keep selection fast under stress.</p>
            <div className="mt-3 grid grid-cols-2 gap-2">
              {EMG_CATEGORIES.map((c) => {
                const active = cat === c.id;
                const Icon = c.icon;
                return (
                  <button
                    key={c.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setCat(c.id)}
                    className={`flex min-h-[50px] items-center gap-2 rounded-xl border px-3 py-2 text-left text-xs font-semibold transition ${
                      active
                        ? 'border-domain-emergency bg-domain-emergency-soft text-domain-emergency-text shadow-soft'
                        : 'border-slate-200 bg-white text-slate-700 hover:border-domain-emergency-border'
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{c.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label htmlFor="pv-emg-loc" className="label-text">Pickup Location (Hyderabad Demo Preset)</label>
            <input id="pv-emg-loc" className="input-field" defaultValue="Punjagutta Circle, Central Hyderabad (Demo)" />
          </div>

          <div>
            <div className="text-[11px] font-bold uppercase tracking-wide opacity-80">
              Self-Reported Urgency (Optional — Non-Diagnostic)
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              {['Severe', 'Moderate', 'Life-Threatening'].map((u) => (
                <button
                  key={u}
                  type="button"
                  aria-pressed={urgency === u}
                  onClick={() => setUrgency(urgency === u ? '' : u)}
                  className={`min-h-[38px] rounded-full border px-3 text-xs font-semibold transition ${
                    urgency === u
                      ? 'border-domain-emergency bg-domain-emergency text-white'
                      : 'border-domain-emergency-border bg-white text-domain-emergency-text'
                  }`}
                >
                  {u}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-[11px] opacity-85">
              Self-reported context does <strong>not</strong> diagnose or change hospital rankings.
              {urgency === 'Life-Threatening' && ' Call 112 immediately right now.'}
            </p>
          </div>
        </div>

        {/* Right: Matching, Status, Handover & Family Alert */}
        <div className="space-y-4 lg:col-span-7">
          <div className="card border-l-4 border-l-domain-hospital p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="badge border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text">
                    #1 Clinically Suitable Match (Sim)
                  </span>
                  {reqStage === 'accepted' ? (
                    <AcceptanceBadge status="Accepted (Simulated Demo)" />
                  ) : reqStage === 'pending' ? (
                    <AcceptanceBadge status="Pending Hospital Confirmation" />
                  ) : (
                    <NotDispatchedBadge label="NOT DISPATCHED" />
                  )}
                </div>
                <h3 className="mt-2 text-lg font-bold">Pulse Demo Cardiac &amp; Trauma Centre</h3>
                <p className="text-xs opacity-85">Banjara Hills · Est. ~11 min (OSRM estimate, no live traffic)</p>
              </div>
              <div className="rounded-2xl bg-domain-hospital-soft px-3.5 py-2 text-center">
                <div className="font-display text-2xl font-extrabold tabular-nums text-domain-hospital-text">91</div>
                <div className="text-[11px] font-bold uppercase text-domain-hospital-text">Fit / 100</div>
              </div>
            </div>

            <div className="mt-4 grid gap-2.5 sm:grid-cols-3">
              <ScoreBar domain="hospital" label="Speciality" value={28} max={30} />
              <ScoreBar domain="records" label="Equipment" value={18} max={20} />
              <ScoreBar domain="capacity" label="Capacity" value={15} max={18} />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="card p-4 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold">ER Handover Summary (BRIDGE)</span>
                <SimulatedBadge label="Draft" />
              </div>
              <p className="mt-2 opacity-90">
                Category: <strong className="capitalize">{cat}</strong> · Allergies: Verify verbally · Transport: Pending choice.
              </p>
            </div>
            <div className="card p-4 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold">Family Circle Notification</span>
                <span className="badge border border-slate-300 bg-slate-100 text-slate-700">In-App Demo</span>
              </div>
              <p className="mt-2 opacity-90">
                WhatsApp alerts: <strong>DEMO / NOT CONNECTED</strong>. No real message sent.
              </p>
            </div>
          </div>

          <div className="pr-theme-band flex flex-wrap items-center justify-between gap-2 rounded-2xl border px-4 py-3 text-xs">
            <span className="flex items-center gap-2 font-semibold">
              <Droplets className="h-4 w-4 text-domain-emergency" aria-hidden="true" />
              BLOOD Availability: Partner API required (never guessed)
            </span>
            <span className="badge border border-slate-300 bg-slate-100 text-slate-700">PLANNED</span>
          </div>
        </div>
      </div>
    </div>
  );
}

export function PathExperience({ offlineMode }) {
  const [mode, setMode] = useState('scheduled'); // 'emergency' | 'scheduled'
  const [routeChoice, setRouteChoice] = useState('fastest');
  const [bookingState, setBookingState] = useState('draft'); // 'draft' | 'requested' | 'cancelled'
  const [vehTier, setVehTier] = useState('ALS');
  const estFare = vehTier === 'ALS' ? '₹2,400 – ₹3,100' : vehTier === 'BLS' ? '₹1,400 – ₹1,900' : '₹900 – ₹1,200';

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-domain-route-border bg-gradient-to-br from-domain-route-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-route-border bg-white text-domain-route-text">
                <Ambulance className="h-3.5 w-3.5" aria-hidden="true" /> PULSE PATH
              </span>
              <NotDispatchedBadge />
              <SimulatedBadge label="NO LIVE TRAFFIC" />
            </div>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">
              Ambulance Routes &amp; Scheduled Transport
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              Separate emergency dispatch guidance from <strong>Plan &amp; Book: Scheduled Ambulance</strong>. Route calculations are OSRM estimates only — never live traffic.
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                aria-pressed={mode === 'scheduled'}
                onClick={() => setMode('scheduled')}
                className={mode === 'scheduled' ? 'btn-route text-xs' : 'btn-secondary text-xs'}
              >
                <Calendar className="h-4 w-4" aria-hidden="true" /> Plan &amp; Book: Scheduled Ambulance
              </button>
              <button
                type="button"
                aria-pressed={mode === 'emergency'}
                onClick={() => setMode('emergency')}
                className={mode === 'emergency' ? 'btn-route text-xs' : 'btn-secondary text-xs'}
              >
                <MapPin className="h-4 w-4" aria-hidden="true" /> Emergency Corridor Estimate
              </button>
            </div>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <PathCorridorIllustration className="h-32 w-full max-w-[250px] sm:h-36" />
          </div>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-12">
        {/* ONE purposeful route visual (never repeated!) */}
        <div className="card space-y-4 p-5 lg:col-span-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold">Route Corridor Comparison (Estimate)</h2>
            <span className="badge border border-domain-route-border bg-domain-route-soft text-domain-route-text">
              OSRM Est. · No Live Traffic
            </span>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              aria-pressed={routeChoice === 'fastest'}
              onClick={() => setRouteChoice('fastest')}
              className={`rounded-xl border p-3 text-left text-xs transition ${
                routeChoice === 'fastest'
                  ? 'border-domain-route bg-domain-route-soft text-domain-route-text font-bold'
                  : 'border-slate-200 bg-white'
              }`}
            >
              <div>Fastest Corridor (Est.)</div>
              <div className="mt-1 font-display text-lg tabular-nums">~11 min</div>
              <div className="text-[11px] font-normal opacity-80">6.4 km · via Banjara Hills Rd</div>
            </button>
            <button
              type="button"
              aria-pressed={routeChoice === 'shortest'}
              onClick={() => setRouteChoice('shortest')}
              className={`rounded-xl border p-3 text-left text-xs transition ${
                routeChoice === 'shortest'
                  ? 'border-domain-route bg-domain-route-soft text-domain-route-text font-bold'
                  : 'border-slate-200 bg-white'
              }`}
            >
              <div>Shortest Distance (Est.)</div>
              <div className="mt-1 font-display text-lg tabular-nums">~14 min</div>
              <div className="text-[11px] font-normal opacity-80">5.8 km · inner road est.</div>
            </button>
          </div>

          <div className="pr-theme-band rounded-2xl border p-4 text-xs">
            <div className="font-bold">Pickup → Destination</div>
            <p className="mt-1">Punjagutta Circle (Demo) → Pulse Demo Cardiac Centre (Banjara Hills)</p>
            <p className="mt-2 text-[11px] opacity-85">
              Dynamic rerouting and live ambulance GPS require an external traffic/telemetry partner (not connected).
            </p>
          </div>
        </div>

        {/* Right: Scheduled Ambulance Booking Workflow (or Emergency Corridor Status) */}
        <div className="card space-y-4 p-5 lg:col-span-6">
          {mode === 'scheduled' ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold">Scheduled Ambulance Booking (Plan &amp; Book)</h2>
                <SimulatedBadge label="NOT YET IN BACKEND" />
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="pv-amb-date" className="label-text">Advance Date &amp; Time</label>
                  <input id="pv-amb-date" type="datetime-local" className="input-field text-xs" defaultValue="2026-12-24T10:30" />
                </div>
                <div>
                  <label htmlFor="pv-amb-tier" className="label-text">Vehicle &amp; Support</label>
                  <select id="pv-amb-tier" className="input-field text-xs" value={vehTier} onChange={(e) => setVehTier(e.target.value)}>
                    <option value="ALS">ALS (Oxygen + Monitor) — Est.</option>
                    <option value="BLS">BLS (Stretcher + EMT) — Est.</option>
                    <option value="PTV">Wheelchair / Discharge Van — Est.</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-domain-afford-border bg-domain-afford-soft p-3.5 text-xs text-domain-afford-text">
                <div>
                  <div className="font-bold">Illustrative Fare Estimate (Not Final Quote)</div>
                  <div className="text-[11px]">Final price requires licensed operator confirmation.</div>
                </div>
                <span className="font-display text-lg font-extrabold tabular-nums">{estFare}</span>
              </div>

              {bookingState === 'draft' && (
                <button type="button" onClick={() => setBookingState('requested')} className="btn-route w-full text-xs">
                  {offlineMode ? 'Queue Demo Request (NOT SENT)' : 'Submit Demo Booking Request'}
                </button>
              )}

              {bookingState === 'requested' && (
                <div className="space-y-3 rounded-xl border border-domain-route-border bg-domain-route-soft p-3.5 text-xs text-domain-route-text">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong>Status: REQUESTED — Awaiting Provider Confirmation</strong>
                    <NotDispatchedBadge label="NOT DISPATCHED" />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" onClick={() => setBookingState('draft')} className="btn-secondary px-3 py-1.5 text-xs">
                      Reschedule (Demo)
                    </button>
                    <button type="button" onClick={() => setBookingState('cancelled')} className="btn-soft-emergency px-3 py-1.5 text-xs">
                      Cancel Booking
                    </button>
                  </div>
                </div>
              )}

              {bookingState === 'cancelled' && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-300 bg-slate-100 p-3 text-xs text-slate-700">
                  <span>Demo booking cancelled locally.</span>
                  <button type="button" onClick={() => setBookingState('draft')} className="font-bold underline">Start New Draft</button>
                </div>
              )}
            </>
          ) : (
            <div className="space-y-3">
              <h2 className="text-base font-bold">Emergency Dispatch Stage Rail (Honest Demo)</h2>
              {[
                '1. Request submitted (NOT DISPATCHED)',
                '2. Awaiting confirmation (NOT DISPATCHED)',
                '3. Ambulance assigned (Simulated Demo)',
                '4. En route to pickup (Simulated Demo)',
                '5. Patient picked up (Simulated Demo)',
                '6. Arrived at hospital (Simulated Demo)',
              ].map((st, idx) => (
                <div
                  key={st}
                  className={`flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-xs ${
                    idx === 0 ? 'border-domain-route bg-domain-route-soft font-bold text-domain-route-text' : 'border-slate-200 bg-white opacity-80'
                  }`}
                >
                  <span>{st}</span>
                  {idx === 0 && <Clock className="h-4 w-4" aria-hidden="true" />}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function ReadyExperience() {
  const [q, setQ] = useState('');
  const [icuOnly, setIcuOnly] = useState(false);

  const facilities = [
    { name: 'Pulse Demo Heart & Trauma Centre', area: 'Banjara Hills', tier: 'Tertiary Cardiac / Trauma', status: 'Simulated', beds: 28, bt: 60, icu: 8, it: 20, er: 4, et: 12, docs: 14, specs: ['Cardiology', 'Cath Lab', 'Trauma'], blood: 'Partner Needed', updated: 'Sample ts' },
    { name: 'Hyderabad Demo Multi-Care Hospital', area: 'Gachibowli', tier: 'Multi-Speciality', status: 'Simulated', beds: 36, bt: 80, icu: 11, it: 24, er: 6, et: 14, docs: 18, specs: ['Neurology', 'ICU', 'Burns'], blood: 'Partner Needed', updated: 'Sample ts' },
    { name: 'Secunderabad Demo Clinic & ER', area: 'Secunderabad', tier: 'Stabilization Clinic', status: 'Simulated', beds: 6, bt: 15, icu: 0, it: 0, er: 2, et: 4, docs: 4, specs: ['Basic ER', 'Stabilization'], blood: 'Unavailable', updated: 'Sample ts' },
  ].filter((h) => {
    const matchQ = !q.trim() || h.name.toLowerCase().includes(q.toLowerCase()) || h.area.toLowerCase().includes(q.toLowerCase());
    return matchQ && (!icuOnly || h.icu > 0);
  });

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-domain-hospital-border bg-gradient-to-br from-domain-hospital-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-hospital-border bg-white text-domain-hospital-text">
                <Building2 className="h-3.5 w-3.5" aria-hidden="true" /> PULSE READY
              </span>
              <SimulatedBadge label="ALL 8 FACILITIES SIMULATED" />
              <VerifiedBadge label="Verified Style Example" />
            </div>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">
              Hospital Discovery &amp; Emergency Readiness
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              Structured architectural catalog displaying specialties, emergency equipment, freshness timestamps, and clear Verified vs Simulated states.
            </p>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <HospitalReadinessIllustration className="h-32 w-full max-w-[230px] sm:h-36" />
          </div>
        </div>
      </section>

      {/* Filter Bar */}
      <div className="pr-theme-band flex flex-wrap items-center gap-3 rounded-2xl border p-4">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 opacity-60" aria-hidden="true" />
          <label htmlFor="pv-ready-search" className="sr-only">Search demo facilities</label>
          <input id="pv-ready-search" className="input-field pl-9" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search facility or Hyderabad area..." />
        </div>
        <button
          type="button"
          aria-pressed={icuOnly}
          onClick={() => setIcuOnly((v) => !v)}
          className={icuOnly ? 'btn-capacity text-xs' : 'btn-secondary text-xs'}
        >
          ICU Reported Open Only
        </button>
      </div>

      {/* Wide Architectural Facility Cards */}
      <div className="space-y-4">
        {facilities.map((h) => (
          <article key={h.name} className="card overflow-hidden border-t-4 border-t-domain-hospital">
            <div className="grid gap-4 p-5 lg:grid-cols-12 lg:items-center">
              <div className="space-y-2 lg:col-span-5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[11px] font-bold uppercase tracking-wide text-domain-hospital-text">{h.area} · Hyderabad (Demo)</span>
                  <SimulatedBadge label={h.status} />
                </div>
                <h2 className="text-lg font-bold">{h.name}</h2>
                <p className="text-xs opacity-85">{h.tier}</p>
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {h.specs.map((sp) => (
                    <span key={sp} className="badge border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text">{sp}</span>
                  ))}
                  <span className="badge border border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text">
                    <Droplets className="h-3 w-3" aria-hidden="true" /> Blood: {h.blood}
                  </span>
                </div>
              </div>
              <div className="lg:col-span-5">
                <SegmentedBedStrip beds={h.beds} bedsTotal={h.bt} icu={h.icu} icuTotal={h.it} er={h.er} erTotal={h.et} doctors={h.docs} />
                <div className="mt-2 text-[11px] opacity-80">Freshness: Simulated demo record · Contact numbers omitted until verified</div>
              </div>
              <div className="flex flex-col gap-2 lg:col-span-2 lg:items-end">
                <span className="text-[11px] font-semibold text-domain-hospital-text">ER Readiness: Demo</span>
                <span className="badge border border-slate-300 bg-slate-100 text-slate-700">Not Verified Live</span>
              </div>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}

export function CapacityExperience() {
  const [dept, setDept] = useState('All');
  const depts = [
    { name: 'Cardiology', open: 10, total: 18, vents: 4, equip: 'Cath Lab: Active (Sim)' },
    { name: 'Trauma & Ortho', open: 9, total: 20, vents: 2, equip: 'CT Scanner: Active (Sim)' },
    { name: 'Maternity', open: 6, total: 12, vents: 0, equip: 'NICU: Active (Sim)' },
    { name: 'Neurology', open: 3, total: 10, vents: 2, equip: 'MRI: Maintenance (Sim)' },
  ];
  const visible = dept === 'All' ? depts : depts.filter((d) => d.name === dept);

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-domain-capacity-border bg-gradient-to-br from-domain-capacity-soft via-white to-white p-5 shadow-card sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-domain-capacity-border bg-white text-domain-capacity-text">
                <BedDouble className="h-3.5 w-3.5" aria-hidden="true" /> PULSE CAPACITY
              </span>
              <SimulatedBadge label="SIMULATED OCCUPANCY" />
            </div>
            <h1 className="font-display text-2xl font-extrabold sm:text-3xl">
              Bed, Equipment &amp; Staff Capacity Command
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed">
              Analytics-first operations layout surfacing open beds, ICU/ER load, ventilators, department breakdowns, and staffing (`doctors`, `nurses`, `specialists`).
            </p>
          </div>
          <div className="flex justify-center lg:shrink-0">
            <CapacityBedIllustration className="h-32 w-full max-w-[230px] sm:h-36" />
          </div>
        </div>
      </section>

      {/* 3 Big Occupancy Rings */}
      <div className="grid gap-4 md:grid-cols-3">
        <div className="card p-5"><OccupancyRing size={76} strokeWidth={7} domain="capacity" value={28} total={60} label="General Beds Open" sublabel="Simulated · Not live" /></div>
        <div className="card p-5"><OccupancyRing size={76} strokeWidth={7} domain="hospital" value={8} total={20} label="ICU Beds Open" sublabel="Simulated · Not live" /></div>
        <div className="card p-5"><OccupancyRing size={76} strokeWidth={7} domain="emergency" value={4} total={12} label="ER Bays Open" sublabel="Simulated · Not live" /></div>
      </div>

      <div className="grid gap-5 lg:grid-cols-12">
        <div className="card space-y-4 p-5 lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold">Department Capacity Breakdown (Simulated)</h2>
            <div className="flex flex-wrap gap-1.5">
              {['All', ...depts.map((d) => d.name)].map((n) => (
                <button
                  key={n}
                  type="button"
                  aria-pressed={dept === n}
                  onClick={() => setDept(n)}
                  className={`min-h-[34px] rounded-full border px-3 text-[11px] font-semibold ${
                    dept === n ? 'border-domain-capacity bg-domain-capacity text-white' : 'border-domain-capacity-border bg-white text-domain-capacity-text'
                  }`}
                >
                  {n}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-3.5">
            {visible.map((d) => (
              <div key={d.name} className="rounded-xl border border-domain-capacity-border/70 bg-domain-capacity-soft/40 p-3.5">
                <CapacityBar domain="capacity" label={d.name} value={d.open} total={d.total} />
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] opacity-85">
                  <span className="inline-flex items-center gap-1"><Wrench className="h-3 w-3" aria-hidden="true" /> {d.equip}</span>
                  <span>Ventilators open (sim): <strong>{d.vents}</strong></span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card space-y-3 p-5 lg:col-span-4">
          <h2 className="text-base font-bold">On-Duty Staff (Store Schema)</h2>
          <p className="text-[11px] opacity-80">Reflects real fields in <code>store.json</code> (currently simulated).</p>
          {[
            { label: 'Doctors on Duty', val: 14, icon: Stethoscope, cls: 'bg-domain-doctor-soft text-domain-doctor-text border-domain-doctor-border' },
            { label: 'Nurses on Duty', val: 38, icon: Users, cls: 'bg-domain-family-soft text-domain-family-text border-domain-family-border' },
            { label: 'Specialists Available', val: 6, icon: Activity, cls: 'bg-domain-hospital-soft text-domain-hospital-text border-domain-hospital-border' },
          ].map((s) => (
            <div key={s.label} className={`flex items-center justify-between rounded-xl border p-3.5 ${s.cls}`}>
              <span className="inline-flex items-center gap-2 text-xs font-semibold">
                <s.icon className="h-4 w-4" aria-hidden="true" /> {s.label}
              </span>
              <span className="font-display text-2xl font-extrabold tabular-nums">{s.val}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
