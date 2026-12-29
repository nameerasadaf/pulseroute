import React, { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Ambulance,
  Car,
  CheckCircle2,
  Lock,
  MapPin,
  Navigation,
  Pause,
  PhoneCall,
  Play,
  RotateCcw,
  ShieldAlert,
  UserCheck,
} from 'lucide-react';
import { AMBULANCE_STAGES, HYDERABAD_PRESETS } from '../data/demoSeed';
import { useApp } from '../context/AppContext';
import { api } from '../lib/api';
import { getLocationFreshness } from '../lib/locationFreshness';
import LeafletMap from '../components/LeafletMap';
import { SimulatedBadge } from '../components/StatusBadge';
import AccessibleTabs from '../components/AccessibleTabs';
import RequestStatusBanner from '../components/RequestStatusBanner';
import AmbulanceOpsPanel from '../components/AmbulanceOpsPanel';
import { DomainHero } from '../components/DomainVisuals';

const STAGE_LABELS = {
  'Request submitted': 'Request submitted (NOT DISPATCHED)',
  'Awaiting ambulance confirmation': 'Awaiting confirmation (NOT DISPATCHED)',
  'Ambulance assigned': 'Ambulance assigned (Simulated Demo)',
  'Ambulance on the way': 'Ambulance on the way (Simulated Demo)',
  'Patient picked up': 'Patient picked up (Simulated Demo)',
  'Arrived at hospital': 'Arrived at hospital (Simulated Demo)',
};

export default function AmbulancePage() {
  const { store, currentUser, patientLocation, requestAmbulance, advanceAmbulanceStatus, refreshFromBackend, showToast } = useApp();
  const routeState = useLocation().state;
  const canOperate = Boolean(
    currentUser && ['ambulance_operator', 'hospital_admin', 'platform_admin'].includes(currentUser.role)
  );

  const [mode, setMode] = useState('ambulance');
  const [pickupLabel, setPickupLabel] = useState(patientLocation.label);
  const [destId, setDestId] = useState(store.hospitals[1]?.id || 'hosp-hyd-banjara-cardiac');
  const [vehicleType, setVehicleType] = useState('Advanced Life Support (ALS) — Simulated');
  const [requesting, setRequesting] = useState(false);
  const [actionError, setActionError] = useState('');
  const [journeyConfirmed, setJourneyConfirmed] = useState(false);
  const [simPlaying, setSimPlaying] = useState(false);
  const [clockNow, setClockNow] = useState(() => Date.now());

  useEffect(() => {
    const t = setInterval(() => setClockNow(Date.now()), 5000);
    return () => clearInterval(t);
  }, []);

  const activeAmb = store.ambulances[0] || null;
  const activeAmbFreshness = activeAmb ? getLocationFreshness(activeAmb.updated_at, clockNow) : null;

  // Lightweight background sync so patient, hospital, operator & family stay synchronized
  useEffect(() => {
    if (!currentUser || !refreshFromBackend) return undefined;
    const id = setInterval(() => {
      if (document.visibilityState === 'visible' && navigator.onLine) {
        refreshFromBackend().catch(() => {});
      }
    }, 8000);
    return () => clearInterval(id);
  }, [currentUser, refreshFromBackend]);

  // Explicit operator-driven simulated GPS ticker (moves marker pickup -> hospital every 2.5s)
  useEffect(() => {
    if (!simPlaying || !canOperate || !activeAmb?.id) return undefined;
    let cancelled = false;
    const tick = async () => {
      if (cancelled || !navigator.onLine) return;
      try {
        const res = await api.coordSimulateGps(activeAmb.id, { step: 0.16 });
        if (refreshFromBackend) await refreshFromBackend();
        if (res?.progress >= 1.0) {
          setSimPlaying(false);
          if (showToast) showToast('Simulated GPS Arrived', 'Demo marker reached the hospital (not live dispatch).', 'success');
        }
      } catch (err) {
        setSimPlaying(false);
        setActionError(err?.message || 'Simulated GPS step failed.');
      }
    };
    const timer = setInterval(tick, 2500);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [simPlaying, canOperate, activeAmb?.id, refreshFromBackend, showToast]);

  const handleStepGps = async (payload) => {
    if (!activeAmb?.id) return;
    setActionError('');
    try {
      await api.coordSimulateGps(activeAmb.id, payload);
      if (refreshFromBackend) await refreshFromBackend();
    } catch (err) {
      setActionError(err?.message || 'Simulated GPS step failed.');
    }
  };
  const linkedRequest =
    routeState?.submittedRequest ||
    (activeAmb?.emergency_request_id
      ? (store.emergency_requests || []).find((r) => r.id === activeAmb.emergency_request_id)
      : null) ||
    (store.emergency_requests || [])[0] ||
    null;

  const destHospital = activeAmb
    ? store.hospitals.find((h) => h.id === activeAmb.destination_hospital_id)
    : store.hospitals.find((h) => h.id === destId);

  const currentStageIdx = activeAmb ? AMBULANCE_STAGES.indexOf(activeAmb.status) : 0;

  const handleRequest = async (e) => {
    e.preventDefault();
    setActionError('');
    if (!currentUser) {
      setActionError('Please sign in to create a simulated ambulance request. For real dispatch, call 112.');
      return;
    }
    const preset = HYDERABAD_PRESETS.find((p) => p.label === pickupLabel) || patientLocation;
    setRequesting(true);
    try {
      await requestAmbulance({
        pickup_label: preset.label,
        pickup_lat: preset.lat,
        pickup_lng: preset.lng,
        destination_hospital_id: destId,
        vehicle_type: vehicleType,
      });
    } catch (err) {
      setActionError(err?.message || 'Unable to create simulated ambulance request.');
    } finally {
      setRequesting(false);
    }
  };

  const handleAdvanceStage = async (ambId, stage) => {
    setActionError('');
    if (!currentUser) {
      setActionError('Please sign in to update simulated ambulance stages.');
      return;
    }
    try {
      await advanceAmbulanceStatus(ambId, stage);
    } catch (err) {
      setActionError(err?.message || 'Unable to update simulated ambulance stage.');
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <DomainHero
        domain="route"
        badge="Ambulance & Corridor Routing · Simulated"
        title="Ambulance & Own Transport"
        subtitle="Compare simulated ambulance stage tracking or direct private transport with estimated corridor routes."
        actions={
          <AccessibleTabs
            tabs={[
              { id: 'ambulance', label: 'Ambulance', icon: Ambulance },
              { id: 'self', label: 'Own Transport', icon: Car },
            ]}
            activeId={mode}
            onChange={setMode}
            ariaLabel="Transport mode"
            idPrefix="transport"
            variant="segmented"
            className="bg-white shadow-sm"
          />
        }
      />

      {/* Compact Emergency Contact Numbers Side Strip (India Official Public Numbers) */}
      <div className="mt-4 grid gap-3 lg:grid-cols-12">
        <div className="flex items-start gap-2.5 rounded-2xl border border-domain-route-border bg-domain-route-soft p-3.5 text-xs text-domain-route-text lg:col-span-8">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-domain-route" aria-hidden="true" />
          <p>
            <strong>Simulated Demo:</strong> No real ambulance is dispatched. Vehicle codes, ETAs, and positions are estimates.
          </p>
        </div>
        <aside aria-label="Emergency contact numbers" className="card flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs lg:col-span-4">
          <span className="font-bold text-navy-800">Emergency Numbers</span>
          <div className="flex flex-wrap gap-1.5">
            {[['112', 'National'], ['108', 'Ambulance'], ['102', 'Maternal'], ['104', 'Health']].map(([num, lbl]) => (
              <a key={num} href={`tel:${num}`} className="badge border border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text hover:underline" title={lbl}>
                <PhoneCall className="h-3 w-3" aria-hidden="true" /> {num}
              </a>
            ))}
          </div>
        </aside>
      </div>

      {/* Persistent actual backend emergency request status */}
      {linkedRequest && <RequestStatusBanner request={linkedRequest} className="mt-4" />}

      {/* Upfront Sign-In Notice when logged out */}
      {!currentUser && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-domain-records-border bg-domain-records-soft px-4 py-3 text-xs text-domain-records-text">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Sign in to create or update simulated ambulance requests. Map route browsing and 112 remain available.</span>
          </div>
          <Link to="/login" className="font-bold underline hover:text-navy-800">Sign In</Link>
        </div>
      )}

      {actionError && (
        <div role="alert" className="mt-4 rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-4 py-2.5 text-xs font-medium text-domain-emergency-text">
          {actionError}
        </div>
      )}

      {mode === 'self' ? (
        <div role="tabpanel" id="transport-panel-self" aria-labelledby="transport-tab-self" className="mt-6 grid gap-6 lg:grid-cols-12">
          <div className="card p-6 lg:col-span-5">
            <div className="inline-flex items-center gap-2 rounded-full bg-domain-hospital-soft px-3 py-1 text-xs font-semibold text-domain-hospital-text">
              <Car className="h-3.5 w-3.5" aria-hidden="true" /> Own Transportation Plan
            </div>
            <h2 className="mt-3 text-xl font-bold text-navy-800">Driving Directly to the Hospital</h2>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              When arranging private transport, keep the patient positioned safely, share the route with a family member, and verify whether the hospital has accepted your request before relying on immediate bed entry.
            </p>
            <div className="mt-4">
              <label htmlFor="self-destination-hospital" className="label-text">Destination Hospital (Demo)</label>
              <select id="self-destination-hospital" className="input-field" value={destId} onChange={(e) => { setDestId(e.target.value); setJourneyConfirmed(true); }}>
                {store.hospitals.map((h) => (
                  <option key={h.id} value={h.id}>{h.name} ({h.district})</option>
                ))}
              </select>
            </div>
            <button type="button" onClick={() => setJourneyConfirmed(true)} className="btn-primary mt-3 w-full text-xs">
              Show Corridor Map
            </button>
            <ul className="mt-5 space-y-2 text-xs text-slate-700">
              {[
                'Use hazard lights carefully and prioritize safety over excessive speed.',
                'Call the hospital ER desk ahead with patient name, age, and symptoms.',
                'Bring ID, known allergy list, and current medications if immediately handy.',
                'If condition worsens en route, pull over safely and dial 112.',
              ].map((tip) => (
                <li key={tip} className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-domain-hospital" aria-hidden="true" />
                  <span>{tip}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="lg:col-span-7">
            {journeyConfirmed ? (
              <LeafletMap
                patientLocation={patientLocation}
                hospitals={destHospital ? [destHospital] : []}
                selectedHospitalId={destHospital?.id}
                height="440px"
                showRoute
              />
            ) : (
              <div className="card flex h-72 flex-col items-center justify-center p-8 text-center text-xs text-slate-600">
                <MapPin className="h-7 w-7 text-domain-route" aria-hidden="true" />
                <p className="mt-2 font-semibold text-navy-800">Map appears after you choose your destination</p>
                <p className="mt-1">Select a destination hospital and click <strong>Show Corridor Map</strong> to view the estimated route.</p>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div role="tabpanel" id="transport-panel-ambulance" aria-labelledby="transport-tab-ambulance" className="mt-6 grid gap-6 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-5">
            {activeAmb && (
              <div className="card p-6">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <span className="font-mono text-xs font-bold text-domain-route-text">{activeAmb.id}</span>
                    <h2 className="mt-0.5 text-lg font-bold text-navy-800">
                      {String(activeAmb.unit_code || '').replace(/\s*\(simulated\)\s*$/i, '')}
                    </h2>
                    <p className="text-xs text-slate-600">
                      {activeAmb.vehicle_type && /simulated/i.test(activeAmb.vehicle_type)
                        ? activeAmb.vehicle_type
                        : `${activeAmb.vehicle_type} (Simulated)`}
                    </p>
                  </div>
                  <div className="rounded-xl border border-domain-route-border bg-domain-route-soft px-3.5 py-2 text-center">
                    <div className="text-2xl font-extrabold text-domain-route-text">{activeAmb.eta_mins}m</div>
                    <div className="text-[11px] font-bold uppercase text-domain-route-text">Sim ETA</div>
                  </div>
                </div>
                {activeAmbFreshness && (
                  <div
                    role="status"
                    className={`mt-3 rounded-lg border px-3 py-1.5 text-[11px] font-semibold ${
                      activeAmbFreshness.isStale
                        ? 'border-red-300 bg-red-50 text-red-900 dark:border-red-800 dark:bg-red-950/40 dark:text-red-200'
                        : activeAmbFreshness.status === 'aging'
                        ? 'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200'
                        : 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200'
                    }`}
                  >
                    {activeAmbFreshness.label} · Simulated Demo Marker (Not Live Dispatch)
                  </div>
                )}

                <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-3 text-xs">
                  <div>
                    <div className="flex items-center gap-1 text-[11px] font-bold uppercase text-slate-500">
                      <UserCheck className="h-3 w-3" aria-hidden="true" /> Driver (Sample)
                    </div>
                    <div className="mt-0.5 font-semibold text-navy-800">{activeAmb.driver_name}</div>
                    <div className="text-[11px] text-slate-600">{activeAmb.driver_phone}</div>
                  </div>
                  <div>
                    <div className="text-[11px] font-bold uppercase text-slate-500">Paramedic (Sample)</div>
                    <div className="mt-0.5 font-semibold text-navy-800">{activeAmb.paramedic_name || 'EMT On Board'}</div>
                    <div className="text-[11px] text-slate-600">Simulated Equipment</div>
                  </div>
                </div>

                <div className="mt-5">
                  <div className="text-xs font-bold uppercase tracking-wide text-slate-600">
                    {canOperate ? 'Operator Stage Controls — Simulated Only' : 'Synchronized Status Tracker — Simulated Only'}
                  </div>
                  {canOperate && activeAmb && (
                    <div className="mt-2.5 flex flex-wrap gap-2 rounded-xl border border-amber-300 bg-amber-50 p-2.5 text-[11px] dark:border-amber-700 dark:bg-amber-950/40">
                      <button
                        type="button"
                        onClick={() => setSimPlaying((v) => !v)}
                        className="inline-flex items-center gap-1 rounded-lg bg-amber-700 px-3 py-1.5 font-bold text-white hover:bg-amber-800"
                      >
                        {simPlaying ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
                        {simPlaying ? 'Pause Sim GPS' : 'Start Moving Sim GPS'}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleStepGps({ step: 0.18 })}
                        className="btn-secondary px-2.5 py-1 text-[11px]"
                      >
                        Step GPS
                      </button>
                      <button
                        type="button"
                        onClick={() => { setSimPlaying(false); handleStepGps({ progress: 0.0 }); }}
                        className="btn-secondary px-2.5 py-1 text-[11px]"
                      >
                        <RotateCcw className="h-3 w-3" aria-hidden="true" /> Reset Marker
                      </button>
                    </div>
                  )}
                  <div className="mt-3 space-y-2">
                    {AMBULANCE_STAGES.map((stage, idx) => {
                      const done = idx < currentStageIdx;
                      const current = idx === currentStageIdx;
                      return canOperate ? (
                        <button
                          key={stage}
                          type="button"
                          onClick={() => handleAdvanceStage(activeAmb.id, stage)}
                          className={`flex min-h-[44px] w-full items-center justify-between rounded-xl border px-3.5 py-2.5 text-left text-xs transition ${
                            current
                              ? 'border-domain-route bg-domain-route-soft font-bold text-domain-route-text'
                              : done
                              ? 'border-domain-hospital-border bg-domain-hospital-soft font-medium text-domain-hospital-text'
                              : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'
                          }`}
                        >
                          <span className="flex items-center gap-2">
                            <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${
                              current ? 'bg-domain-route ring-4 ring-domain-route/20' : done ? 'bg-domain-hospital' : 'bg-slate-300'
                            }`} />
                            {STAGE_LABELS[stage] || stage}
                          </span>
                          {current && <span className="text-[11px] font-bold uppercase">Active</span>}
                          {done && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-domain-hospital" aria-hidden="true" />}
                        </button>
                      ) : (
                        <div
                          key={stage}
                          className={`flex min-h-[40px] w-full items-center justify-between rounded-xl border px-3.5 py-2 text-xs ${
                            current
                              ? 'border-domain-route bg-domain-route-soft font-bold text-domain-route-text'
                              : done
                              ? 'border-domain-hospital-border bg-domain-hospital-soft font-medium text-domain-hospital-text'
                              : 'border-slate-200 bg-slate-50 text-slate-500'
                          }`}
                        >
                          <span className="flex items-center gap-2">
                            <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${
                              current ? 'bg-domain-route ring-4 ring-domain-route/20' : done ? 'bg-domain-hospital' : 'bg-slate-300'
                            }`} />
                            {STAGE_LABELS[stage] || stage}
                          </span>
                          {current && <span className="text-[11px] font-bold uppercase">Active</span>}
                          {done && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-domain-hospital" aria-hidden="true" />}
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            <form onSubmit={handleRequest} className="card p-5">
              <h3 className="flex items-center gap-2 text-sm font-bold text-navy-800">
                <Navigation className="h-4 w-4 text-domain-route" aria-hidden="true" /> Create New Simulated Request
              </h3>
              <div className="mt-3 space-y-3">
                <div>
                  <label htmlFor="amb-pickup-location" className="label-text">Pickup Location</label>
                  <select id="amb-pickup-location" className="input-field" value={pickupLabel} onChange={(e) => setPickupLabel(e.target.value)}>
                    {HYDERABAD_PRESETS.map((p) => (
                      <option key={p.label} value={p.label}>{p.label}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="amb-destination-hospital" className="label-text">Destination Hospital (Demo)</label>
                  <select id="amb-destination-hospital" className="input-field" value={destId} onChange={(e) => setDestId(e.target.value)}>
                    {store.hospitals.map((h) => (
                      <option key={h.id} value={h.id}>{h.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="amb-vehicle-type" className="label-text">Ambulance Type (Demo)</label>
                  <select id="amb-vehicle-type" className="input-field" value={vehicleType} onChange={(e) => setVehicleType(e.target.value)}>
                    <option>Advanced Life Support (ALS) — Simulated</option>
                    <option>Basic Life Support (BLS) — Simulated</option>
                    <option>Cardiac ICU Ambulance — Simulated</option>
                  </select>
                </div>
                <button type="submit" disabled={requesting} className="btn-primary w-full text-xs">
                  {requesting ? 'Creating Simulation…' : 'Request Simulated Ambulance'}
                </button>
              </div>
            </form>
          </div>

          <div className="space-y-4 lg:col-span-7">
            {activeAmb || journeyConfirmed ? (
              <LeafletMap
                patientLocation={
                  activeAmb
                    ? { label: activeAmb.pickup_label, lat: activeAmb.pickup_lat, lng: activeAmb.pickup_lng }
                    : patientLocation
                }
                hospitals={destHospital ? [destHospital] : []}
                selectedHospitalId={destHospital?.id}
                ambulance={activeAmb}
                height="480px"
                showRoute
              />
            ) : (
              <div className="card flex h-72 flex-col items-center justify-center p-8 text-center text-xs text-slate-600">
                <MapPin className="h-7 w-7 text-domain-route" aria-hidden="true" />
                <p className="mt-2 font-semibold text-navy-800">Enter pickup &amp; destination to load route map</p>
                <p className="mt-1">Unnecessary maps are hidden until journey details are provided.</p>
                <button type="button" onClick={() => setJourneyConfirmed(true)} className="btn-secondary mt-3 text-xs">
                  Preview Route Map
                </button>
              </div>
            )}
            {activeAmb && (
              <div className="card flex flex-wrap items-center justify-between gap-3 p-4 text-xs text-slate-600">
                <div className="flex items-center gap-2">
                  <MapPin className="h-4 w-4 text-medical" aria-hidden="true" />
                  <span><strong>Pickup:</strong> {activeAmb.pickup_label}</span>
                </div>
                <div className="flex items-center gap-2">
                  <MapPin className="h-4 w-4 text-domain-hospital" aria-hidden="true" />
                  <span><strong>Destination:</strong> {activeAmb.destination_hospital_name}</span>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {canOperate && (
        <AmbulanceOpsPanel
          hospitalId={currentUser?.hospital_id || null}
          requests={store.emergency_requests || []}
        />
      )}
    </div>
  );
}
