import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { CalendarClock, CheckCircle2, Clock, Loader2, Save, XCircle } from 'lucide-react';
import { api } from '../lib/api';
import { useApp } from '../context/AppContext';

const STATUS_BADGE = {
  CONFIRMED: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  PENDING_PROVIDER_CONFIRMATION: 'bg-amber-50 text-amber-800 border-amber-200',
  CANCELLED: 'bg-slate-100 text-slate-600 border-slate-300',
  COMPLETED: 'bg-sky-50 text-sky-800 border-sky-200',
};

export default function ProviderBookingsPanel() {
  const { store, currentUser, showToast } = useApp();
  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState('');

  // Simulated doctor availability editor state
  const scopedDoctors = useMemo(() => {
    const docs = store.doctors || [];
    if (!currentUser) return [];
    if (currentUser.role === 'platform_admin') return docs;
    if (currentUser.role === 'hospital_admin') return docs.filter((d) => d.hospital_id === currentUser.hospital_id);
    return docs.filter(
      (d) => d.hospital_id === currentUser.hospital_id && (d.name || '').toLowerCase() === (currentUser.name || '').toLowerCase()
    );
  }, [store.doctors, currentUser]);

  const [availDocId, setAvailDocId] = useState('');
  const [availSlotsText, setAvailSlotsText] = useState('09:30, 10:00, 10:30, 11:00, 14:00, 14:30, 15:30');
  const [availModes, setAvailModes] = useState({ in_person: true, video: true });
  const [availSaving, setAvailSaving] = useState(false);

  useEffect(() => {
    if (!availDocId && scopedDoctors.length > 0) setAvailDocId(scopedDoctors[0].id);
  }, [scopedDoctors, availDocId]);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.planBookMyBookings();
      setBookings(res.bookings || []);
    } catch (err) {
      setError(err.message || 'Unable to load facility bookings.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleStatus = async (aptId, status) => {
    setBusyId(aptId);
    setError('');
    try {
      await api.planBookUpdateAppointmentStatus(aptId, { status });
      showToast('Booking Updated', `${aptId} → ${status.replaceAll('_', ' ')} (Simulated)`, 'success');
      await load();
    } catch (err) {
      setError(err.message || 'Could not update booking status.');
    } finally {
      setBusyId('');
    }
  };

  const handleSaveAvailability = async (e) => {
    e.preventDefault();
    if (!availDocId) return;
    const slots = availSlotsText
      .split(',')
      .map((s) => s.trim())
      .filter((s) => /^\d{2}:\d{2}$/.test(s));
    const modes = Object.entries(availModes).filter(([, on]) => on).map(([k]) => k);
    if (slots.length === 0) {
      setError('Enter at least one valid HH:MM slot (for example: 09:30, 14:00).');
      return;
    }
    if (modes.length === 0) {
      setError('Select at least one consultation mode.');
      return;
    }
    setAvailSaving(true);
    setError('');
    try {
      await api.planBookUpdateAvailability({ doctor_id: availDocId, slots, modes });
      showToast('Availability Saved', `${slots.length} simulated slot(s) updated.`, 'success');
    } catch (err) {
      setError(err.message || 'Could not save doctor availability.');
    } finally {
      setAvailSaving(false);
    }
  };

  return (
    <div className="mt-6 space-y-6">
      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-6 py-4">
          <div className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-domain-doctor-text" aria-hidden="true" />
            <h2 className="text-base font-bold text-navy-800">Scheduled Facility Bookings (Simulated)</h2>
          </div>
          <button type="button" onClick={load} disabled={loading} className="btn-secondary py-1 text-xs">
            Refresh
          </button>
        </div>
        {error && (
          <div role="alert" className="m-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800">
            {error}
          </div>
        )}
        {loading ? (
          <div className="flex items-center gap-2 px-6 py-6 text-xs text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Loading scoped facility bookings…
          </div>
        ) : bookings.length === 0 ? (
          <div className="px-6 py-6 text-center text-xs text-slate-500">
            No scheduled bookings assigned to your facility yet.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {bookings.map((b) => {
              const st = String(b.status || '').toUpperCase();
              const isApt = b.booking_type === 'appointment';
              const badgeCls = STATUS_BADGE[st] || 'bg-slate-50 text-slate-700 border-slate-200';
              return (
                <div key={b.id} className="flex flex-wrap items-center justify-between gap-3 px-6 py-3.5 text-xs">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-bold text-navy-800">{b.id}</span>
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${badgeCls}`}>
                        {String(b.status).replaceAll('_', ' ')}
                      </span>
                      <span className="text-[11px] font-semibold uppercase text-slate-500">{b.booking_type}</span>
                    </div>
                    <div className="mt-1 text-slate-700">
                      {isApt ? `${b.doctor_name} · ${b.date_time}` : `${b.tier_label} · ${b.scheduled_date} ${b.scheduled_time}`}
                    </div>
                  </div>
                  {isApt && !['CANCELLED', 'COMPLETED', 'NO_SHOW'].includes(st) && (
                    <div className="flex flex-wrap gap-2">
                      {st !== 'CONFIRMED' && (
                        <button
                          type="button"
                          disabled={busyId === b.id}
                          onClick={() => handleStatus(b.id, 'CONFIRMED')}
                          className="btn-primary py-1 text-xs"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" /> Confirm (Demo)
                        </button>
                      )}
                      {st === 'CONFIRMED' && (
                        <button
                          type="button"
                          disabled={busyId === b.id}
                          onClick={() => handleStatus(b.id, 'COMPLETED')}
                          className="btn-secondary border-sky-200 py-1 text-xs text-sky-800 hover:bg-sky-50"
                        >
                          Mark Completed
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={busyId === b.id}
                        onClick={() => handleStatus(b.id, 'CANCELLED')}
                        className="btn-secondary border-red-200 py-1 text-xs text-red-700 hover:bg-red-50"
                      >
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" /> Cancel
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {scopedDoctors.length > 0 && (
        <form onSubmit={handleSaveAvailability} className="card p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Clock className="h-4 w-4 text-domain-doctor-text" aria-hidden="true" />
              <h3 className="text-base font-bold text-navy-800">Manage Simulated Doctor Availability</h3>
            </div>
            <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[10px] font-bold uppercase text-indigo-700">Simulated Schedule</span>
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="block text-xs font-semibold text-navy-800">
              Clinician
              <select className="input-field mt-1 text-xs" value={availDocId} onChange={(e) => setAvailDocId(e.target.value)}>
                {scopedDoctors.map((d) => (
                  <option key={d.id} value={d.id}>{d.name} ({d.speciality})</option>
                ))}
              </select>
            </label>
            <div className="flex items-end gap-4 pb-2 text-xs font-medium text-navy-800">
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={availModes.in_person}
                  onChange={(e) => setAvailModes((m) => ({ ...m, in_person: e.target.checked }))}
                />
                In-Person
              </label>
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={availModes.video}
                  onChange={(e) => setAvailModes((m) => ({ ...m, video: e.target.checked }))}
                />
                Video Consult
              </label>
            </div>
            <label className="block text-xs font-semibold text-navy-800 sm:col-span-2">
              Time Slots (comma-separated 24h HH:MM)
              <input
                type="text"
                className="input-field mt-1 font-mono text-xs"
                value={availSlotsText}
                onChange={(e) => setAvailSlotsText(e.target.value)}
                placeholder="09:30, 10:00, 10:30, 14:00, 15:30"
              />
            </label>
          </div>
          <button type="submit" disabled={availSaving} className="btn-primary mt-4 bg-indigo-600 text-xs hover:bg-indigo-700">
            {availSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : <Save className="h-3.5 w-3.5" aria-hidden="true" />}
            Save Simulated Slots
          </button>
        </form>
      )}
    </div>
  );
}
