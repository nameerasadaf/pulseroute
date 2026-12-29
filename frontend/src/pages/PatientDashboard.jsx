import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  Ambulance,
  Bell,
  Bookmark,
  CheckCheck,
  FileHeart,
  History,
  Lock,
  PhoneCall,
  Plus,
  Trash2,
  UserRound,
  Users,
  ArrowRight,
  Building2,
  ShieldCheck,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { api } from '../lib/api';
import { AcceptanceBadge, SimulatedBadge } from '../components/StatusBadge';
import AccessibleTabs from '../components/AccessibleTabs';
import WhatsAppAlertCard from '../components/WhatsAppAlertCard';
import ConsentCentrePanel from '../components/ConsentCentrePanel';
import EmergencyDetailPanel from '../components/EmergencyDetailPanel';
import { DomainHero } from '../components/DomainVisuals';

const VALID_PATIENT_TABS = ['overview', 'history', 'profile', 'saved', 'contacts', 'notifications', 'consent'];

export default function PatientDashboard() {
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get('tab') || 'overview';
  const tab = VALID_PATIENT_TABS.includes(rawTab) ? rawTab : 'overview';

  const {
    store,
    currentUser,
    loading,
    markAllRead,
    toggleSavedHospital,
    updatePatientProfile,
    refreshFromBackend,
  } = useApp();

  // Lightweight background sync so patient sees hospital decisions & simulated dispatch updates automatically
  useEffect(() => {
    if (!currentUser || !refreshFromBackend) return undefined;
    const id = setInterval(() => {
      if (document.visibilityState === 'visible' && navigator.onLine) {
        refreshFromBackend().catch(() => {});
      }
    }, 8000);
    return () => clearInterval(id);
  }, [currentUser, refreshFromBackend]);

  const [profileDraft, setProfileDraft] = useState({
    name: '',
    phone: '',
    age: '',
    blood_group: '',
    allergies: '',
    conditions: '',
    medications: '',
  });
  const [newContact, setNewContact] = useState({ name: '', relation: '', phone: '' });
  const [contacts, setContacts] = useState([]);
  const [expandedReqId, setExpandedReqId] = useState(null);

  useEffect(() => {
    if (!currentUser) return;
    setProfileDraft({
      name: currentUser.name || '',
      phone: currentUser.phone || '',
      age: currentUser.age ?? '',
      blood_group: currentUser.blood_group || '',
      allergies: (currentUser.allergies || []).join(', '),
      conditions: (currentUser.conditions || []).join(', '),
      medications: (currentUser.medications || []).join(', '),
    });
    setContacts(currentUser.emergency_contacts || []);
  }, [currentUser]);

  if (loading) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center text-sm text-slate-600">
        Restoring your secure session…
      </div>
    );
  }

  if (!currentUser) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-tealcare-soft text-tealcare">
            <Lock className="h-6 w-6" />
          </div>
          <h1 className="mt-4 font-display text-2xl font-bold text-[var(--pr-theme-heading)]">Sign In to View Your Patient Hub</h1>
          <p className="mt-2 text-sm text-slate-600">
            Emergency requests, medical profiles, allergies, and notifications are private and protected by server-side authentication.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link to="/login" className="btn-primary">Sign In / Register</Link>
            <a href="tel:112" className="btn-emergency">
              <PhoneCall className="h-4 w-4" /> Call 112 Now
            </a>
          </div>
        </div>
      </div>
    );
  }

  const requests = store.emergency_requests || [];
  const latestReq = requests[0] || null;
  const latestAmb = (store.ambulances || [])[0] || null;
  const savedHospitals = (store.hospitals || []).filter((h) =>
    (store.saved_hospitals || []).includes(h.id)
  );
  const notifs = store.notifications || [];

  const switchTab = (next) => {
    const safeTab = VALID_PATIENT_TABS.includes(next) ? next : 'overview';
    setSearchParams({ tab: safeTab });
  };

  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '', confirm_password: '' });
  const [pwMsg, setPwMsg] = useState('');
  const [pwErr, setPwErr] = useState('');
  const [pwBusy, setPwBusy] = useState(false);

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPwMsg('');
    setPwErr('');
    if (pwForm.new_password.length < 8) {
      setPwErr('New password must be at least 8 characters.');
      return;
    }
    if (pwForm.new_password !== pwForm.confirm_password) {
      setPwErr('New passwords do not match.');
      return;
    }
    setPwBusy(true);
    try {
      await api.changePassword({
        current_password: pwForm.current_password,
        new_password: pwForm.new_password,
      });
      setPwMsg('Password updated successfully.');
      setPwForm({ current_password: '', new_password: '', confirm_password: '' });
    } catch (err) {
      setPwErr(err.message || 'Could not update password.');
    } finally {
      setPwBusy(false);
    }
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    await updatePatientProfile({
      name: profileDraft.name,
      phone: profileDraft.phone,
      age: profileDraft.age === '' ? null : Number(profileDraft.age),
      blood_group: profileDraft.blood_group,
      allergies: profileDraft.allergies.split(',').map((s) => s.trim()).filter(Boolean),
      conditions: profileDraft.conditions.split(',').map((s) => s.trim()).filter(Boolean),
      medications: profileDraft.medications.split(',').map((s) => s.trim()).filter(Boolean),
    });
  };

  const handleAddContact = async (e) => {
    e.preventDefault();
    if (!newContact.name.trim() || !newContact.phone.trim()) return;
    const updated = [
      ...contacts,
      { id: `ec-${Date.now()}`, ...newContact, notify_sms: true, notify_whatsapp: true },
    ];
    setContacts(updated);
    await updatePatientProfile({ emergency_contacts: updated });
    setNewContact({ name: '', relation: '', phone: '' });
  };

  const handleRemoveContact = async (id) => {
    const updated = contacts.filter((c) => c.id !== id);
    setContacts(updated);
    await updatePatientProfile({ emergency_contacts: updated });
  };

  const tabs = [
    { id: 'overview', label: 'Overview', icon: AlertCircle, domain: 'family' },
    { id: 'history', label: 'Request History', icon: History, domain: 'emergency' },
    { id: 'profile', label: 'Medical Profile', icon: FileHeart, domain: 'records' },
    { id: 'saved', label: 'Saved Hospitals', icon: Bookmark, domain: 'hospital' },
    { id: 'contacts', label: 'Family Contacts', icon: Users, domain: 'family' },
    { id: 'notifications', label: `Notifications (${notifs.filter((n) => !n.is_read).length})`, icon: Bell, domain: 'route' },
    { id: 'consent', label: 'Consent & Privacy', icon: ShieldCheck, domain: 'records' },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-7">
      <DomainHero
        domain="family"
        badge="Patient & Bystander Hub · Simulated"
        title={`Welcome, ${currentUser.name}`}
        subtitle="Track urgent coordination, manage records, QR passes, family permissions, and everyday appointments."
        actions={
          <>
            <Link to="/emergency" className="btn-emergency px-4 py-2 text-xs">
              <AlertCircle className="h-4 w-4" aria-hidden="true" /> New Emergency Request
            </Link>
            <Link to="/care?tab=pass" className="btn-secondary px-3.5 py-2 text-xs">Share QR Pass</Link>
            <Link to="/care" className="btn-secondary px-3.5 py-2 text-xs">Care Hub</Link>
            <Link to="/family" className="btn-secondary px-3.5 py-2 text-xs">Family Circle</Link>
            <Link to="/services" className="btn-secondary px-3.5 py-2 text-xs">Services &amp; Afford</Link>
          </>
        }
      />

      <AccessibleTabs
        tabs={tabs}
        activeId={tab}
        onChange={switchTab}
        ariaLabel="Patient dashboard sections"
        idPrefix="patient"
        className="mt-5"
      />

      {tab === 'overview' && (
        <div role="tabpanel" id="patient-panel-overview" aria-labelledby="patient-tab-overview" className="mt-5 grid items-start gap-5 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-8">
            <div className="card border-l-4 border-l-domain-emergency p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold text-[var(--pr-theme-heading)]">Latest Emergency Request</h2>
                {latestReq && <AcceptanceBadge status={latestReq.status} />}
              </div>

              {latestReq ? (
                <div className="mt-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <div>
                      <span className="font-mono text-xs font-semibold text-domain-emergency-text">{latestReq.id}</span>
                      <h3 className="mt-0.5 text-lg font-bold text-[var(--pr-theme-heading)]">
                        {latestReq.selected_hospital_name}
                      </h3>
                      <p className="text-xs text-[var(--pr-theme-muted)]">
                        Category: <strong className="capitalize">{latestReq.category}</strong> · Pickup: {latestReq.location_label}
                      </p>
                    </div>
                    {latestReq.match_score && (
                      <div className="rounded-xl border border-domain-hospital-border bg-domain-hospital-soft px-3 py-1.5 text-center">
                        <div className="text-lg font-extrabold text-domain-hospital-text">{latestReq.match_score}</div>
                        <div className="text-[11px] font-bold uppercase text-domain-hospital-text">Match</div>
                      </div>
                    )}
                  </div>

                  {latestReq.hospital_response_reason && (
                    <div className="pr-theme-surface-tint mt-3 rounded-xl border p-3 text-xs text-[var(--pr-theme-body)]">
                      <strong>Hospital Response Note:</strong> {latestReq.hospital_response_reason}
                    </div>
                  )}

                  {latestReq.status.includes('Pending') && (
                    <div className="mt-3 rounded-xl border border-domain-route-border bg-domain-route-soft p-3 text-xs text-domain-route-text">
                      <strong>Status Unconfirmed:</strong> This hospital has not yet accepted from its staff dashboard.
                    </div>
                  )}

                  <div className="mt-4 flex flex-wrap gap-2">
                    <Link to="/ambulance" className="btn-route px-4 py-2 text-xs">
                      <Ambulance className="h-3.5 w-3.5" aria-hidden="true" /> Track Ambulance (Sim)
                    </Link>
                    {latestReq.selected_hospital_id && (
                      <Link to={`/hospitals/${latestReq.selected_hospital_id}`} className="btn-secondary px-4 py-2 text-xs">
                        Hospital Details
                      </Link>
                    )}
                    <Link to="/login" className="btn-secondary px-4 py-2 text-xs">
                      Sign In to Hospital Portal <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                </div>
              ) : (
                <div className="pr-theme-surface-tint mt-4 rounded-xl border p-6 text-center text-sm text-[var(--pr-theme-muted)]">
                  No emergency requests submitted yet.
                </div>
              )}
            </div>

            <div className="card border-l-4 border-l-domain-route p-6">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-[var(--pr-theme-heading)]">Ambulance Coordination Status</h2>
                <Link to="/ambulance" className="text-xs font-semibold text-domain-route-text hover:underline">Open Tracker</Link>
              </div>
              {latestAmb ? (
                <div className="mt-3 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-domain-route-border bg-domain-route-soft/60 p-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold text-[var(--pr-theme-heading)]">
                        {String(latestAmb.unit_code || '').replace(/\s*\(simulated\)\s*$/i, '')}
                      </span>
                      <SimulatedBadge label="Simulated" />
                    </div>
                    <p className="mt-1 text-xs text-[var(--pr-theme-body)]">
                      Status: <strong className="text-domain-route-text">{latestAmb.status}</strong> · Destination: {latestAmb.destination_hospital_name}
                    </p>
                  </div>
                  <div className="rounded-xl border border-domain-route-border bg-white px-4 py-2 text-center shadow-sm">
                    <div className="text-xl font-extrabold tabular-nums text-domain-route-text">{latestAmb.eta_mins}m</div>
                    <div className="text-[11px] font-semibold uppercase text-domain-route-text">Est. ETA</div>
                  </div>
                </div>
              ) : (
                <p className="mt-3 text-xs text-[var(--pr-theme-muted)]">No active ambulance simulation.</p>
              )}
            </div>

            <div className="card border-l-4 border-l-domain-hospital p-6">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-[var(--pr-theme-heading)]">Saved Hospitals</h2>
                <button onClick={() => switchTab('saved')} className="text-xs font-semibold text-domain-hospital-text hover:underline">
                  Manage ({savedHospitals.length})
                </button>
              </div>
              <div className={`mt-4 grid gap-3 ${savedHospitals.length > 1 ? 'sm:grid-cols-2' : 'grid-cols-1'}`}>
                {savedHospitals.length === 0 ? (
                  <p className="text-xs text-[var(--pr-theme-muted)]">No saved hospitals yet.</p>
                ) : (
                  savedHospitals.slice(0, 2).map((h) => (
                    <Link key={h.id} to={`/hospitals/${h.id}`} className="flex h-full flex-col justify-between rounded-xl border border-domain-hospital-border bg-domain-hospital-soft/35 p-4 transition hover:border-domain-hospital hover:bg-domain-hospital-soft/60">
                      <div>
                        <div className="flex items-center gap-2 text-xs font-semibold text-domain-hospital-text">
                          <Building2 className="h-3.5 w-3.5" aria-hidden="true" /> {h.district}
                        </div>
                        <div className="mt-1 text-sm font-bold text-[var(--pr-theme-heading)]">{h.name}</div>
                      </div>
                      <div className="mt-2 text-[11px] text-[var(--pr-theme-muted)]">
                        Beds: {h.available_beds} · ICU: {h.icu_available} · ER: {h.er_available} (Sim)
                      </div>
                    </Link>
                  ))
                )}
              </div>
            </div>
          </div>

          <div className="space-y-5 lg:col-span-4">
            <div className="card border-t-4 border-t-domain-records p-5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-[var(--pr-theme-heading)]">Critical Medical Snapshot</h3>
                <button onClick={() => switchTab('profile')} className="text-xs font-semibold text-domain-records-text hover:underline">Edit</button>
              </div>
              <div className="mt-4 space-y-3 text-xs">
                <div className="flex justify-between rounded-lg border border-domain-records-border/70 bg-domain-records-soft/50 px-3 py-2">
                  <span className="text-[var(--pr-theme-muted)]">Blood Group</span>
                  <span className="font-bold text-domain-emergency-text">{currentUser.blood_group || 'Not set'}</span>
                </div>
                <div>
                  <span className="text-[11px] font-bold uppercase text-[var(--pr-theme-muted)]">Allergies</span>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {(currentUser.allergies || []).length === 0 ? (
                      <span className="text-[var(--pr-theme-muted)]">None recorded</span>
                    ) : (
                      currentUser.allergies.map((a) => (
                        <span key={a} className="badge border border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text">{a}</span>
                      ))
                    )}
                  </div>
                </div>
                <div>
                  <span className="text-[11px] font-bold uppercase text-[var(--pr-theme-muted)]">Conditions</span>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {(currentUser.conditions || []).length === 0 ? (
                      <span className="text-[var(--pr-theme-muted)]">None recorded</span>
                    ) : (
                      currentUser.conditions.map((c) => (
                        <span key={c} className="badge border border-domain-records-border bg-domain-records-soft text-domain-records-text">{c}</span>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>

            <div className="card border-t-4 border-t-domain-family p-5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-[var(--pr-theme-heading)]">Recent Alerts</h3>
                <button onClick={() => switchTab('notifications')} className="text-xs font-semibold text-domain-family-text hover:underline">View All</button>
              </div>
              <div className="mt-3 space-y-2.5">
                {notifs.length === 0 ? (
                  <p className="text-xs text-[var(--pr-theme-muted)]">No alerts yet.</p>
                ) : (
                  notifs.slice(0, 3).map((n) => (
                    <div key={n.id} className="pr-theme-surface-tint rounded-xl border p-3 text-xs">
                      <div className="font-semibold text-[var(--pr-theme-heading)]">{n.title}</div>
                      <p className="mt-0.5 text-[11px] text-[var(--pr-theme-muted)]">{n.message}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'history' && (
        <div role="tabpanel" id="patient-panel-history" aria-labelledby="patient-tab-history" className="mt-5 card overflow-hidden">
          <div className="border-b border-[var(--pr-theme-border)] bg-domain-emergency-soft/50 px-6 py-4">
            <h2 className="text-base font-bold text-[var(--pr-theme-heading)]">Emergency Request History ({requests.length})</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[var(--pr-theme-surface-tint)] text-[11px] font-bold uppercase text-[var(--pr-theme-muted)]">
                <tr>
                  <th className="px-5 py-3">Request ID</th>
                  <th className="px-5 py-3">Category</th>
                  <th className="px-5 py-3">Hospital</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Hospital Note</th>
                  <th className="px-5 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--pr-theme-border)]/50">
                {requests.map((r) => {
                  const isOpen = expandedReqId === r.id;
                  return (
                    <React.Fragment key={r.id}>
                      <tr className="hover:bg-[var(--pr-theme-surface-tint)]">
                        <td className="px-5 py-3.5 font-mono font-semibold text-domain-emergency-text">{r.id}</td>
                        <td className="px-5 py-3.5 capitalize font-medium text-[var(--pr-theme-heading)]">{r.category}</td>
                        <td className="px-5 py-3.5 font-semibold text-[var(--pr-theme-heading)]">{r.selected_hospital_name}</td>
                        <td className="px-5 py-3.5"><AcceptanceBadge status={r.status} /></td>
                        <td className="px-5 py-3.5 max-w-xs text-[var(--pr-theme-body)]">{r.hospital_response_reason || 'Awaiting response'}</td>
                        <td className="px-5 py-3.5 text-right">
                          <button
                            type="button"
                            onClick={() => setExpandedReqId(isOpen ? null : r.id)}
                            aria-expanded={isOpen}
                            className="btn-secondary px-3 py-1 text-[11px]"
                          >
                            {isOpen ? 'Hide Details' : 'View Tracking Details'}
                          </button>
                        </td>
                      </tr>
                      {isOpen && (
                        <tr>
                          <td colSpan={6} className="bg-slate-50/70 p-4">
                            <EmergencyDetailPanel requestId={r.id} onUpdated={refreshFromBackend} />
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'profile' && (
        <form role="tabpanel" id="patient-panel-profile" aria-labelledby="patient-tab-profile" onSubmit={handleSaveProfile} className="mt-5 card mx-auto max-w-4xl p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-[var(--pr-theme-heading)]">Patient Profile &amp; Medical Information</h2>
            <SimulatedBadge label="Server Stored" />
          </div>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="profile-full-name" className="label-text">Full Name</label>
              <input id="profile-full-name" className="input-field" value={profileDraft.name} onChange={(e) => setProfileDraft({ ...profileDraft, name: e.target.value })} />
            </div>
            <div>
              <label htmlFor="profile-phone" className="label-text">Phone Number</label>
              <input id="profile-phone" type="tel" className="input-field" value={profileDraft.phone} onChange={(e) => setProfileDraft({ ...profileDraft, phone: e.target.value })} />
            </div>
            <div>
              <label htmlFor="profile-age" className="label-text">Age</label>
              <input id="profile-age" type="number" min={0} max={120} className="input-field" value={profileDraft.age} onChange={(e) => setProfileDraft({ ...profileDraft, age: e.target.value })} />
            </div>
            <div>
              <label htmlFor="profile-blood-group" className="label-text">Blood Group</label>
              <input id="profile-blood-group" className="input-field" value={profileDraft.blood_group} onChange={(e) => setProfileDraft({ ...profileDraft, blood_group: e.target.value })} />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="profile-allergies" className="label-text">Known Allergies (comma-separated)</label>
              <input id="profile-allergies" className="input-field" value={profileDraft.allergies} onChange={(e) => setProfileDraft({ ...profileDraft, allergies: e.target.value })} />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="profile-conditions" className="label-text">Existing Medical Conditions</label>
              <input id="profile-conditions" className="input-field" value={profileDraft.conditions} onChange={(e) => setProfileDraft({ ...profileDraft, conditions: e.target.value })} />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="profile-medications" className="label-text">Current Medications</label>
              <input id="profile-medications" className="input-field" value={profileDraft.medications} onChange={(e) => setProfileDraft({ ...profileDraft, medications: e.target.value })} />
            </div>
          </div>
          <button type="submit" className="btn-primary mt-5">Save Medical Profile</button>
        </form>
      )}

      {tab === 'profile' && (
        <form onSubmit={handleChangePassword} className="mt-5 card mx-auto max-w-4xl p-6">
          <h3 className="text-base font-bold text-[var(--pr-theme-heading)]">Change Account Password</h3>
          <p className="mt-1 text-xs text-slate-500">Use at least 8 characters. Other sessions should sign in again after changing your password.</p>
          {pwMsg && <div className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">{pwMsg}</div>}
          {pwErr && <div className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800">{pwErr}</div>}
          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="pw-current" className="label-text">Current Password</label>
              <input id="pw-current" type="password" autoComplete="current-password" className="input-field" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} required />
            </div>
            <div>
              <label htmlFor="pw-new" className="label-text">New Password</label>
              <input id="pw-new" type="password" autoComplete="new-password" minLength={8} className="input-field" value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} required />
            </div>
            <div>
              <label htmlFor="pw-confirm" className="label-text">Confirm New Password</label>
              <input id="pw-confirm" type="password" autoComplete="new-password" minLength={8} className="input-field" value={pwForm.confirm_password} onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })} required />
            </div>
          </div>
          <button type="submit" disabled={pwBusy} className="btn-secondary mt-4 text-xs">Update Password</button>
        </form>
      )}

      {tab === 'saved' && (
        <div
          role="tabpanel"
          id="patient-panel-saved"
          aria-labelledby="patient-tab-saved"
          className={`mt-5 grid gap-4 ${
            savedHospitals.length <= 1
              ? 'max-w-2xl grid-cols-1'
              : savedHospitals.length === 2
              ? 'sm:grid-cols-2'
              : 'sm:grid-cols-2 lg:grid-cols-3'
          }`}
        >
          {savedHospitals.length === 0 ? (
            <div className="card col-span-full p-6 text-sm text-slate-500">
              No saved hospitals yet. Bookmark any hospital from the Match Finder or Hospital Directory.
            </div>
          ) : (
            savedHospitals.map((h) => (
              <div key={h.id} className="card flex h-full flex-col justify-between p-5">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-[11px] font-bold uppercase text-domain-hospital-text">{h.district}</div>
                      <h3 className="mt-1 text-base font-bold text-[var(--pr-theme-heading)]">{h.name}</h3>
                    </div>
                    <button
                      onClick={() => toggleSavedHospital(h.id)}
                      className="touch-target shrink-0 rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-emergency"
                      aria-label={`Remove ${h.name} from saved hospitals`}
                      title="Remove"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>
                  <p className="mt-2 text-xs text-slate-600">{h.tier}</p>
                  <div className="mt-3 text-xs font-medium text-slate-700">
                    Beds: {h.available_beds} · ICU: {h.icu_available} · ER: {h.er_available}
                  </div>
                </div>
                <Link to={`/hospitals/${h.id}`} className="btn-secondary mt-5 w-full py-2 text-xs">
                  View Hospital Details
                </Link>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'contacts' && (
        <div role="tabpanel" id="patient-panel-contacts" aria-labelledby="patient-tab-contacts" className="mt-5 space-y-5">
        <div className="grid items-start gap-5 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-7">
            {contacts.length === 0 ? (
              <div className="card p-5 text-xs text-slate-500">No family emergency contacts added yet.</div>
            ) : (
              contacts.map((c) => (
                <div key={c.id} className="card flex flex-wrap items-center justify-between gap-3 p-5">
                  <div>
                    <div className="text-sm font-bold text-[var(--pr-theme-heading)]">{c.name} <span className="font-normal text-[var(--pr-theme-muted)]">({c.relation})</span></div>
                    <div className="mt-0.5 text-xs text-[var(--pr-theme-body)]">{c.phone}</div>
                    <div className="mt-2 flex gap-1.5">
                      <span className="badge border border-slate-300 bg-slate-100 text-slate-700">SMS Alert (Demo)</span>
                      <span className="badge border border-slate-300 bg-slate-100 text-slate-700">WhatsApp Alert (Demo)</span>
                    </div>
                  </div>
                  <button
                    onClick={() => handleRemoveContact(c.id)}
                    className="touch-target rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-red-50 hover:text-emergency"
                    aria-label={`Remove contact ${c.name}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))
            )}
          </div>
          <form onSubmit={handleAddContact} className="card p-5 lg:col-span-5">
            <h3 className="text-sm font-bold text-[var(--pr-theme-heading)]">Add Family Emergency Contact</h3>
            <p className="mt-1 text-[11px] text-slate-500">Simulated SMS/WhatsApp alerts preview notifications during emergencies.</p>
            <div className="mt-4 space-y-3">
              <div>
                <label htmlFor="contact-name" className="label-text">Contact Name *</label>
                <input id="contact-name" className="input-field" placeholder="Contact Name" value={newContact.name} onChange={(e) => setNewContact({ ...newContact, name: e.target.value })} required aria-required="true" />
              </div>
              <div>
                <label htmlFor="contact-relation" className="label-text">Relationship *</label>
                <input id="contact-relation" className="input-field" placeholder="e.g. Mother, Spouse" value={newContact.relation} onChange={(e) => setNewContact({ ...newContact, relation: e.target.value })} required aria-required="true" />
              </div>
              <div>
                <label htmlFor="contact-phone" className="label-text">Contact Phone Number *</label>
                <input id="contact-phone" type="tel" className="input-field" placeholder="+91 ..." value={newContact.phone} onChange={(e) => setNewContact({ ...newContact, phone: e.target.value })} required aria-required="true" />
              </div>
              <button type="submit" className="btn-family w-full text-xs">
                <Plus className="h-4 w-4" aria-hidden="true" /> Add Contact
              </button>
            </div>
          </form>
        </div>
        <WhatsAppAlertCard idPrefix="patient-wa" />
        </div>
      )}

      {tab === 'notifications' && (
        <div role="tabpanel" id="patient-panel-notifications" aria-labelledby="patient-tab-notifications" className="mt-5 space-y-5">
        <div className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-[var(--pr-theme-border)] bg-domain-route-soft/45 px-6 py-4">
            <h2 className="text-base font-bold text-[var(--pr-theme-heading)]">In-App &amp; Simulated Family Alerts</h2>
            <button onClick={() => markAllRead()} className="btn-secondary px-3 py-1.5 text-xs">
              <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" /> Mark All Read
            </button>
          </div>
          <div className="divide-y divide-[var(--pr-theme-border)]/50">
            {notifs.length === 0 ? (
              <div className="px-6 py-8 text-center text-xs text-[var(--pr-theme-muted)]">No notifications yet.</div>
            ) : (
              notifs.map((n) => (
                <div key={n.id} className={`flex flex-wrap items-start justify-between gap-3 px-6 py-4 ${!n.is_read ? 'bg-domain-family-soft/45' : 'bg-white'}`}>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold text-[var(--pr-theme-heading)]">{n.title}</span>
                      {n.channel !== 'in_app' && (
                        <span className="badge border border-slate-300 bg-slate-100 text-slate-700">
                          {n.channel === 'whatsapp_sim' ? 'WhatsApp Demo' : 'SMS Demo'}
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-[var(--pr-theme-body)]">{n.message}</p>
                  </div>
                  <span className="text-[11px] text-[var(--pr-theme-muted)]">
                    {new Date(n.created_at).toLocaleString()}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
        <div className="card pr-theme-surface-tint flex flex-wrap items-center justify-between gap-3 p-4 text-xs">
          <div className="space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              <strong className="text-[var(--pr-theme-heading)]">WhatsApp Notification Preferences</strong>
              <span className="badge border border-slate-300 bg-slate-100 text-slate-700">DEMO / NOT CONNECTED</span>
            </div>
            <p className="text-[11px] text-[var(--pr-theme-muted)]">
              Manage consent-based alert categories in Family Contacts. No medical records are sent over WhatsApp.
            </p>
          </div>
          <button
            type="button"
            onClick={() => switchTab('contacts')}
            className="btn-soft-family shrink-0 text-xs"
          >
            Open Family Contacts <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
        </div>
      )}

      {tab === 'consent' && (
        <div role="tabpanel" id="patient-panel-consent" aria-labelledby="patient-tab-consent" className="mt-5">
          <ConsentCentrePanel />
        </div>
      )}
    </div>
  );
}
