import React, { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  Ambulance,
  Baby,
  BedDouble,
  Bookmark,
  BookmarkCheck,
  Brain,
  Car,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Flame,
  HeartPulse,
  LocateFixed,
  Lock,
  MapPin,
  PhoneCall,
  Send,
  ShieldAlert,
  Sparkles,
  Stethoscope,
  Wind,
} from 'lucide-react';
import { HYDERABAD_PRESETS, EMERGENCY_CATEGORIES } from '../data/demoSeed';
import { useApp } from '../context/AppContext';
import { enqueueOfflineItem } from '../lib/offlineQueue';
import LeafletMap from '../components/LeafletMap';
import { AcceptanceBadge, FreshnessBadge, SimulatedBadge, TierBadge } from '../components/StatusBadge';
import { DomainHero } from '../components/DomainVisuals';

const CATEGORY_ICONS = {
  cardiac: HeartPulse,
  trauma: Car,
  breathing: Wind,
  stroke: Brain,
  maternity: Baby,
  burns: Flame,
  other: AlertCircle,
};

const URGENCY_OPTIONS = [
  { id: '', label: 'Not specified' },
  { id: 'Life-threatening (self-reported)', label: 'Life-Threatening', urgent: true },
  { id: 'Urgent (self-reported)', label: 'Urgent' },
  { id: 'Rapid assessment needed (self-reported)', label: 'Assessment Needed' },
];

export default function EmergencyMatchPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const {
    store,
    currentUser,
    patientLocation,
    setPatientLocation,
    activeMatch,
    runHospitalMatch,
    submitEmergencyRequest,
    requestAmbulance,
    toggleSavedHospital,
    setAssistantOpen,
    showToast,
  } = useApp();

  const initialCat = searchParams.get('category') || 'cardiac';
  const requestedHospitalId = searchParams.get('hospitalId') || '';

  const [form, setForm] = useState({
    patient_name: currentUser?.role === 'patient' ? currentUser.name || '' : '',
    age: currentUser?.role === 'patient' ? currentUser.age ?? '' : '',
    contact_number: currentUser?.role === 'patient' ? currentUser.phone || '' : '',
    location_label: patientLocation.label,
    lat: patientLocation.lat,
    lng: patientLocation.lng,
    category: EMERGENCY_CATEGORIES.some((c) => c.id === initialCat) ? initialCat : 'cardiac',
    required_speciality: '',
    description: '',
    medical_history: currentUser?.role === 'patient' ? (currentUser.conditions || []).join(', ') : '',
    allergies: currentUser?.role === 'patient' ? (currentUser.allergies || []).join(', ') : '',
    emergency_contact:
      currentUser?.role === 'patient' && currentUser.emergency_contacts?.[0]
        ? `${currentUser.emergency_contacts[0].name} (${currentUser.emergency_contacts[0].phone})`
        : '',
    transport_mode: 'ambulance',
  });

  // Self-reported UI note ONLY — never diagnoses, triages, or alters matching rankings!
  const [urgencyNote, setUrgencyNote] = useState('');
  const [locationSource, setLocationSource] = useState('Hyderabad Demo Preset');
  const [selectedHospId, setSelectedHospId] = useState(requestedHospitalId || null);
  const [invalidRequestedId, setInvalidRequestedId] = useState(null);
  const [matching, setMatching] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState('');
  const [requiresAuthError, setRequiresAuthError] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [locating, setLocating] = useState(false);
  const [liveAnnouncement, setLiveAnnouncement] = useState('');
  const [isOnline, setIsOnline] = useState(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true,
  );
  const [savedDraftNotice, setSavedDraftNotice] = useState('');
  const [activeJumpSection, setActiveJumpSection] = useState(() => {
    if (typeof window !== 'undefined') {
      const h = window.location.hash.replace(/^#/, '');
      if (['emergency-details', 'emergency-map', 'emergency-matches'].includes(h)) {
        return h;
      }
    }
    return 'emergency-details';
  });
  const programmaticTargetRef = useRef(null);
  const programmaticTimerRef = useRef(null);
  const routeState = useLocation().state;

  // Prefill editable fields when explicitly confirmed from VoiceAssistantDrawer or Offline Draft (never auto-submits!)
  useEffect(() => {
    const od = routeState?.offlineDraft;
    if (od) {
      setForm((prev) => ({
        ...prev,
        patient_name: od.patient_name || prev.patient_name,
        contact_number: od.contact_number || prev.contact_number,
        location_label: od.location_label || prev.location_label,
        category: od.category && EMERGENCY_CATEGORIES.some((c) => c.id === od.category) ? od.category : prev.category,
        description: od.description || prev.description,
        transport_mode: od.transport_mode || prev.transport_mode,
      }));
      showToast('Offline Draft Loaded', 'Review details before submitting — draft was NOT sent yet.', 'info');
    }
    const vd = routeState?.voiceDraft;
    if (!vd) return;
    setForm((prev) => ({
      ...prev,
      category: vd.category || prev.category,
      description: vd.description || prev.description,
      location_label: vd.location_label || prev.location_label,
    }));
  }, [routeState]);

  const clearProgrammaticLock = () => {
    programmaticTargetRef.current = null;
    if (programmaticTimerRef.current) {
      window.clearTimeout(programmaticTimerRef.current);
      programmaticTimerRef.current = null;
    }
  };

  const handleJumpToSection = (e, id) => {
    e.preventDefault();
    const el = document.getElementById(id);
    setActiveJumpSection(id);
    programmaticTargetRef.current = id;
    if (programmaticTimerRef.current) {
      window.clearTimeout(programmaticTimerRef.current);
    }
    programmaticTimerRef.current = window.setTimeout(clearProgrammaticLock, 1200);
    if (window.location.hash !== `#${id}`) {
      window.history.replaceState(null, '', `#${id}`);
    }
    if (el) {
      const prefersReduced =
        typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      el.scrollIntoView({ behavior: prefersReduced ? 'auto' : 'smooth', block: 'start' });
    }
  };

  // Track visible section so jump navigation accurately reflects both manual scroll and button clicks
  useEffect(() => {
    const ids = ['emergency-details', 'emergency-map', 'emergency-matches'];
    const getSections = () => ids.map((id) => document.getElementById(id)).filter(Boolean);
    if (getSections().length === 0) return undefined;

    let rafId = null;

    const updateActiveSection = () => {
      rafId = null;
      const els = getSections();
      if (els.length === 0) return;

      const header = document.querySelector('header');
      const headerHeight = header ? Math.ceil(header.getBoundingClientRect().height) : 72;
      const activationLine = Math.max(headerHeight + 56, 136);
      const atBottom =
        window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 8;

      // Keep clicked button highlighted during smooth programmatic scroll until it reaches target
      const lockedId = programmaticTargetRef.current;
      if (lockedId) {
        const lockedEl = document.getElementById(lockedId);
        if (lockedEl) {
          const rect = lockedEl.getBoundingClientRect();
          if ((rect.top <= activationLine && rect.bottom > headerHeight) || atBottom) {
            clearProgrammaticLock();
          } else {
            setActiveJumpSection(lockedId);
            return;
          }
        } else {
          clearProgrammaticLock();
        }
      }

      // Order by physical vertical position (tie-breaking side-by-side desktop columns by ids order)
      const ordered = els
        .map((el, domIndex) => ({ id: el.id, top: el.getBoundingClientRect().top, domIndex }))
        .sort((a, b) => (Math.abs(a.top - b.top) < 8 ? a.domIndex - b.domIndex : a.top - b.top));

      if (atBottom) {
        setActiveJumpSection(ordered[ordered.length - 1].id);
        return;
      }

      // Pick the last section whose top has reached/passed the activation line
      let current = ordered[0].id;
      for (const section of ordered) {
        if (section.top <= activationLine) {
          current = section.id;
        }
      }
      setActiveJumpSection(current);
    };

    const scheduleUpdate = () => {
      if (rafId !== null) return;
      rafId = window.requestAnimationFrame(updateActiveSection);
    };

    const handleUserScrollIntent = () => {
      if (programmaticTargetRef.current) {
        clearProgrammaticLock();
        scheduleUpdate();
      }
    };

    const handleHashChange = () => {
      const h = window.location.hash.replace(/^#/, '');
      if (ids.includes(h)) {
        setActiveJumpSection(h);
        programmaticTargetRef.current = h;
        if (programmaticTimerRef.current) {
          window.clearTimeout(programmaticTimerRef.current);
        }
        programmaticTimerRef.current = window.setTimeout(clearProgrammaticLock, 1200);
      }
      scheduleUpdate();
    };

    updateActiveSection();
    window.addEventListener('scroll', scheduleUpdate, { passive: true });
    window.addEventListener('resize', scheduleUpdate, { passive: true });
    window.addEventListener('wheel', handleUserScrollIntent, { passive: true });
    window.addEventListener('touchstart', handleUserScrollIntent, { passive: true });
    window.addEventListener('hashchange', handleHashChange);

    // React when sections resize or enter/leave the viewport (threshold: 0 avoids tall-section misses)
    const intersectionObserver =
      typeof IntersectionObserver !== 'undefined'
        ? new IntersectionObserver(scheduleUpdate, { threshold: 0 })
        : null;
    if (intersectionObserver) {
      getSections().forEach((el) => intersectionObserver.observe(el));
    }

    const resizeObserver =
      typeof ResizeObserver !== 'undefined' ? new ResizeObserver(scheduleUpdate) : null;
    if (resizeObserver) {
      getSections().forEach((el) => resizeObserver.observe(el));
    }

    return () => {
      clearProgrammaticLock();
      window.removeEventListener('scroll', scheduleUpdate);
      window.removeEventListener('resize', scheduleUpdate);
      window.removeEventListener('wheel', handleUserScrollIntent);
      window.removeEventListener('touchstart', handleUserScrollIntent);
      window.removeEventListener('hashchange', handleHashChange);
      if (intersectionObserver) intersectionObserver.disconnect();
      if (resizeObserver) resizeObserver.disconnect();
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, []);

  useEffect(() => {
    if (currentUser?.role !== 'patient') return;
    setForm((prev) => ({
      ...prev,
      patient_name: prev.patient_name || currentUser.name || '',
      age: prev.age !== '' ? prev.age : currentUser.age ?? '',
      contact_number: prev.contact_number || currentUser.phone || '',
      medical_history: prev.medical_history || (currentUser.conditions || []).join(', '),
      allergies: prev.allergies || (currentUser.allergies || []).join(', '),
      emergency_contact:
        prev.emergency_contact ||
        (currentUser.emergency_contacts?.[0]
          ? `${currentUser.emergency_contacts[0].name} (${currentUser.emergency_contacts[0].phone})`
          : ''),
    }));
  }, [currentUser]);

  // Auto-run matching on category/location change while respecting explicit ?hospitalId=
  useEffect(() => {
    let active = true;
    const execute = async () => {
      setMatching(true);
      const res = await runHospitalMatch({
        category: form.category,
        lat: Number(form.lat),
        lng: Number(form.lng),
        required_speciality: form.required_speciality,
      });
      if (active) {
        setMatching(false);
        const list = res?.hospitals || [];
        setLiveAnnouncement(
          `Updated ${list.length} simulated hospital recommendations for ${res?.category?.label || form.category}.`
        );
        if (requestedHospitalId) {
          const found = list.find((h) => h.id === requestedHospitalId);
          if (found) {
            setInvalidRequestedId(null);
            setSelectedHospId(found.id);
          } else {
            setInvalidRequestedId(requestedHospitalId);
            setSelectedHospId(null);
          }
        } else if (list.length) {
          setInvalidRequestedId(null);
          setSelectedHospId((prev) => (prev && list.some((h) => h.id === prev) ? prev : list[0].id));
        }
      }
    };
    execute();
    return () => {
      active = false;
    };
  }, [form.category, form.lat, form.lng, form.required_speciality, requestedHospitalId]);

  const handlePresetChange = (label) => {
    const preset = HYDERABAD_PRESETS.find((p) => p.label === label);
    if (preset) {
      setForm((prev) => ({ ...prev, location_label: preset.label, lat: preset.lat, lng: preset.lng }));
      setPatientLocation(preset);
      setLocationSource('Hyderabad Demo Preset');
    }
  };

  const handleUseGps = () => {
    if (!navigator.geolocation) {
      showToast('GPS unavailable', 'Continuing with simulated Hyderabad demo location.', 'warning');
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const loc = {
          label: `Browser GPS (${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)})`,
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
        };
        setForm((prev) => ({ ...prev, ...loc }));
        setPatientLocation(loc);
        setLocationSource('Browser GPS');
        setLocating(false);
        showToast('Location updated', 'Using browser GPS coordinates.', 'success');
      },
      () => {
        setLocating(false);
        showToast('GPS permission unavailable', 'Continuing with simulated Hyderabad location.', 'info');
      },
      { timeout: 6000 }
    );
  };

  useEffect(() => {
    const on = () => setIsOnline(true);
    const off = () => setIsOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    return () => {
      window.removeEventListener('online', on);
      window.removeEventListener('offline', off);
    };
  }, []);

  const handleSaveOfflineDraft = () => {
    const summaryParts = [
      form.category.toUpperCase(),
      form.patient_name.trim() || 'Unnamed patient',
      form.location_label.trim() ? `@ ${form.location_label.trim()}` : '',
    ].filter(Boolean);
    enqueueOfflineItem({
      entity_type: 'emergency_request_draft',
      summary: summaryParts.join(' · '),
      details: {
        patient_name: form.patient_name,
        age: form.age,
        contact_number: form.contact_number,
        location_label: form.location_label,
        category: form.category,
        description: form.description,
        transport_mode: form.transport_mode,
        emergency_contact: form.emergency_contact,
        allergies: form.allergies,
        selected_hospital_name: selectedHospital?.name || '',
      },
    });
    setSavedDraftNotice('Saved locally on this device — OFFLINE / UNSENT. It has NOT been dispatched or sent to any hospital. Call 112 for emergencies.');
    showToast('Draft Saved Locally (UNSENT)', 'NOT dispatched — call 112 for immediate help.', 'warning');
  };

  const handleSubmitRequest = async (hospital) => {
    setFormError('');
    setRequiresAuthError(false);

    const errors = {};
    if (!form.patient_name.trim() || form.patient_name.trim().length < 2) {
      errors.patient_name = 'Please enter the patient name (at least 2 characters).';
    }
    if (!form.contact_number.trim() || form.contact_number.trim().length < 6) {
      errors.contact_number = 'Please provide a valid contact number.';
    }
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      const firstId = errors.patient_name ? 'req-name' : 'req-phone';
      setFormError('Please complete the highlighted required patient fields.');
      document.getElementById(firstId)?.focus();
      return;
    }

    const baseDesc =
      form.description.trim() ||
      `Urgent ${activeMatch?.category?.label || form.category} assistance requested via PULSEROUTE.`;
    const desc = urgencyNote ? `[${urgencyNote}] ${baseDesc}` : baseDesc;

    const target =
      hospital ||
      (selectedHospId ? activeMatch?.hospitals?.find((h) => h.id === selectedHospId) : null) ||
      (invalidRequestedId ? null : activeMatch?.hospitals?.[0]);

    if (!target) {
      setFormError('Please select a hospital from the ranked list before submitting.');
      return;
    }

    if (!currentUser) {
      setRequiresAuthError(true);
      setFormError('Please sign in to submit an emergency request. Your details stay on this page while you decide — or call 112 immediately.');
      return;
    }

    setSubmitting(true);
    try {
      const req = await submitEmergencyRequest({
        patient_name: form.patient_name.trim(),
        age: Number(form.age) || 0,
        contact_number: form.contact_number.trim(),
        location_label: form.location_label,
        lat: Number(form.lat),
        lng: Number(form.lng),
        category: form.category,
        required_speciality: form.required_speciality || activeMatch?.category?.recommended_speciality || '',
        description: desc,
        medical_history: form.medical_history,
        allergies: form.allergies,
        emergency_contact: form.emergency_contact,
        selected_hospital_id: target.id,
        transport_mode: form.transport_mode,
        match_score: target.match_score || null,
      });

      if (form.transport_mode === 'ambulance') {
        try {
          await requestAmbulance({
            emergency_request_id: req.id,
            pickup_label: form.location_label,
            pickup_lat: Number(form.lat),
            pickup_lng: Number(form.lng),
            destination_hospital_id: target.id,
            vehicle_type:
              form.category === 'cardiac' || form.category === 'trauma' || form.category === 'stroke'
                ? 'Advanced Life Support (ALS) — Simulated'
                : 'Basic Life Support (BLS) — Simulated',
          });
        } catch (ambErr) {
          showToast('Request saved; ambulance request failed', ambErr.message || 'Please retry on the Ambulance screen.', 'warning');
        }
        navigate('/ambulance', { state: { submittedRequest: req } });
      } else {
        navigate('/patient', { state: { submittedRequest: req } });
      }
    } catch (err) {
      if (err?.status === 401) {
        setRequiresAuthError(true);
        setFormError('Your session expired or you are signed out. Please sign in to submit — or call 112 immediately.');
      } else {
        setFormError(err?.message || 'Unable to submit your emergency request. Please retry or call 112.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const rankedHospitals = activeMatch?.hospitals || [];
  const selectedHospital = selectedHospId
    ? rankedHospitals.find((h) => h.id === selectedHospId) || null
    : invalidRequestedId
    ? null
    : rankedHospitals[0] || null;

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">
      {/* Screen-reader live match recalculation notice */}
      <div className="sr-only" role="status" aria-live="polite">
        {liveAnnouncement}
      </div>

      <DomainHero
        domain="emergency"
        badge="PULSE EMERGENCY · Simulated Matching"
        title="Find a Clinically Suitable Hospital"
        subtitle="Ranked by speciality, equipment, ICU/ER readiness, doctors on duty, and travel estimate — not distance alone."
      />

      {/* Concise Urgent Care Safety Note (global Call 112 remains in top bar) */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2.5 rounded-2xl border border-domain-emergency-border bg-domain-emergency-soft p-3.5 text-xs leading-relaxed text-domain-emergency-text">
        <div className="flex items-start gap-2.5">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-domain-emergency" aria-hidden="true" />
          <span>
            <strong>Do not delay urgent medical care completing this form.</strong> For life-threatening symptoms, dial <strong>112</strong> immediately using the top bar SOS control.
          </span>
        </div>
        <Link to="/emergency-offline" className="font-bold underline hover:text-navy-800 whitespace-nowrap">
          {isOnline ? 'Offline Emergency Card & Mode' : 'Open Offline Mode'}
        </Link>
      </div>

      {/* Non-blocking sign-in hint when browsing logged out */}
      {!currentUser && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-domain-records-border bg-domain-records-soft px-4 py-3 text-xs text-domain-records-text">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>You can compare suitable hospitals right now. Sign in only when you are ready to submit a request.</span>
          </div>
          <Link to="/login" className="font-bold underline hover:text-navy-800">
            Sign In / Register
          </Link>
        </div>
      )}

      {/* Invalid ?hospitalId= warning */}
      {invalidRequestedId && (
        <div role="alert" className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-domain-route-border bg-domain-route-soft p-4 text-xs text-domain-route-text">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-domain-route" aria-hidden="true" />
            <span>
              Requested hospital ID <code className="rounded bg-white px-1.5 py-0.5 font-mono font-semibold">{invalidRequestedId}</code> was not found. No substitute hospital has been auto-selected — please choose one explicitly below.
            </span>
          </div>
          <Link to="/emergency" className="btn-secondary px-3 py-1.5 text-xs">Clear Selection</Link>
        </div>
      )}

      {/* Mobile Quick-Jump Strip (ordered to match vertical DOM & focus order: Details -> Map -> Matches) */}
      <nav aria-label="Jump to emergency section" className="mt-4 grid grid-cols-3 gap-2 lg:hidden">
        {[
          { id: 'emergency-details', label: '1. Details' },
          { id: 'emergency-map', label: 'Map View' },
          { id: 'emergency-matches', label: `2. Matches (${rankedHospitals.length})` },
        ].map((item) => {
          const isActive = activeJumpSection === item.id;
          return (
            <a
              key={item.id}
              href={`#${item.id}`}
              aria-current={isActive ? 'location' : undefined}
              onClick={(e) => handleJumpToSection(e, item.id)}
              className={`${isActive ? 'btn-emergency' : 'btn-secondary'} min-w-0 px-1.5 py-2 text-[11px] whitespace-nowrap sm:px-2 sm:text-xs`}
            >
              {item.label}
            </a>
          );
        })}
      </nav>

      <div className="mt-5 grid gap-6 lg:grid-cols-12">
        {/* LEFT: Streamlined Emergency Form */}
        <section id="emergency-details" className="space-y-5 scroll-mt-24 lg:col-span-5">
          <div className="card p-5 sm:p-6">
            <h2 className="text-base font-bold text-navy-800">1. What &amp; Where (Essential Details)</h2>
            <p className="mt-0.5 text-xs text-slate-500">Changing category or location automatically updates ranked recommendations.</p>

            {/* Category Icon Tiles */}
            <fieldset className="mt-4">
              <legend className="label-text">Emergency Category *</legend>
              <div className="grid grid-cols-2 gap-2">
                {EMERGENCY_CATEGORIES.map((c) => {
                  const active = form.category === c.id;
                  const Icon = CATEGORY_ICONS[c.id] || AlertCircle;
                  return (
                    <button
                      key={c.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setForm((prev) => ({ ...prev, category: c.id }))}
                      className={`flex min-h-[54px] items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left text-xs font-semibold transition ${
                        active
                          ? 'border-domain-emergency bg-domain-emergency-soft text-domain-emergency-text ring-1 ring-domain-emergency/30'
                          : 'border-slate-200 bg-white text-navy-800 hover:border-slate-300 hover:bg-slate-50'
                      }`}
                    >
                      <Icon
                        className={`h-4 w-4 shrink-0 ${active ? 'text-domain-emergency' : 'text-slate-500'}`}
                        aria-hidden="true"
                      />
                      <span className="leading-tight">{c.short}</span>
                    </button>
                  );
                })}
              </div>
              {activeMatch?.category && (
                <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
                  <strong className="text-navy-800">{activeMatch.category.label}:</strong> {activeMatch.category.description}
                </p>
              )}
            </fieldset>

            {/* Optional Self-Reported Urgency (NEVER diagnoses or changes matching!) */}
            <fieldset className="mt-4">
              <legend className="label-text">Self-Reported Urgency (Optional)</legend>
              <div className="flex flex-wrap gap-1.5">
                {URGENCY_OPTIONS.map((opt) => {
                  const active = urgencyNote === opt.id;
                  return (
                    <button
                      key={opt.label}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setUrgencyNote(opt.id)}
                      className={`min-h-[38px] rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                        active && opt.urgent
                          ? 'border-domain-emergency bg-domain-emergency text-white'
                          : active
                          ? 'border-navy-800 bg-navy-800 text-white'
                          : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
              <p className="mt-1.5 text-[11px] text-slate-500">
                Self-reported note only — does not diagnose, triage, or change hospital rankings.
              </p>
              {urgencyNote.startsWith('Life-threatening') && (
                <div role="alert" className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-3 py-2 text-xs text-domain-emergency-text">
                  <span className="font-semibold">Call emergency services immediately if life-threatening.</span>
                  <a href="tel:112" className="font-bold underline">Dial 112</a>
                </div>
              )}
            </fieldset>

            {/* Location Picker */}
            <div className="mt-4">
              <div className="flex items-center justify-between gap-2">
                <label className="label-text mb-0" htmlFor="req-loc">Pickup Location</label>
                <button
                  type="button"
                  onClick={handleUseGps}
                  disabled={locating}
                  className="inline-flex min-h-[36px] items-center gap-1 rounded-lg px-2 text-xs font-semibold text-domain-route-text hover:bg-domain-route-soft"
                >
                  <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" /> {locating ? 'Locating…' : 'Use GPS'}
                </button>
              </div>
              <select
                id="req-loc"
                aria-describedby="req-loc-source"
                className="input-field mt-1"
                value={HYDERABAD_PRESETS.some((p) => p.label === form.location_label) ? form.location_label : ''}
                onChange={(e) => handlePresetChange(e.target.value)}
              >
                {!HYDERABAD_PRESETS.some((p) => p.label === form.location_label) && (
                  <option value="">{form.location_label}</option>
                )}
                {HYDERABAD_PRESETS.map((p) => (
                  <option key={p.label} value={p.label}>{p.label}</option>
                ))}
              </select>
              <p id="req-loc-source" className="mt-1 text-[11px] text-slate-500">
                Source: <strong>{locationSource}</strong>
              </p>
            </div>

            {/* Patient Essential Fields */}
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="label-text" htmlFor="req-name">Patient Name *</label>
                <input
                  id="req-name"
                  required
                  aria-required="true"
                  aria-invalid={Boolean(fieldErrors.patient_name)}
                  aria-describedby={fieldErrors.patient_name ? 'req-name-error' : undefined}
                  className={`input-field ${fieldErrors.patient_name ? 'border-domain-emergency ring-1 ring-domain-emergency/30' : ''}`}
                  value={form.patient_name}
                  onChange={(e) => {
                    setForm({ ...form, patient_name: e.target.value });
                    if (fieldErrors.patient_name) setFieldErrors((p) => ({ ...p, patient_name: undefined }));
                  }}
                  placeholder="Full name"
                />
                {fieldErrors.patient_name && (
                  <p id="req-name-error" role="alert" className="mt-1 text-[11px] font-medium text-domain-emergency-text">
                    {fieldErrors.patient_name}
                  </p>
                )}
              </div>
              <div>
                <label className="label-text" htmlFor="req-age">Age *</label>
                <input
                  id="req-age"
                  type="number"
                  min={0}
                  max={120}
                  className="input-field"
                  value={form.age}
                  onChange={(e) => setForm({ ...form, age: e.target.value })}
                />
              </div>
            </div>

            <div className="mt-3">
              <label className="label-text" htmlFor="req-phone">Contact Number *</label>
              <input
                id="req-phone"
                type="tel"
                required
                aria-required="true"
                aria-invalid={Boolean(fieldErrors.contact_number)}
                aria-describedby={fieldErrors.contact_number ? 'req-phone-error' : undefined}
                className={`input-field ${fieldErrors.contact_number ? 'border-domain-emergency ring-1 ring-domain-emergency/30' : ''}`}
                value={form.contact_number}
                onChange={(e) => {
                  setForm({ ...form, contact_number: e.target.value });
                  if (fieldErrors.contact_number) setFieldErrors((p) => ({ ...p, contact_number: undefined }));
                }}
                placeholder="+91 ..."
              />
              {fieldErrors.contact_number && (
                <p id="req-phone-error" role="alert" className="mt-1 text-[11px] font-medium text-domain-emergency-text">
                  {fieldErrors.contact_number}
                </p>
              )}
            </div>

            {/* Transport Mode (Domain Route Amber vs Hospital Teal) */}
            <fieldset className="mt-4">
              <legend className="label-text">Transport Preference</legend>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  aria-pressed={form.transport_mode === 'ambulance'}
                  onClick={() => setForm({ ...form, transport_mode: 'ambulance' })}
                  className={`flex min-h-[44px] items-center justify-center gap-2 rounded-xl border py-2.5 text-xs font-semibold transition ${
                    form.transport_mode === 'ambulance'
                      ? 'border-domain-route bg-domain-route-soft text-domain-route-text ring-1 ring-domain-route/30'
                      : 'border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  <Ambulance className="h-4 w-4" aria-hidden="true" /> Ambulance (Sim)
                </button>
                <button
                  type="button"
                  aria-pressed={form.transport_mode === 'self'}
                  onClick={() => setForm({ ...form, transport_mode: 'self' })}
                  className={`flex min-h-[44px] items-center justify-center gap-2 rounded-xl border py-2.5 text-xs font-semibold transition ${
                    form.transport_mode === 'self'
                      ? 'border-domain-hospital bg-domain-hospital-soft text-domain-hospital-text ring-1 ring-domain-hospital/30'
                      : 'border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  <Car className="h-4 w-4" aria-hidden="true" /> Own Transport
                </button>
              </div>
            </fieldset>

            {/* Collapsible Optional Handover Details */}
            <details className="group mt-4 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <summary className="flex min-h-[36px] cursor-pointer list-none items-center justify-between text-xs font-bold text-navy-800">
                <span>Optional Handover Details (History, Allergies, Contact)</span>
                <ChevronDown className="h-4 w-4 text-slate-500 transition group-open:rotate-180" aria-hidden="true" />
              </summary>
              <div className="mt-3 space-y-3">
                <div>
                  <label className="label-text" htmlFor="req-spec">Required Speciality (Optional)</label>
                  <input
                    id="req-spec"
                    className="input-field"
                    value={form.required_speciality}
                    onChange={(e) => setForm({ ...form, required_speciality: e.target.value })}
                    placeholder="e.g. Cardiology"
                  />
                </div>
                <div>
                  <label className="label-text" htmlFor="req-desc">Situation Summary</label>
                  <textarea
                    id="req-desc"
                    rows={2}
                    className="input-field"
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                    placeholder="Brief symptoms, onset time, or consciousness status..."
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="label-text" htmlFor="req-hist">Medical History</label>
                    <input
                      id="req-hist"
                      className="input-field"
                      value={form.medical_history}
                      onChange={(e) => setForm({ ...form, medical_history: e.target.value })}
                      placeholder="Diabetes, Hypertension..."
                    />
                  </div>
                  <div>
                    <label className="label-text" htmlFor="req-allergy">Allergies</label>
                    <input
                      id="req-allergy"
                      className="input-field"
                      value={form.allergies}
                      onChange={(e) => setForm({ ...form, allergies: e.target.value })}
                      placeholder="Penicillin, Latex..."
                    />
                  </div>
                </div>
                <div>
                  <label className="label-text" htmlFor="req-ec">Family Emergency Contact</label>
                  <input
                    id="req-ec"
                    className="input-field"
                    value={form.emergency_contact}
                    onChange={(e) => setForm({ ...form, emergency_contact: e.target.value })}
                    placeholder="Name & phone for simulated alert"
                  />
                </div>
              </div>
            </details>

            <p className="mt-3 text-[11px] text-slate-600">
              Insurance, Aarogyasri, and payment details are <strong>never required</strong> to request emergency help.
            </p>

            {formError && (
              <div role="alert" className="mt-3 rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-3 py-2.5 text-xs font-medium text-domain-emergency-text">
                <p>{formError}</p>
                {requiresAuthError && (
                  <Link to="/login" className="mt-2 inline-flex font-bold underline hover:text-navy-800">
                    Go to Sign In / Register →
                  </Link>
                )}
              </div>
            )}

            <button
              type="button"
              disabled={submitting || !selectedHospital || !isOnline}
              onClick={() => handleSubmitRequest(selectedHospital)}
              className="btn-emergency mt-4 w-full py-3 text-sm"
            >
              <Send className="h-4 w-4" aria-hidden="true" />
              {!isOnline
                ? 'Offline — Live Submission Unavailable (Call 112)'
                : submitting
                ? 'Submitting Request…'
                : `Send Request to ${selectedHospital ? selectedHospital.name.split(' ').slice(0, 3).join(' ') : 'Select a Hospital'}`}
            </button>
            {(!isOnline || (formError && !requiresAuthError)) && (
              <button
                type="button"
                onClick={handleSaveOfflineDraft}
                className="btn-secondary mt-2 w-full border-amber-400 text-xs font-semibold text-amber-900 dark:border-amber-700 dark:text-amber-200"
              >
                Save Draft Locally (Offline · UNSENT)
              </button>
            )}
            {savedDraftNotice && (
              <div role="status" className="mt-2 rounded-xl border border-amber-400 bg-amber-50 px-3 py-2 text-[11px] font-medium text-amber-950 dark:border-amber-700 dark:bg-amber-950/50 dark:text-amber-100">
                {savedDraftNotice}{' '}
                <Link to="/emergency-offline" className="font-bold underline">View Saved Drafts →</Link>
              </div>
            )}
            <p className="mt-2 text-center text-[11px] text-slate-600">
              Status starts as <strong>Pending Hospital Confirmation</strong> — never auto-accepted or dispatched.
            </p>
          </div>
        </section>

        {/* RIGHT: Map (rendered only after location/match is populated) + Ranked Hospital Results */}
        <div className="space-y-5 lg:col-span-7">
          <section id="emergency-map" aria-label="Hospital recommendation map" className="scroll-mt-24">
            {rankedHospitals.length > 0 && form.location_label ? (
              <>
                <div className="lg:hidden">
                  <LeafletMap
                    patientLocation={{ label: form.location_label, lat: Number(form.lat), lng: Number(form.lng) }}
                    hospitals={rankedHospitals}
                    selectedHospitalId={selectedHospId}
                    onSelectHospital={(h) => setSelectedHospId(h.id)}
                    height="260px"
                  />
                </div>
                <div className="hidden lg:block">
                  <LeafletMap
                    patientLocation={{ label: form.location_label, lat: Number(form.lat), lng: Number(form.lng) }}
                    hospitals={rankedHospitals}
                    selectedHospitalId={selectedHospId}
                    onSelectHospital={(h) => setSelectedHospId(h.id)}
                    height="340px"
                  />
                </div>
              </>
            ) : (
              <div className="card flex h-44 flex-col items-center justify-center p-6 text-center text-xs text-slate-600">
                <MapPin className="h-6 w-6 text-domain-emergency" aria-hidden="true" />
                <p className="mt-2 font-semibold text-navy-800">Enter your location &amp; run Match Finder to display the map</p>
              </div>
            )}
          </section>

          {activeMatch?.ranking_note && (
            <div className={`rounded-2xl border p-4 text-xs leading-relaxed ${
              activeMatch.bypassed_nearest
                ? 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text'
                : 'border-domain-records-border bg-domain-records-soft text-domain-records-text'
            }`}>
              <div className="flex items-start gap-2.5">
                <Activity className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <div>
                  <div className="font-bold">Why these hospitals are ranked in this order</div>
                  <p className="mt-0.5">{activeMatch.ranking_note}</p>
                </div>
              </div>
            </div>
          )}

          {activeMatch?.alternative_guidance && (
            <div role="alert" className="rounded-2xl border border-domain-emergency-border bg-domain-emergency-soft p-4 text-xs text-domain-emergency-text">
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-domain-emergency" aria-hidden="true" />
                <div>
                  <strong>{activeMatch.alternative_guidance.title}:</strong> {activeMatch.alternative_guidance.message}
                </div>
              </div>
            </div>
          )}

          <section id="emergency-matches" className="space-y-4 scroll-mt-24">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-navy-800">
                2. Ranked Suitable Facilities ({rankedHospitals.length})
              </h2>
              {matching && <span className="text-xs font-medium text-domain-hospital-text">Recalculating…</span>}
            </div>

            {rankedHospitals.map((h, index) => {
              const isSelected = h.id === selectedHospId;
              const isSaved = (store.saved_hospitals || []).includes(h.id);
              const isNearest = h.id === activeMatch?.nearest_hospital_id;

              return (
                <article
                  key={h.id}
                  aria-label={`Rank ${index + 1}: ${h.name}`}
                  className={`rounded-2xl border p-5 transition-all ${
                    isSelected
                      ? 'border-domain-hospital bg-white ring-2 ring-domain-hospital/20 shadow-card-hover'
                      : 'border-slate-200 bg-white shadow-card hover:border-slate-300'
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <button
                      type="button"
                      onClick={() => setSelectedHospId(h.id)}
                      aria-pressed={isSelected}
                      className="min-w-0 flex-1 rounded-xl text-left focus-visible:outline-offset-4"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`inline-flex h-6 min-w-[1.5rem] items-center justify-center rounded-full px-2 text-xs font-extrabold ${
                          index === 0 ? 'bg-domain-hospital text-white' : h.clinical_mismatch ? 'bg-slate-200 text-slate-700' : 'bg-navy-800 text-white'
                        }`}>
                          #{index + 1}
                        </span>
                        <TierBadge tier={h.suitability_tier} />
                        {isNearest && (
                          <span className="badge border border-slate-200 bg-slate-100 text-slate-700">
                            <MapPin className="h-3 w-3" aria-hidden="true" /> Nearest ({h.distance_km} km)
                          </span>
                        )}
                      </div>
                      <h3 className="mt-2 text-base font-bold text-navy-800">{h.name}</h3>
                      <p className="text-xs text-slate-600">
                        {h.district} · {h.tier} · {h.distance_km} km · ~{h.eta_mins} min (estimate)
                      </p>
                    </button>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => toggleSavedHospital(h.id)}
                        className="touch-target rounded-lg border border-slate-200 p-2 text-slate-500 transition hover:bg-slate-50 hover:text-domain-hospital-text"
                        aria-label={isSaved ? `Remove ${h.name} from saved hospitals` : `Save ${h.name}`}
                        title={isSaved ? 'Remove bookmark' : 'Save hospital'}
                      >
                        {isSaved ? <BookmarkCheck className="h-4 w-4 text-domain-hospital" aria-hidden="true" /> : <Bookmark className="h-4 w-4" aria-hidden="true" />}
                      </button>
                      <div className="rounded-xl border border-domain-hospital-border bg-domain-hospital-soft px-3 py-1.5 text-center">
                        <div className={`text-xl font-extrabold leading-none ${h.clinical_mismatch ? 'text-slate-600' : 'text-domain-hospital-text'}`}>
                          {h.match_score}
                        </div>
                        <div className="mt-0.5 text-[11px] font-bold uppercase text-slate-600">Fit</div>
                      </div>
                    </div>
                  </div>

                  {/* Domain-Coloured Capacity & Doctor Summary */}
                  <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-slate-50 p-3 text-xs sm:grid-cols-4">
                    <div>
                      <span className="text-[11px] font-semibold uppercase text-domain-capacity-text">Beds Open</span>
                      <div className="mt-0.5 flex items-center gap-1 font-bold text-navy-800">
                        <BedDouble className="h-3.5 w-3.5 text-domain-capacity" aria-hidden="true" /> {h.available_beds}/{h.total_beds}
                      </div>
                    </div>
                    <div>
                      <span className="text-[11px] font-semibold uppercase text-domain-capacity-text">ICU Open</span>
                      <div className="mt-0.5 font-bold text-navy-800">{h.icu_available}/{h.icu_total}</div>
                    </div>
                    <div>
                      <span className="text-[11px] font-semibold uppercase text-domain-capacity-text">ER Bays</span>
                      <div className="mt-0.5 font-bold text-navy-800">{h.er_available}/{h.er_capacity}</div>
                    </div>
                    <div>
                      <span className="text-[11px] font-semibold uppercase text-domain-doctor-text">Doctors</span>
                      <div className="mt-0.5 flex items-center gap-1 font-bold text-navy-800">
                        <Stethoscope className="h-3.5 w-3.5 text-domain-doctor" aria-hidden="true" /> {h.doctors_on_duty} (sim)
                      </div>
                    </div>
                  </div>

                  {/* Compact Top Explainability */}
                  <div className="mt-3 grid gap-2 text-xs sm:grid-cols-2">
                    <div className="space-y-1">
                      {h.reasons.slice(0, 2).map((r) => (
                        <div key={r} className="flex items-start gap-1.5 text-slate-700">
                          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-domain-hospital" aria-hidden="true" />
                          <span>{r}</span>
                        </div>
                      ))}
                    </div>
                    <div className="space-y-1">
                      {h.warnings.slice(0, 2).map((w) => (
                        <div key={w} className="flex items-start gap-1.5 text-domain-route-text">
                          <Clock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-domain-route" aria-hidden="true" />
                          <span>{w}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Collapsible Score Breakdown to keep mobile cards scannable */}
                  <details className="group mt-3 rounded-xl border border-slate-100 bg-slate-50/60 px-3 py-2">
                    <summary className="flex cursor-pointer list-none items-center justify-between text-[11px] font-bold text-slate-700">
                      <span>Score breakdown &amp; notes ({h.match_score}/100)</span>
                      <ChevronDown className="h-3.5 w-3.5 text-slate-500 transition group-open:rotate-180" aria-hidden="true" />
                    </summary>
                    <div className="mt-2.5 grid grid-cols-3 gap-2 sm:grid-cols-6">
                      {[
                        ['Speciality', h.score_breakdown.speciality, 30],
                        ['Equipment', h.score_breakdown.equipment, 20],
                        ['Facilities', h.score_breakdown.facilities, 15],
                        ['Capacity', h.score_breakdown.capacity, 18],
                        ['Doctors', h.score_breakdown.doctors, 9],
                        ['Travel', h.score_breakdown.travel_time, 8],
                      ].map(([label, val, max]) => (
                        <div key={label} className="text-[11px]">
                          <div className="flex justify-between text-slate-600">
                            <span>{label}</span>
                            <span className="font-semibold text-navy-800">{Math.round(val)}</span>
                          </div>
                          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-200">
                            <div
                              className={`h-full rounded-full ${h.clinical_mismatch ? 'bg-slate-500' : 'bg-domain-hospital'}`}
                              style={{ width: `${Math.min(100, (val / max) * 100)}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </details>

                  {/* Footer Actions */}
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <AcceptanceBadge status={h.acceptance_status} />
                      <FreshnessBadge hospital={h} />
                    </div>
                    <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
                      <Link
                        to={`/hospitals/${h.id}`}
                        className="btn-secondary flex-1 px-3 py-1.5 text-xs sm:flex-none"
                      >
                        View Details <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                      <button
                        type="button"
                        disabled={submitting}
                        onClick={() => handleSubmitRequest(h)}
                        className="btn-primary flex-1 px-3.5 py-1.5 text-xs sm:flex-none"
                      >
                        Select &amp; Send Request
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </section>
        </div>
      </div>
    </div>
  );
}
