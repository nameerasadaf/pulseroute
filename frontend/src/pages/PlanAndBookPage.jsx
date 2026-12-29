import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Ambulance,
  ArrowLeft,
  ArrowRight,
  Building2,
  Calendar,
  CalendarCheck2,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  MapPin,
  PhoneCall,
  RefreshCw,
  Search,
  Stethoscope,
  Video,
  XCircle,
} from 'lucide-react';
import { api } from '../lib/api';
import { useApp } from '../context/AppContext';
import { useTheme } from '../lib/theme';
import { DomainHero } from '../components/DomainVisuals';

const VALID_TABS = ['ambulance', 'doctors', 'bookings'];

function defaultDatePlusDays(days = 1) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

const BOOKING_BADGE = {
  PENDING_PROVIDER_CONFIRMATION: 'border-amber-200 bg-amber-50 text-amber-800',
  REQUESTED: 'border-amber-200 bg-amber-50 text-amber-800',
  CONFIRMED: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  COMPLETED: 'border-sky-200 bg-sky-50 text-sky-800',
  CANCELLED: 'border-slate-300 bg-slate-100 text-slate-600',
  NO_SHOW: 'border-slate-300 bg-slate-100 text-slate-600',
};

export default function PlanAndBookPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get('tab') || 'ambulance';
  const activeTab = VALID_TABS.includes(rawTab) ? rawTab : 'doctors';

  const { store, currentUser, showToast } = useApp();
  const { setThemeOverride } = useTheme();

  useEffect(() => {
    setThemeOverride(activeTab === 'ambulance' ? 'route' : activeTab === 'doctors' ? 'doctor' : 'records');
    return () => setThemeOverride(null);
  }, [activeTab, setThemeOverride]);

  const setTab = (next) => setSearchParams({ tab: next });

  // --- B2: Scheduled Ambulance 4-Step Wizard State ---
  const [ambStep, setAmbStep] = useState(1);
  const [tiers, setTiers] = useState([]);
  const [ambForm, setAmbForm] = useState({
    pickup_label: 'Banjara Hills, Hyderabad',
    destination_hospital_id: '',
    destination_label: '',
    scheduled_date: defaultDatePlusDays(1),
    scheduled_time: '10:30',
    journey_type: 'one_way',
    tier_id: 'patient_transport',
    wheelchair_required: false,
    stretcher_required: true,
    oxygen_required: false,
    attendant_required: false,
    notes: '',
  });
  const [estimate, setEstimate] = useState(null);
  const [estLoading, setEstLoading] = useState(false);
  const [ambSubmitLoading, setAmbSubmitLoading] = useState(false);
  const [ambConfirmed, setAmbConfirmed] = useState(null);
  const [ambError, setAmbError] = useState('');

  useEffect(() => {
    api.planBookAmbulanceOptions().then((res) => setTiers(res.tiers || [])).catch(() => {});
  }, []);

  const fetchEstimate = async () => {
    setEstLoading(true);
    setAmbError('');
    const hosp = (store.hospitals || []).find((h) => h.id === ambForm.destination_hospital_id);
    try {
      const res = await api.planBookAmbulanceEstimate({
        tier_id: ambForm.tier_id,
        pickup_lat: 17.4156,
        pickup_lng: 78.4346,
        dest_lat: hosp ? hosp.lat : 17.4399,
        dest_lng: hosp ? hosp.lng : 78.4983,
        journey_type: ambForm.journey_type,
        oxygen_required: ambForm.oxygen_required,
        attendant_required: ambForm.attendant_required,
      });
      setEstimate(res);
      setAmbStep(3);
    } catch (err) {
      setAmbError(err.message || 'Unable to compute fare estimate.');
    } finally {
      setEstLoading(false);
    }
  };

  const handleSubmitAmbulance = async () => {
    if (!currentUser) {
      showToast('Sign in required', 'Please sign in as a Patient to submit a scheduled ambulance request.', 'warning');
      return;
    }
    setAmbSubmitLoading(true);
    setAmbError('');
    try {
      const hosp = (store.hospitals || []).find((h) => h.id === ambForm.destination_hospital_id);
      const res = await api.planBookCreateAmbulance({
        ...ambForm,
        destination_label: hosp ? hosp.name : ambForm.destination_label || 'Hyderabad Clinic',
        destination_hospital_id: ambForm.destination_hospital_id || null,
        dest_lat: hosp ? hosp.lat : 17.4399,
        dest_lng: hosp ? hosp.lng : 78.4983,
      });
      setAmbConfirmed(res.booking);
      setAmbStep(4);
      showToast('Scheduled Request Submitted', `${res.booking.id} — Pending provider confirmation (Simulated).`, 'success');
    } catch (err) {
      setAmbError(err.message || 'Could not submit ambulance booking request.');
    } finally {
      setAmbSubmitLoading(false);
    }
  };

  // --- B3: Doctor Discovery & Slot Booking State ---
  const [docFilters, setDocFilters] = useState({ search: '', speciality: '', hospital_id: '', mode: '', max_fee: '' });
  const [doctors, setDoctors] = useState([]);
  const [docLoading, setDocLoading] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [aptMode, setAptMode] = useState('in_person');
  const [aptDate, setAptDate] = useState(defaultDatePlusDays(1));
  const [slots, setSlots] = useState([]);
  const [slotsLoading, setSlotsLoading] = useState(false);
  const [selectedSlot, setSelectedSlot] = useState('');
  const [aptReason, setAptReason] = useState('');
  const [aptSubmitting, setAptSubmitting] = useState(false);
  const [aptConfirmed, setAptConfirmed] = useState(null);
  const [docError, setDocError] = useState('');

  const loadDoctors = useCallback(async (f = docFilters) => {
    setDocLoading(true);
    setDocError('');
    try {
      const res = await api.planBookSearchDoctors(f);
      setDoctors(res.doctors || []);
    } catch (err) {
      setDocError(err.message || 'Unable to load doctors.');
    } finally {
      setDocLoading(false);
    }
  }, [docFilters]);

  useEffect(() => {
    if (activeTab === 'doctors') loadDoctors(docFilters);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab]);

  useEffect(() => {
    if (!selectedDoc) return;
    setSlotsLoading(true);
    setSelectedSlot('');
    api
      .planBookDoctorSlots(selectedDoc.id, aptDate, aptMode)
      .then((res) => setSlots(res.slots || []))
      .catch(() => setSlots([]))
      .finally(() => setSlotsLoading(false));
  }, [selectedDoc, aptDate, aptMode]);

  const specialities = useMemo(
    () => Array.from(new Set((store.doctors || []).map((d) => d.speciality).filter(Boolean))).sort(),
    [store.doctors]
  );

  const handleBookAppointment = async (e) => {
    e.preventDefault();
    if (!currentUser) {
      showToast('Sign in required', 'Please sign in as a Patient to book an appointment.', 'warning');
      return;
    }
    if (!selectedDoc || !selectedSlot) return;
    setAptSubmitting(true);
    setDocError('');
    try {
      const res = await api.planBookCreateAppointment({
        doctor_id: selectedDoc.id,
        consultation_mode: aptMode,
        scheduled_date: aptDate,
        slot_time: selectedSlot,
        reason: aptReason.trim() || 'Follow-up consultation',
      });
      setAptConfirmed(res.appointment);
      showToast('Appointment Requested', `${res.appointment.id} — Pending confirmation (Simulated).`, 'success');
      // Refresh slot availability
      const updated = await api.planBookDoctorSlots(selectedDoc.id, aptDate, aptMode);
      setSlots(updated.slots || []);
      setSelectedSlot('');
    } catch (err) {
      setDocError(err.message || 'Could not submit appointment request.');
    } finally {
      setAptSubmitting(false);
    }
  };

  // --- B6: My Bookings State ---
  const [myBookings, setMyBookings] = useState({ bookings: [], upcoming: [], pending: [], completed: [], cancelled: [] });
  const [bookingFilter, setBookingFilter] = useState('all');
  const [bookingsLoading, setBookingsLoading] = useState(false);
  const [bookingsError, setBookingsError] = useState('');
  const [rescheduleTarget, setRescheduleTarget] = useState(null);
  const [rescheduleDate, setRescheduleDate] = useState(defaultDatePlusDays(2));
  const [rescheduleTime, setRescheduleTime] = useState('11:00');
  const [expandedHistoryId, setExpandedHistoryId] = useState(null);

  const loadBookings = useCallback(async () => {
    if (!currentUser) return;
    setBookingsLoading(true);
    setBookingsError('');
    try {
      const res = await api.planBookMyBookings();
      setMyBookings(res);
    } catch (err) {
      setBookingsError(err.message || 'Unable to load bookings.');
    } finally {
      setBookingsLoading(false);
    }
  }, [currentUser]);

  useEffect(() => {
    if (activeTab === 'bookings') loadBookings();
  }, [activeTab, loadBookings]);

  const visibleBookings = useMemo(() => {
    if (bookingFilter === 'all') return myBookings.bookings || [];
    return myBookings[bookingFilter] || [];
  }, [myBookings, bookingFilter]);

  const handleCancelBooking = async (b) => {
    try {
      if (b.booking_type === 'ambulance') {
        await api.planBookCancelAmbulance(b.id, { reason: 'Cancelled via My Bookings' });
      } else {
        await api.planBookCancelAppointment(b.id, { reason: 'Cancelled via My Bookings' });
      }
      showToast('Booking Cancelled', `${b.id} has been cancelled.`, 'info');
      await loadBookings();
    } catch (err) {
      setBookingsError(err.message || 'Unable to cancel booking.');
    }
  };

  const handleRescheduleSubmit = async (e) => {
    e.preventDefault();
    if (!rescheduleTarget) return;
    try {
      if (rescheduleTarget.booking_type === 'ambulance') {
        await api.planBookRescheduleAmbulance(rescheduleTarget.id, {
          scheduled_date: rescheduleDate,
          scheduled_time: rescheduleTime,
        });
      } else {
        await api.planBookRescheduleAppointment(rescheduleTarget.id, {
          scheduled_date: rescheduleDate,
          scheduled_time: rescheduleTime,
        });
      }
      showToast('Booking Rescheduled', `${rescheduleTarget.id} moved to ${rescheduleDate} ${rescheduleTime}.`, 'success');
      setRescheduleTarget(null);
      await loadBookings();
    } catch (err) {
      setBookingsError(err.message || 'Could not reschedule booking.');
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">
      <DomainHero
        domain={activeTab === 'ambulance' ? 'route' : activeTab === 'bookings' ? 'records' : 'doctor'}
        badge="Plan & Book · Non-Emergency · Simulated"
        title={
          activeTab === 'ambulance'
            ? 'Scheduled Non-Emergency Transport'
            : activeTab === 'bookings'
            ? 'My Scheduled Bookings'
            : 'Find a Doctor & Book Consultation'
        }
        subtitle="Book online or in-person consultations independently — no ambulance booking required."
      />

      {/* Domain Tabs */}
      <div role="tablist" aria-label="Plan and Book sections" className="mt-6 flex flex-wrap gap-2">
        {[
          { id: 'doctors', label: 'Find Doctor & Book', icon: Stethoscope, cls: activeTab === 'doctors' ? 'bg-indigo-600 text-white border-indigo-600' : 'bg-white text-indigo-800 border-indigo-200 hover:bg-indigo-50' },
          { id: 'bookings', label: 'My Bookings', icon: CalendarCheck2, cls: activeTab === 'bookings' ? 'bg-sky-700 text-white border-sky-700' : 'bg-white text-sky-800 border-sky-200 hover:bg-sky-50' },
          { id: 'ambulance', label: 'Scheduled Transport', icon: Ambulance, cls: activeTab === 'ambulance' ? 'bg-amber-600 text-white border-amber-600' : 'bg-white text-amber-800 border-amber-200 hover:bg-amber-50' },
        ].map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={activeTab === t.id}
            onClick={() => setTab(t.id)}
            className={`inline-flex items-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-semibold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-tealcare ${t.cls}`}
          >
            <t.icon className="h-4 w-4" aria-hidden="true" /> {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: SCHEDULED AMBULANCE (AMBER) */}
      {activeTab === 'ambulance' && (
        <div role="tabpanel" className="mt-6 card border border-amber-200/80 bg-white p-5 sm:p-7">
          {/* Progress stepper */}
          <ol className="mb-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {['1. Journey', '2. Requirements', '3. Review Estimate', '4. Submitted'].map((label, idx) => {
              const s = idx + 1;
              const active = ambStep === s;
              const done = ambStep > s;
              return (
                <li key={label} className={`rounded-xl border px-3 py-2 text-xs font-semibold ${
                  active ? 'border-amber-500 bg-amber-50 text-amber-900' : done ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-slate-200 bg-slate-50 text-slate-500'
                }`}>
                  {label}
                </li>
              );
            })}
          </ol>

          {ambError && (
            <div role="alert" className="mb-4 flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
              <XCircle className="h-4 w-4 shrink-0" aria-hidden="true" /> {ambError}
            </div>
          )}

          {ambStep === 1 && (
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-xs font-semibold text-navy-800">
                Pickup Location
                <input
                  type="text"
                  className="input-field mt-1.5"
                  value={ambForm.pickup_label}
                  onChange={(e) => setAmbForm((f) => ({ ...f, pickup_label: e.target.value }))}
                />
              </label>
              <label className="block text-xs font-semibold text-navy-800">
                Destination Hospital (optional)
                <select
                  className="input-field mt-1.5"
                  value={ambForm.destination_hospital_id}
                  onChange={(e) => setAmbForm((f) => ({ ...f, destination_hospital_id: e.target.value }))}
                >
                  <option value="">Custom destination address…</option>
                  {(store.hospitals || []).map((h) => (
                    <option key={h.id} value={h.id}>{h.name} ({h.district})</option>
                  ))}
                </select>
              </label>
              {!ambForm.destination_hospital_id && (
                <label className="block text-xs font-semibold text-navy-800 sm:col-span-2">
                  Custom Destination Address
                  <input
                    type="text"
                    placeholder="Clinic, diagnostic centre, or home address"
                    className="input-field mt-1.5"
                    value={ambForm.destination_label}
                    onChange={(e) => setAmbForm((f) => ({ ...f, destination_label: e.target.value }))}
                  />
                </label>
              )}
              <label className="block text-xs font-semibold text-navy-800">
                Scheduled Date
                <input
                  type="date"
                  min={defaultDatePlusDays(0)}
                  className="input-field mt-1.5"
                  value={ambForm.scheduled_date}
                  onChange={(e) => setAmbForm((f) => ({ ...f, scheduled_date: e.target.value }))}
                />
              </label>
              <label className="block text-xs font-semibold text-navy-800">
                Pickup Time
                <input
                  type="time"
                  className="input-field mt-1.5"
                  value={ambForm.scheduled_time}
                  onChange={(e) => setAmbForm((f) => ({ ...f, scheduled_time: e.target.value }))}
                />
              </label>
              <div className="sm:col-span-2 flex flex-wrap items-center justify-between gap-3 pt-2">
                <div className="flex gap-2">
                  {[['one_way', 'One-Way'], ['return', 'Return Journey']].map(([val, lbl]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setAmbForm((f) => ({ ...f, journey_type: val }))}
                      className={`rounded-xl border px-3.5 py-2 text-xs font-semibold ${
                        ambForm.journey_type === val ? 'border-amber-600 bg-amber-50 text-amber-900' : 'border-slate-200 bg-white text-slate-600'
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (!ambForm.pickup_label.trim()) {
                      setAmbError('Please enter a pickup location.');
                      return;
                    }
                    if (!ambForm.destination_hospital_id && !ambForm.destination_label.trim()) {
                      setAmbError('Please select a hospital or enter a destination address.');
                      return;
                    }
                    setAmbError('');
                    setAmbStep(2);
                  }}
                  className="btn-primary bg-amber-600 hover:bg-amber-700"
                >
                  Continue <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </div>
          )}

          {ambStep === 2 && (
            <div className="space-y-5">
              <div className="grid gap-3 md:grid-cols-2">
                {tiers.map((tier) => (
                  <button
                    key={tier.id}
                    type="button"
                    onClick={() => setAmbForm((f) => ({ ...f, tier_id: tier.id }))}
                    className={`rounded-2xl border p-4 text-left transition ${
                      ambForm.tier_id === tier.id ? 'border-amber-500 bg-amber-50/70 ring-1 ring-amber-400' : 'border-slate-200 bg-white hover:border-amber-200'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-sm font-bold text-navy-800">{tier.label}</span>
                      <span className="text-xs font-bold text-amber-800">₹{tier.base_fare_inr} base</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-600">{tier.description}</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {(tier.equipment || []).map((eq) => (
                        <span key={eq} className="rounded-md bg-white/90 border border-slate-200 px-2 py-0.5 text-[10px] font-medium text-slate-600">{eq}</span>
                      ))}
                    </div>
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap gap-4 text-xs font-medium text-navy-800">
                {[
                  ['wheelchair_required', 'Wheelchair ramp needed'],
                  ['stretcher_required', 'Stretcher needed'],
                  ['oxygen_required', 'Oxygen support (+₹350 est.)'],
                  ['attendant_required', 'Extra attendant (+₹250 est.)'],
                ].map(([key, lbl]) => (
                  <label key={key} className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={ambForm[key]}
                      onChange={(e) => setAmbForm((f) => ({ ...f, [key]: e.target.checked }))}
                      className="rounded border-slate-300 text-amber-600"
                    />
                    {lbl}
                  </label>
                ))}
              </div>
              <label className="block text-xs font-semibold text-navy-800">
                Assistance Notes (optional — no sensitive clinical history required)
                <textarea rows={2} className="input-field mt-1.5" value={ambForm.notes} onChange={(e) => setAmbForm((f) => ({ ...f, notes: e.target.value }))} />
              </label>
              <div className="flex justify-between gap-3">
                <button type="button" onClick={() => setAmbStep(1)} className="btn-secondary">
                  <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back
                </button>
                <button type="button" disabled={estLoading} onClick={fetchEstimate} className="btn-primary bg-amber-600 hover:bg-amber-700">
                  {estLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                  Review Cost Estimate <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </div>
          )}

          {ambStep === 3 && estimate && (
            <div className="space-y-5">
              <div className="grid gap-4 md:grid-cols-2">
                <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 text-xs space-y-2">
                  <h3 className="text-sm font-bold text-navy-800">Journey Summary</h3>
                  <p className="flex items-center gap-1.5 text-slate-700"><MapPin className="h-3.5 w-3.5 text-amber-700" /> From: <strong>{ambForm.pickup_label}</strong></p>
                  <p className="flex items-center gap-1.5 text-slate-700"><Building2 className="h-3.5 w-3.5 text-amber-700" /> To: <strong>{(store.hospitals || []).find((h) => h.id === ambForm.destination_hospital_id)?.name || ambForm.destination_label || 'Hyderabad Clinic'}</strong></p>
                  <p className="flex items-center gap-1.5 text-slate-700"><Calendar className="h-3.5 w-3.5 text-amber-700" /> {ambForm.scheduled_date} at {ambForm.scheduled_time} ({ambForm.journey_type.replace('_', ' ')})</p>
                  <p className="text-slate-600">Est. Distance: <strong>{estimate.estimated_distance_km} km</strong> · Est. Duration: <strong>{estimate.estimated_duration_mins} min</strong></p>
                </div>
                <div className="rounded-2xl border border-amber-200 bg-amber-50/50 p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-bold text-navy-800">Estimate Breakdown (INR)</h3>
                    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-900">ESTIMATE ONLY</span>
                  </div>
                  <dl className="mt-3 space-y-1.5 text-slate-700">
                    <div className="flex justify-between"><dt>Base fare</dt><dd>₹{estimate.breakdown.base_fare_inr.toFixed(2)}</dd></div>
                    <div className="flex justify-between"><dt>Distance fare</dt><dd>₹{estimate.breakdown.distance_fare_inr.toFixed(2)}</dd></div>
                    <div className="flex justify-between"><dt>Oxygen add-on</dt><dd>₹{estimate.breakdown.oxygen_addon_inr.toFixed(2)}</dd></div>
                    <div className="flex justify-between"><dt>Attendant add-on</dt><dd>₹{estimate.breakdown.attendant_addon_inr.toFixed(2)}</dd></div>
                    <div className="flex justify-between border-t border-amber-200 pt-2 text-sm font-bold text-navy-800"><dt>Estimated Total</dt><dd>₹{estimate.breakdown.total_estimate_inr.toFixed(2)}</dd></div>
                  </dl>
                </div>
              </div>
              <p className="flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-[11px] text-slate-600">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
                {estimate.disclaimer}
              </p>
              <div className="flex justify-between gap-3">
                <button type="button" onClick={() => setAmbStep(2)} className="btn-secondary">
                  <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back
                </button>
                <button type="button" disabled={ambSubmitLoading} onClick={handleSubmitAmbulance} className="btn-primary bg-amber-600 hover:bg-amber-700">
                  {ambSubmitLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                  Submit Booking Request
                </button>
              </div>
            </div>
          )}

          {ambStep === 4 && ambConfirmed && (
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-6 text-center">
              <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-700" aria-hidden="true" />
              <h2 className="mt-3 font-display text-xl font-bold text-navy-800">Scheduled Request Submitted</h2>
              <p className="mt-1 font-mono text-sm font-bold text-amber-800">{ambConfirmed.id}</p>
              <p className="mx-auto mt-2 max-w-lg text-xs text-slate-700">
                Status: <strong>{ambConfirmed.status.replaceAll('_', ' ')}</strong>. This is a simulated request — no real ambulance has been booked or dispatched.
              </p>
              <div className="mt-5 flex flex-wrap justify-center gap-3">
                <button type="button" onClick={() => setTab('bookings')} className="btn-primary">View My Bookings</button>
                <button type="button" onClick={() => { setAmbStep(1); setAmbConfirmed(null); setEstimate(null); }} className="btn-secondary">New Request</button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: DOCTOR DISCOVERY & APPOINTMENTS (INDIGO) */}
      {activeTab === 'doctors' && (
        <div role="tabpanel" className="mt-6 space-y-5">
          <div className="card grid gap-3 border border-indigo-200/80 bg-white p-4 sm:grid-cols-2 lg:grid-cols-6">
            <div className="relative lg:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" aria-hidden="true" />
              <input
                type="search"
                aria-label="Search doctors"
                placeholder="Search doctor, speciality, or hospital…"
                className="input-field pl-9 text-xs"
                value={docFilters.search}
                onChange={(e) => setDocFilters((f) => ({ ...f, search: e.target.value }))}
              />
            </div>
            <select aria-label="Filter speciality" className="input-field text-xs" value={docFilters.speciality} onChange={(e) => setDocFilters((f) => ({ ...f, speciality: e.target.value }))}>
              <option value="">All specialities</option>
              {specialities.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <select aria-label="Filter hospital" className="input-field text-xs" value={docFilters.hospital_id} onChange={(e) => setDocFilters((f) => ({ ...f, hospital_id: e.target.value }))}>
              <option value="">All hospitals</option>
              {(store.hospitals || []).map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
            </select>
            <select aria-label="Filter mode" className="input-field text-xs" value={docFilters.mode} onChange={(e) => setDocFilters((f) => ({ ...f, mode: e.target.value }))}>
              <option value="">Any mode</option>
              <option value="in_person">In-Person</option>
              <option value="video">Video</option>
            </select>
            <div className="flex gap-2">
              <input
                type="number"
                min="0"
                step="100"
                aria-label="Maximum consultation fee in INR"
                placeholder="Max ₹"
                className="input-field w-24 text-xs"
                value={docFilters.max_fee}
                onChange={(e) => setDocFilters((f) => ({ ...f, max_fee: e.target.value }))}
              />
              <button type="button" onClick={() => loadDoctors(docFilters)} className="btn-primary flex-1 justify-center bg-indigo-600 text-xs hover:bg-indigo-700">
                Filter
              </button>
            </div>
          </div>

          {docError && (
            <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">{docError}</div>
          )}

          <div className="grid gap-5 lg:grid-cols-3">
            <div className="space-y-3 lg:col-span-2">
              {docLoading ? (
                <div className="card flex items-center gap-2 p-6 text-xs text-slate-500">
                  <Loader2 className="h-4 w-4 animate-spin" /> Searching verified doctors…
                </div>
              ) : doctors.length === 0 ? (
                <div className="card p-6 text-center text-xs text-slate-500">
                  No verified doctors with published availability match your filters yet.
                </div>
              ) : (
                doctors.map((d) => (
                  <div
                    key={d.id}
                    className={`card flex flex-wrap items-center justify-between gap-4 border p-4 transition ${
                      selectedDoc?.id === d.id ? 'border-indigo-500 bg-indigo-50/40' : 'border-slate-200 bg-white'
                    }`}
                  >
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-bold text-navy-800">{d.name}</h3>
                        <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-bold text-indigo-700">
                          {d.is_simulated === false ? 'Verified Schedule' : 'Simulated Schedule'}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs font-medium text-indigo-700">{d.speciality}</p>
                      <p className="mt-1 text-xs text-slate-600">{d.hospital_name} · {d.experience_years ?? '—'} yrs · Fee: <strong>{d.consultation_fee || 'N/A'}</strong></p>
                    </div>
                    <button
                      type="button"
                      onClick={() => { setSelectedDoc(d); setAptConfirmed(null); }}
                      className="btn-doctor px-3.5 py-2 text-xs"
                    >
                      Select &amp; Book
                    </button>
                  </div>
                ))
              )}
            </div>

            <div className="card h-fit border border-indigo-200 bg-white p-5">
              {!selectedDoc ? (
                <div className="py-8 text-center text-xs text-slate-500">
                  <Stethoscope className="mx-auto h-8 w-8 text-indigo-300" aria-hidden="true" />
                  <p className="mt-2 font-semibold text-navy-800">Select a doctor to view slots</p>
                  <p className="mt-1">All slots shown are explicitly simulated demo schedules.</p>
                </div>
              ) : aptConfirmed ? (
                <div className="text-center">
                  <CheckCircle2 className="mx-auto h-9 w-9 text-emerald-700" aria-hidden="true" />
                  <h3 className="mt-2 text-base font-bold text-navy-800">Appointment Requested</h3>
                  <p className="mt-1 font-mono text-xs font-bold text-indigo-700">{aptConfirmed.id}</p>
                  <p className="mt-2 text-xs text-slate-600">{aptConfirmed.doctor_name} · {aptConfirmed.date_time}</p>
                  <p className="mt-1 text-[11px] text-amber-800">Pending confirmation (Simulated)</p>
                  <button type="button" onClick={() => setTab('bookings')} className="btn-primary mt-4 w-full justify-center bg-indigo-600 text-xs">
                    View My Bookings
                  </button>
                </div>
              ) : (
                <form onSubmit={handleBookAppointment} className="space-y-4">
                  <div>
                    <h3 className="text-sm font-bold text-navy-800">{selectedDoc.name}</h3>
                    <p className="text-xs text-indigo-700">{selectedDoc.speciality} · {selectedDoc.consultation_fee}</p>
                  </div>
                  <div className="flex gap-2">
                    {[['in_person', 'In-Person', Building2], ['video', 'Video', Video]].map(([val, lbl, Icon]) => (
                      <button
                        key={val}
                        type="button"
                        onClick={() => setAptMode(val)}
                        className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border py-2 text-xs font-semibold ${
                          aptMode === val ? 'border-indigo-600 bg-indigo-50 text-indigo-800' : 'border-slate-200 bg-white text-slate-600'
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" aria-hidden="true" /> {lbl}
                      </button>
                    ))}
                  </div>
                  <label className="block text-xs font-semibold text-navy-800">
                    Preferred Date
                    <input type="date" min={defaultDatePlusDays(0)} className="input-field mt-1" value={aptDate} onChange={(e) => setAptDate(e.target.value)} />
                  </label>
                  <div>
                    <div className="text-xs font-semibold text-navy-800">Available Slots (Simulated)</div>
                    {slotsLoading ? (
                      <div className="mt-2 flex items-center gap-1.5 text-xs text-slate-500"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading…</div>
                    ) : (
                      <div className="mt-2 grid grid-cols-3 gap-1.5">
                        {slots.map((s) => (
                          <button
                            key={s.time}
                            type="button"
                            disabled={!s.available}
                            onClick={() => setSelectedSlot(s.time)}
                            className={`rounded-lg border py-1.5 text-xs font-semibold transition ${
                              !s.available
                                ? 'cursor-not-allowed border-slate-200 bg-slate-100 text-slate-400 line-through'
                                : selectedSlot === s.time
                                ? 'border-indigo-600 bg-indigo-600 text-white'
                                : 'border-slate-200 bg-white text-navy-800 hover:border-indigo-400'
                            }`}
                          >
                            {s.time}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                  <label className="block text-xs font-semibold text-navy-800">
                    Reason for Visit
                    <textarea rows={2} required minLength={3} className="input-field mt-1 text-xs" value={aptReason} onChange={(e) => setAptReason(e.target.value)} placeholder="e.g. Follow-up check" />
                  </label>
                  <button type="submit" disabled={!selectedSlot || aptSubmitting} className="btn-primary w-full justify-center bg-indigo-600 text-xs hover:bg-indigo-700 disabled:opacity-50">
                    {aptSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                    Request Appointment
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: MY BOOKINGS (SKY) */}
      {activeTab === 'bookings' && (
        <div role="tabpanel" className="mt-6 space-y-4">
          {!currentUser ? (
            <div className="card p-8 text-center">
              <p className="text-sm font-semibold text-navy-800">Sign in to view and manage your scheduled bookings.</p>
              <Link to="/login" className="btn-primary mt-4">Sign In</Link>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1.5">
                  {[
                    ['all', `All (${myBookings.bookings?.length || 0})`],
                    ['pending', `Pending (${myBookings.pending?.length || 0})`],
                    ['upcoming', `Upcoming (${myBookings.upcoming?.length || 0})`],
                    ['completed', `Completed (${myBookings.completed?.length || 0})`],
                    ['cancelled', `Cancelled (${myBookings.cancelled?.length || 0})`],
                  ].map(([k, lbl]) => (
                    <button
                      key={k}
                      type="button"
                      onClick={() => setBookingFilter(k)}
                      className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                        bookingFilter === k ? 'border-sky-700 bg-sky-700 text-white' : 'border-slate-200 bg-white text-slate-700'
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
                <button type="button" onClick={loadBookings} className="btn-secondary py-1.5 text-xs">
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Refresh
                </button>
              </div>

              {bookingsError && (
                <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">{bookingsError}</div>
              )}

              {bookingsLoading ? (
                <div className="card flex items-center gap-2 p-6 text-xs text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Loading bookings…</div>
              ) : visibleBookings.length === 0 ? (
                <div className="card p-8 text-center text-xs text-slate-500">No bookings in this category yet.</div>
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {visibleBookings.map((b) => {
                    const st = String(b.status || '').toUpperCase();
                    const isAmb = b.booking_type === 'ambulance';
                    const isTerminal = ['CANCELLED', 'COMPLETED', 'NO_SHOW'].includes(st);
                    return (
                      <div key={b.id} className="card border border-sky-200/80 bg-white p-5">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-xs font-bold text-navy-800">{b.id}</span>
                              <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${BOOKING_BADGE[st] || 'border-slate-200 bg-slate-50 text-slate-700'}`}>
                                {String(b.status).replaceAll('_', ' ')}
                              </span>
                            </div>
                            <h3 className="mt-1.5 text-sm font-bold text-navy-800">
                              {isAmb ? b.tier_label : `${b.doctor_name} (${b.speciality || 'Consultation'})`}
                            </h3>
                            <p className="mt-0.5 text-xs text-slate-600">
                              {isAmb ? `${b.pickup_label} → ${b.destination_label}` : `${b.hospital_name || ''} · ${String(b.mode || '').replaceAll('_', ' ')}`}
                            </p>
                            <p className="mt-1 flex items-center gap-1 text-xs font-medium text-sky-800">
                              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                              {isAmb ? `${b.scheduled_date} at ${b.scheduled_time}` : b.date_time}
                            </p>
                          </div>
                          <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-600">
                            {isAmb ? 'Ambulance' : 'Appointment'} · Sim
                          </span>
                        </div>

                        <div className="mt-4 flex flex-wrap gap-2">
                          {!isTerminal && (
                            <>
                              <button
                                type="button"
                                onClick={() => { setRescheduleTarget(b); setRescheduleDate(defaultDatePlusDays(2)); }}
                                className="btn-secondary py-1.5 text-xs"
                              >
                                Reschedule
                              </button>
                              <button
                                type="button"
                                onClick={() => handleCancelBooking(b)}
                                className="btn-secondary border-red-200 py-1.5 text-xs text-red-700 hover:bg-red-50"
                              >
                                Cancel
                              </button>
                            </>
                          )}
                          {Array.isArray(b.status_history) && b.status_history.length > 0 && (
                            <button
                              type="button"
                              onClick={() => setExpandedHistoryId(expandedHistoryId === b.id ? null : b.id)}
                              className="btn-secondary py-1.5 text-xs"
                            >
                              {expandedHistoryId === b.id ? 'Hide History' : `History (${b.status_history.length})`}
                            </button>
                          )}
                        </div>
                        {expandedHistoryId === b.id && Array.isArray(b.status_history) && (
                          <ol className="mt-3 space-y-1.5 rounded-xl border border-slate-100 bg-slate-50 p-3 text-[11px] text-slate-600">
                            {b.status_history.map((h, idx) => (
                              <li key={`${h.status}-${idx}`} className="flex flex-wrap justify-between gap-2">
                                <span><strong className="text-navy-800">{String(h.status).replaceAll('_', ' ')}</strong>{h.note ? ` — ${h.note}` : ''}</span>
                                <time className="text-slate-400">{h.at ? new Date(h.at).toLocaleString() : ''}</time>
                              </li>
                            ))}
                          </ol>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {rescheduleTarget && (
                <form onSubmit={handleRescheduleSubmit} className="card border border-sky-300 bg-sky-50/60 p-5">
                  <h3 className="text-sm font-bold text-navy-800">Reschedule {rescheduleTarget.id}</h3>
                  <div className="mt-3 flex flex-wrap gap-3">
                    <input type="date" min={defaultDatePlusDays(0)} className="input-field w-auto text-xs" value={rescheduleDate} onChange={(e) => setRescheduleDate(e.target.value)} />
                    <input type="time" className="input-field w-auto text-xs" value={rescheduleTime} onChange={(e) => setRescheduleTime(e.target.value)} />
                    <button type="submit" className="btn-primary py-1.5 text-xs">Save New Time</button>
                    <button type="button" onClick={() => setRescheduleTarget(null)} className="btn-secondary py-1.5 text-xs">Close</button>
                  </div>
                </form>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
