import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CalendarClock,
  FileText,
  Lock,
  Pill,
  Star,
  Stethoscope,
  Upload,
  CheckCircle2,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { useTheme } from '../lib/theme';
import { SimulatedBadge } from '../components/StatusBadge';
import AccessibleTabs from '../components/AccessibleTabs';
import AccessibleDialog from '../components/AccessibleDialog';
import { DomainHero } from '../components/DomainVisuals';

const TAB_THEME = {
  doctors: 'doctor',
  records: 'records',
  prescriptions: 'pharmacy',
  appointments: 'doctor',
};

export default function DoctorsRecordsPage() {
  const { store, currentUser, requestConsultation, showToast } = useApp();
  const { setThemeOverride } = useTheme();
  const [tab, setTab] = useState('doctors');

  useEffect(() => {
    setThemeOverride(TAB_THEME[tab] || 'doctor');
    return () => setThemeOverride(null);
  }, [tab, setThemeOverride]);
  const [bookingDoc, setBookingDoc] = useState(null);
  const [reason, setReason] = useState('');
  const [preferredTime, setPreferredTime] = useState('Tomorrow, 10:30 AM');
  const [localDocs, setLocalDocs] = useState([]);

  // Sync documents strictly from authenticated server-scoped store (cleared on logout)
  useEffect(() => {
    if (!currentUser) {
      setLocalDocs([]);
      return;
    }
    setLocalDocs(store.medical_documents || []);
  }, [currentUser, store.medical_documents]);

  const handleOpenBooking = (doc) => {
    if (!currentUser) {
      showToast('Sign-in required', 'Please sign in as a Patient to request a consultation.', 'warning');
      return;
    }
    setBookingDoc(doc);
  };

  const handleConsultSubmit = async (e) => {
    e.preventDefault();
    if (!bookingDoc || !reason.trim() || !currentUser) return;
    await requestConsultation({
      doctor_id: bookingDoc.id,
      reason: reason.trim(),
      preferred_time: preferredTime,
    });
    setBookingDoc(null);
    setReason('');
    setTab('appointments');
  };

  const handleSimulatedUpload = (e) => {
    if (!currentUser) return;
    const file = e.target.files?.[0];
    if (!file) return;
    const item = {
      id: `DOC-${Date.now()}`,
      name: file.name,
      category: 'Uploaded Report (Session Only)',
      uploaded_at: new Date().toISOString().slice(0, 10),
      size: `${Math.max(1, Math.round(file.size / 1024))} KB`,
      is_simulated: true,
    };
    setLocalDocs((prev) => [item, ...prev]);
    showToast('Document listed (Session Demo)', `${file.name} is kept in browser memory only and is not uploaded.`, 'info');
    e.target.value = '';
  };

  const prescriptions = store.prescriptions || [];
  const appointments = store.appointments || [];

  const renderAuthGate = (sectionLabel) => (
    <div className="mt-5 card mx-auto max-w-xl p-8 text-center">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-medical-soft text-medical">
        <Lock className="h-6 w-6" />
      </div>
      <h2 className="mt-4 text-lg font-bold text-[var(--pr-theme-heading)]">Sign In to Access {sectionLabel}</h2>
      <p className="mt-2 text-xs leading-relaxed text-slate-600">
        Patient medical summaries, prescriptions, documents, and follow-up appointments are private and only returned for your verified account.
      </p>
      <Link to="/login" className="btn-primary mt-5 inline-flex text-xs">
        Sign In Securely
      </Link>
    </div>
  );

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-7">
      <DomainHero
        domain={TAB_THEME[tab] || 'doctor'}
        badge="Doctor Support & Records · Simulated"
        title="Doctors, Consultations & Follow-Ups"
        subtitle="Browse specialists, request consultations, and access your authorized records and prescriptions."
        actions={
          <Link to="/care?tab=records" className="btn-secondary text-xs">Open Full Care Hub →</Link>
        }
      />

      <AccessibleTabs
        tabs={[
          { id: 'doctors', label: 'Doctor Directory', icon: Stethoscope, domain: 'doctor' },
          { id: 'records', label: 'Medical Records & Docs', icon: FileText, domain: 'records' },
          { id: 'prescriptions', label: 'E-Prescription (Demo)', icon: Pill, domain: 'pharmacy' },
          { id: 'appointments', label: 'Follow-Up Appointments', icon: CalendarClock, domain: 'doctor' },
        ]}
        activeId={tab}
        onChange={setTab}
        ariaLabel="Doctor and records sections"
        idPrefix="care"
        className="mt-5"
      />

      {/* DOCTORS (Public directory metadata only) */}
      {tab === 'doctors' && (
        <div role="tabpanel" id="care-panel-doctors" aria-labelledby="care-tab-doctors" className="mt-5 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {store.doctors.length === 0 ? (
            <div className="card p-8 text-center text-sm text-slate-500 md:col-span-2 lg:col-span-3">
              No verified doctors have been published yet. Doctors appear here after hospital onboarding and administrator verification.
            </div>
          ) : (
            store.doctors.map((d) => {
              const availabilityText = d.availability || 'Availability Pending';
              const displayAvailability =
                d.is_simulated === false || /simulated/i.test(availabilityText)
                  ? availabilityText
                  : `${availabilityText} (Simulated)`;
              return (
              <div key={d.id} className="card-hover flex h-full flex-col justify-between p-5 sm:p-6">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="badge border border-slate-300 bg-slate-100 text-slate-700">
                        {displayAvailability}
                      </span>
                      <h2 className="mt-2.5 text-lg font-bold text-[var(--pr-theme-heading)]">{d.name}</h2>
                      <p className="text-xs font-semibold text-domain-doctor-text">{d.speciality}</p>
                      <p className="mt-0.5 text-[11px] text-[var(--pr-theme-muted)]">{d.qualification}</p>
                    </div>
                    {d.rating != null && (
                      <div className="inline-flex items-center gap-1 rounded-lg border border-domain-afford-border bg-domain-afford-soft px-2 py-1 text-xs font-bold text-domain-afford-text">
                        <Star className="h-3 w-3 fill-domain-afford text-domain-afford" aria-hidden="true" /> {d.rating}
                      </div>
                    )}
                  </div>
                  <p className="mt-3 text-xs leading-relaxed text-[var(--pr-theme-body)]">{d.bio}</p>
                  <div className="pr-theme-surface-tint mt-3 space-y-1 rounded-xl border p-3 text-[11px] text-[var(--pr-theme-body)]">
                    <div><strong>Hospital:</strong> {d.hospital_name || 'Not listed'}</div>
                    <div><strong>Experience:</strong> {d.experience_years ?? 'N/A'} yrs · <strong>Fee:</strong> {d.consultation_fee || 'N/A'}</div>
                    <div><strong>Next Slot:</strong> {d.next_slot || 'Not published'}</div>
                  </div>
                </div>
                <button
                  onClick={() => handleOpenBooking(d)}
                  className="btn-primary mt-4 w-full py-2 text-xs"
                >
                  Request Consultation (Demo)
                </button>
              </div>
              );
            })
          )}
        </div>
      )}

      {/* MEDICAL RECORDS (Authenticated & strictly derived from currentUser!) */}
      {tab === 'records' && (
        <div role="tabpanel" id="care-panel-records" aria-labelledby="care-tab-records">
        {!currentUser ? renderAuthGate('Medical Records') : (
          <div className="mt-5 grid items-start gap-5 lg:grid-cols-12">
            <div className="card p-6 lg:col-span-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-bold text-[var(--pr-theme-heading)]">Account Medical Summary</h2>
                <Link to="/patient?tab=profile" className="text-xs font-semibold text-domain-records-text hover:underline">
                  Edit Profile
                </Link>
              </div>
              <div className="mt-4 space-y-3 text-xs">
                <div className="pr-theme-surface-tint flex justify-between rounded-xl border p-3">
                  <span className="text-[var(--pr-theme-muted)]">Account Holder</span>
                  <span className="font-bold text-[var(--pr-theme-heading)]">
                    {currentUser.name}
                    {currentUser.age != null ? ` (${currentUser.age}y)` : ''}
                  </span>
                </div>
                <div className="pr-theme-surface-tint flex justify-between rounded-xl border p-3">
                  <span className="text-[var(--pr-theme-muted)]">Blood Group</span>
                  <span className="font-bold text-domain-emergency-text">
                    {currentUser.blood_group || 'Not recorded'}
                  </span>
                </div>
                <div className="rounded-xl border border-domain-emergency-border bg-domain-emergency-soft p-3">
                  <div className="font-bold text-domain-emergency-text">Known Allergies</div>
                  <div className="mt-0.5 text-domain-emergency-text">
                    {(currentUser.allergies || []).length > 0
                      ? currentUser.allergies.join(', ')
                      : 'None recorded'}
                  </div>
                </div>
                <div className="rounded-xl border border-domain-records-border bg-domain-records-soft p-3">
                  <div className="font-bold text-domain-records-text">Existing Conditions</div>
                  <div className="mt-0.5 text-domain-records-text">
                    {(currentUser.conditions || []).length > 0
                      ? currentUser.conditions.join(', ')
                      : 'None recorded'}
                  </div>
                </div>
              </div>
            </div>

            <div className="card p-6 lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold text-[var(--pr-theme-heading)]">Authorized Medical Documents</h2>
                <label htmlFor="medical-doc-upload" className="btn-secondary cursor-pointer px-3.5 py-2 text-xs">
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" /> Add File (Session Only)
                  <input id="medical-doc-upload" type="file" className="sr-only" onChange={handleSimulatedUpload} />
                </label>
              </div>
              <p className="mt-1 text-[11px] text-[var(--pr-theme-muted)]">Files added here stay in browser memory for demonstration and are not uploaded externally.</p>
              <div className="mt-4 space-y-2.5">
                {localDocs.length === 0 ? (
                  <div className="pr-theme-surface-tint rounded-xl border border-dashed p-6 text-center text-xs text-[var(--pr-theme-muted)]">
                    No medical documents available for this account.
                  </div>
                ) : (
                  localDocs.map((doc) => (
                    <div key={doc.id} className="pr-theme-surface-tint flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-3 text-xs">
                      <div className="flex items-center gap-3">
                        <FileText className="h-5 w-5 text-domain-records" aria-hidden="true" />
                        <div>
                          <div className="font-bold text-[var(--pr-theme-heading)]">{doc.name}</div>
                          <div className="text-[11px] text-[var(--pr-theme-muted)]">{doc.category} · {doc.uploaded_at} · {doc.size}</div>
                        </div>
                      </div>
                      <SimulatedBadge label="Sample" />
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}
        </div>
      )}

      {/* E-PRESCRIPTIONS (Authenticated) */}
      {tab === 'prescriptions' && (
        <div role="tabpanel" id="care-panel-prescriptions" aria-labelledby="care-tab-prescriptions">
        {!currentUser ? renderAuthGate('E-Prescriptions') : (
          <div className="mt-5 space-y-4">
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <strong>Demonstration Only:</strong> Sample e-prescriptions below are UI prototypes for post-discharge continuity and are <strong>NOT</strong> valid medical prescriptions.
            </div>
            {prescriptions.length === 0 ? (
              <div className="card p-8 text-center text-sm text-slate-500">
                No prescriptions available for this account.
              </div>
            ) : (
              prescriptions.map((rx) => (
                <div key={rx.id} className="card p-6">
                  <div className="flex flex-wrap items-start justify-between gap-2 border-b border-domain-pharmacy-border/60 pb-4">
                    <div>
                      <span className="font-mono text-xs font-bold text-domain-pharmacy-text">{rx.id}</span>
                      <h3 className="mt-1 text-lg font-bold text-[var(--pr-theme-heading)]">{rx.doctor_name}</h3>
                      <p className="text-xs text-[var(--pr-theme-muted)]">{rx.hospital_name} · Issued {rx.date}</p>
                    </div>
                    <SimulatedBadge label="Demo E-Rx" />
                  </div>
                  <p className="mt-3 text-xs text-[var(--pr-theme-body)]">{rx.summary}</p>
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-domain-pharmacy-soft text-[11px] font-bold uppercase text-domain-pharmacy-text">
                        <tr>
                          <th className="px-4 py-2">Medication (Sample)</th>
                          <th className="px-4 py-2">Dosage Note</th>
                          <th className="px-4 py-2">Duration</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-domain-pharmacy-border/40">
                        {rx.items.map((item, i) => (
                          <tr key={i}>
                            <td className="px-4 py-2.5 font-semibold text-[var(--pr-theme-heading)]">{item.medicine}</td>
                            <td className="px-4 py-2.5 text-[var(--pr-theme-body)]">{item.dosage}</td>
                            <td className="px-4 py-2.5 text-[var(--pr-theme-body)]">{item.duration}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))
            )}
          </div>
        )}
        </div>
      )}

      {/* APPOINTMENTS (Authenticated) */}
      {tab === 'appointments' && (
        <div role="tabpanel" id="care-panel-appointments" aria-labelledby="care-tab-appointments">
        {!currentUser ? renderAuthGate('Follow-Up Appointments') : (
          <div className={`mt-5 grid gap-4 ${appointments.length > 1 ? 'md:grid-cols-2' : 'grid-cols-1'}`}>
            {appointments.length === 0 ? (
              <div className="card col-span-full p-8 text-center text-sm text-slate-500">
                No follow-up appointments scheduled for this account.
              </div>
            ) : (
              appointments.map((apt) => (
                <div
                  key={apt.id}
                  className={`card ${
                    appointments.length === 1
                      ? 'flex flex-col gap-4 p-5 sm:p-6 md:flex-row md:items-center md:justify-between'
                      : 'flex h-full flex-col justify-between p-5'
                  }`}
                >
                  <div className={appointments.length === 1 ? 'min-w-0 flex-1' : ''}>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-domain-doctor-text">{apt.id}</span>
                      <span className="badge border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text">
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" /> {apt.status}
                      </span>
                    </div>
                    <h3 className="mt-2 text-base font-bold text-[var(--pr-theme-heading)]">{apt.doctor_name}</h3>
                    <p className="text-xs font-medium text-domain-doctor-text">{apt.speciality} · {apt.hospital_name}</p>
                  </div>
                  <div
                    className={`pr-theme-surface-tint rounded-xl border p-3.5 text-xs text-[var(--pr-theme-body)] space-y-1 ${
                      appointments.length === 1 ? 'md:w-[44%] md:shrink-0' : 'mt-3'
                    }`}
                  >
                    <div><strong>Scheduled:</strong> {apt.date_time} ({apt.mode})</div>
                    <div><strong>Notes:</strong> {apt.notes}</div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}
        </div>
      )}

      {/* Consultation Booking Modal */}
      <AccessibleDialog
        open={Boolean(bookingDoc)}
        onClose={() => setBookingDoc(null)}
        labelledBy="consult-dialog-title"
        backdropClassName="fixed inset-0 z-[1050] flex items-center justify-center bg-navy-900/40 p-4 backdrop-blur-sm"
        containerClassName="card w-full max-w-md p-6"
      >
        {bookingDoc && (
          <form onSubmit={handleConsultSubmit}>
            <div className="flex items-center justify-between">
              <h3 id="consult-dialog-title" className="text-base font-bold text-[var(--pr-theme-heading)]">Request Consultation</h3>
              <button type="button" onClick={() => setBookingDoc(null)} className="touch-target rounded-lg p-1 text-slate-400 hover:bg-slate-100" aria-label="Close booking dialog">
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-600">
              {bookingDoc.name} · {bookingDoc.speciality}
            </p>
            <div className="mt-4 space-y-3">
              <div>
                <label className="label-text" htmlFor="consult-time">Preferred Date &amp; Time *</label>
                <input id="consult-time" className="input-field" value={preferredTime} onChange={(e) => setPreferredTime(e.target.value)} required aria-required="true" />
              </div>
              <div>
                <label className="label-text" htmlFor="consult-reason">Reason for Consultation *</label>
                <textarea id="consult-reason" rows={3} className="input-field" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g., Post-ER follow-up review..." required aria-required="true" />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button type="button" onClick={() => setBookingDoc(null)} className="btn-secondary text-xs">Cancel</button>
              <button type="submit" className="btn-primary text-xs">Submit Request (Demo)</button>
            </div>
          </form>
        )}
      </AccessibleDialog>
    </div>
  );
}
