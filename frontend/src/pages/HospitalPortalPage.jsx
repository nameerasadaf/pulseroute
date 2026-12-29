import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Building2,
  CheckCircle2,
  XCircle,
  BedDouble,
  AlertTriangle,
  Bell,
  Save,
  Lock,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { AcceptanceBadge, SimulatedBadge } from '../components/StatusBadge';
import ProviderBookingsPanel from '../components/ProviderBookingsPanel';
import AmbulanceOpsPanel from '../components/AmbulanceOpsPanel';
import ProviderServicesPanel from '../components/ProviderServicesPanel';
import { DomainHero, OccupancyRing } from '../components/DomainVisuals';

export default function HospitalPortalPage() {
  const { store, currentUser, updateHospitalData, decideRequest, refreshFromBackend } = useApp();

  const isAuthorized = currentUser && (currentUser.role === 'hospital_admin' || currentUser.role === 'platform_admin');

  // Lightweight background sync so incoming requests & simulated dispatch stages stay synchronized
  useEffect(() => {
    if (!isAuthorized || !refreshFromBackend) return undefined;
    const id = setInterval(() => {
      if (document.visibilityState === 'visible' && navigator.onLine) {
        refreshFromBackend().catch(() => {});
      }
    }, 8000);
    return () => clearInterval(id);
  }, [isAuthorized, refreshFromBackend]);
  const [selectedHospId, setSelectedHospId] = useState(currentUser?.hospital_id || 'hosp-hyd-banjara-cardiac');

  const hospital = store.hospitals.find((h) => h.id === selectedHospId) || store.hospitals[0];

  const [capForm, setCapForm] = useState({
    available_beds: hospital?.available_beds ?? 0,
    icu_available: hospital?.icu_available ?? 0,
    er_available: hospital?.er_available ?? 0,
    ventilators_available: hospital?.ventilators_available ?? 0,
    doctors_on_duty: hospital?.doctors_on_duty ?? 0,
    doctor_availability: hospital?.doctor_availability ?? '',
    specialities: (hospital?.specialities || []).join(', '),
    equipment: (hospital?.equipment || []).join(', '),
    notes: hospital?.notes || '',
  });

  const [rejectingId, setRejectingId] = useState(null);
  const [rejectReason, setRejectReason] = useState('');
  const [acceptNote, setAcceptNote] = useState('ER resuscitation bay reserved; specialist team alerted (Demo).');

  useEffect(() => {
    if (!hospital) return;
    setCapForm({
      available_beds: hospital.available_beds,
      icu_available: hospital.icu_available,
      er_available: hospital.er_available,
      ventilators_available: hospital.ventilators_available,
      doctors_on_duty: hospital.doctors_on_duty,
      doctor_availability: hospital.doctor_availability || '',
      specialities: (hospital.specialities || []).join(', '),
      equipment: (hospital.equipment || []).join(', '),
      notes: hospital.notes || '',
    });
  }, [hospital?.id, hospital?.updated_at]);

  if (!isAuthorized) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-medical-soft text-medical">
            <Lock className="h-6 w-6" />
          </div>
          <h1 className="mt-4 font-display text-2xl font-bold text-navy-800">Hospital Staff Portal</h1>
          <p className="mt-2 text-sm text-slate-600">
            This portal is restricted to <strong>Hospital Administrators</strong> and <strong>Platform Admins</strong> to protect patient requests and hospital capacity controls.
          </p>
          <Link
            to="/login"
            className="btn-primary mt-6"
          >
            Sign In as Hospital Administrator
          </Link>
        </div>
      </div>
    );
  }

  const incoming = (store.emergency_requests || []).filter((r) => r.selected_hospital_id === hospital.id);
  const pendingCount = incoming.filter((r) => r.status.includes('Pending')).length;
  const staffNotifs = (store.notifications || []).filter((n) => n.recipient_role === 'hospital_admin');

  const handleSaveCapacity = async (e) => {
    e.preventDefault();
    await updateHospitalData(hospital.id, {
      available_beds: Number(capForm.available_beds),
      icu_available: Number(capForm.icu_available),
      er_available: Number(capForm.er_available),
      ventilators_available: Number(capForm.ventilators_available),
      doctors_on_duty: Number(capForm.doctors_on_duty),
      doctor_availability: capForm.doctor_availability,
      specialities: capForm.specialities.split(',').map((s) => s.trim()).filter(Boolean),
      equipment: capForm.equipment.split(',').map((s) => s.trim()).filter(Boolean),
      notes: capForm.notes,
    });
  };

  const handleConfirmReject = async (reqId) => {
    if (!rejectReason.trim()) return;
    await decideRequest(reqId, 'reject', rejectReason.trim());
    setRejectingId(null);
    setRejectReason('');
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <DomainHero
        domain="capacity"
        badge="Hospital Coordination Portal · Simulated"
        title={hospital.name}
        subtitle={hospital.address}
        actions={
          currentUser.role === 'platform_admin' && (
            <div>
              <label htmlFor="portal-hospital-select" className="sr-only">
                Select hospital to manage
              </label>
              <select
                id="portal-hospital-select"
                className="input-field w-auto bg-white text-navy-800"
                value={selectedHospId}
                onChange={(e) => setSelectedHospId(e.target.value)}
              >
                {store.hospitals.map((h) => (
                  <option key={h.id} value={h.id}>{h.name}</option>
                ))}
              </select>
            </div>
          )
        }
      />

      {/* Visual Occupancy Gauges (Beds & Capacity violet domain) */}
      <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card p-4">
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-500">Incoming Pending</div>
          <div className={`mt-1 font-display text-3xl font-extrabold ${pendingCount > 0 ? 'text-domain-emergency' : 'text-navy-800'}`}>{pendingCount}</div>
          <div className="text-[11px] text-slate-500">Awaiting acceptance</div>
        </div>
        <div className="card p-4">
          <OccupancyRing label="Beds Occupied" used={Math.max(0, hospital.total_beds - hospital.available_beds)} total={hospital.total_beds} colorClass="text-violet-600" />
        </div>
        <div className="card p-4">
          <OccupancyRing label="ICU Occupied" used={Math.max(0, hospital.icu_total - hospital.icu_available)} total={hospital.icu_total} colorClass="text-teal-600" />
        </div>
        <div className="card p-4">
          <OccupancyRing label="ER Bays Occupied" used={Math.max(0, hospital.er_capacity - hospital.er_available)} total={hospital.er_capacity} colorClass="text-amber-600" />
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-12">
        {/* Incoming Emergency Requests */}
        <div className="space-y-5 lg:col-span-7">
          <div className="card overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
              <h2 className="text-base font-bold text-navy-800">Incoming Emergency Requests ({incoming.length})</h2>
              <span className="text-xs text-slate-500">Actions update Patient Dashboard instantly</span>
            </div>

            {incoming.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                No emergency requests currently addressed to {hospital.name}.
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {incoming.map((r) => (
                  <div key={r.id} className="p-5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-bold text-medical">{r.id}</span>
                          <AcceptanceBadge status={r.status} />
                          <span className="badge bg-slate-100 text-slate-700 capitalize">{r.category}</span>
                        </div>
                        <h3 className="mt-2 text-base font-bold text-navy-800">
                          {r.patient_name} <span className="text-sm font-normal text-slate-500">({r.age} yrs)</span>
                        </h3>
                        <p className="text-xs text-slate-600">{r.location_label} · {r.contact_number}</p>
                      </div>
                      {r.match_score && (
                        <div className="rounded-xl bg-tealcare-soft px-3 py-1 text-center">
                          <div className="text-base font-extrabold text-tealcare">{r.match_score}</div>
                          <div className="text-[11px] font-bold uppercase text-teal-800">Fit</div>
                        </div>
                      )}
                    </div>

                    <div className="mt-3 rounded-xl bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
                      <p><strong>Situation:</strong> {r.description}</p>
                      <p><strong>History:</strong> {r.medical_history || 'None reported'} · <strong className="text-red-700">Allergies:</strong> {r.allergies || 'None reported'}</p>
                      <p><strong>Transport:</strong> <span className="capitalize">{r.transport_mode}</span> · <strong>Family Contact:</strong> {r.emergency_contact || 'Not provided'}</p>
                    </div>

                    {r.hospital_response_reason && (
                      <div className="mt-2 text-xs text-slate-600">
                        <strong>Recorded Response:</strong> {r.hospital_response_reason}
                      </div>
                    )}

                    {r.status.includes('Pending') && (
                      <div className="mt-4 space-y-3">
                        <div>
                          <label htmlFor={`accept-note-${r.id}`} className="label-text">
                            Confirmation Note (Optional)
                          </label>
                          <input
                            id={`accept-note-${r.id}`}
                            className="input-field py-2 text-xs"
                            value={acceptNote}
                            onChange={(e) => setAcceptNote(e.target.value)}
                            placeholder="Confirmation note (e.g. ER bay reserved)"
                          />
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <button
                            onClick={() => decideRequest(r.id, 'accept', acceptNote)}
                            className="btn-teal px-4 py-2 text-xs"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" /> Accept &amp; Confirm Bed
                          </button>
                          <button
                            onClick={() => setRejectingId(rejectingId === r.id ? null : r.id)}
                            aria-expanded={rejectingId === r.id}
                            aria-controls={`reject-panel-${r.id}`}
                            className="btn-secondary border-red-200 px-4 py-2 text-xs text-emergency hover:bg-red-50"
                          >
                            <XCircle className="h-3.5 w-3.5" aria-hidden="true" /> Unable to Accept
                          </button>
                        </div>

                        {rejectingId === r.id && (
                          <div id={`reject-panel-${r.id}`} className="rounded-xl border border-red-200 bg-red-50 p-3 space-y-2">
                            <label htmlFor={`reject-reason-${r.id}`} className="flex items-center gap-1.5 text-xs font-bold text-red-900">
                              <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" /> Mandatory Reason for Rejection *
                            </label>
                            <input
                              id={`reject-reason-${r.id}`}
                              required
                              aria-required="true"
                              aria-describedby={`reject-help-${r.id}`}
                              className="input-field py-2 text-xs"
                              value={rejectReason}
                              onChange={(e) => setRejectReason(e.target.value)}
                              placeholder="e.g., All Cath Labs occupied, temporary equipment maintenance..."
                            />
                            <p id={`reject-help-${r.id}`} className="text-[11px] text-red-800">
                              A clear reason is required so the patient can choose another suitable hospital.
                            </p>
                            <div className="flex gap-2">
                              <button
                                disabled={!rejectReason.trim()}
                                onClick={() => handleConfirmReject(r.id)}
                                className="btn-emergency px-3 py-1.5 text-xs disabled:opacity-50"
                              >
                                Submit Rejection
                              </button>
                              <button onClick={() => setRejectingId(null)} className="btn-secondary px-3 py-1.5 text-xs">
                                Cancel
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Notifications Panel */}
          <div id="staff-alerts" className="card scroll-mt-24 p-5">
            <h3 className="flex items-center gap-2 text-sm font-bold text-navy-800">
              <Bell className="h-4 w-4 text-medical" /> Staff Alerts
            </h3>
            <div className="mt-3 space-y-2">
              {staffNotifs.slice(0, 4).map((n) => (
                <div key={n.id} className="rounded-xl border border-slate-100 bg-slate-50 px-4 py-2.5 text-xs">
                  <div className="font-bold text-navy-800">{n.title}</div>
                  <div className="text-slate-600">{n.message}</div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Capacity & Facility Management Form */}
        <form onSubmit={handleSaveCapacity} className="card p-6 lg:col-span-5 h-fit">
          <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
            <BedDouble className="h-4 w-4 text-tealcare" /> Manage Capacity &amp; Profile
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">Updates immediately affect the Matching Engine rankings.</p>

          <div className="mt-4 grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="cap-available-beds" className="label-text">Available Beds</label>
              <input id="cap-available-beds" type="number" min={0} className="input-field" value={capForm.available_beds} onChange={(e) => setCapForm({ ...capForm, available_beds: e.target.value })} />
            </div>
            <div>
              <label htmlFor="cap-icu-available" className="label-text">ICU Available</label>
              <input id="cap-icu-available" type="number" min={0} className="input-field" value={capForm.icu_available} onChange={(e) => setCapForm({ ...capForm, icu_available: e.target.value })} />
            </div>
            <div>
              <label htmlFor="cap-er-available" className="label-text">ER Bays Open</label>
              <input id="cap-er-available" type="number" min={0} className="input-field" value={capForm.er_available} onChange={(e) => setCapForm({ ...capForm, er_available: e.target.value })} />
            </div>
            <div>
              <label htmlFor="cap-ventilators-available" className="label-text">Ventilators Open</label>
              <input id="cap-ventilators-available" type="number" min={0} className="input-field" value={capForm.ventilators_available} onChange={(e) => setCapForm({ ...capForm, ventilators_available: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label htmlFor="cap-doctors-on-duty" className="label-text">Doctors On Duty</label>
              <input id="cap-doctors-on-duty" type="number" min={0} className="input-field" value={capForm.doctors_on_duty} onChange={(e) => setCapForm({ ...capForm, doctors_on_duty: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label htmlFor="cap-doctor-availability" className="label-text">Doctor Availability Status</label>
              <input id="cap-doctor-availability" className="input-field" value={capForm.doctor_availability} onChange={(e) => setCapForm({ ...capForm, doctor_availability: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label htmlFor="cap-specialities" className="label-text">Specialities (comma-separated)</label>
              <textarea id="cap-specialities" rows={2} className="input-field text-xs" value={capForm.specialities} onChange={(e) => setCapForm({ ...capForm, specialities: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label htmlFor="cap-equipment" className="label-text">Equipment (comma-separated)</label>
              <textarea id="cap-equipment" rows={2} className="input-field text-xs" value={capForm.equipment} onChange={(e) => setCapForm({ ...capForm, equipment: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label htmlFor="cap-notes" className="label-text">Operational Notes</label>
              <textarea id="cap-notes" rows={2} className="input-field text-xs" value={capForm.notes} onChange={(e) => setCapForm({ ...capForm, notes: e.target.value })} />
            </div>
          </div>

          <button type="submit" className="btn-primary mt-5 w-full">
            <Save className="h-4 w-4" /> Save Capacity &amp; Update Matching
          </button>
        </form>
      </div>

      <ProviderBookingsPanel />

      <AmbulanceOpsPanel hospitalId={hospital.id} requests={incoming} />

      <ProviderServicesPanel hospitalId={hospital.id} />
    </div>
  );
}
