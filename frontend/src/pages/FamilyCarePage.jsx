import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Check, Lock, LogOut, MailPlus, RefreshCw, ShieldCheck, Trash2, Users, X } from 'lucide-react';
import { api } from '../lib/api';
import { useApp } from '../context/AppContext';
import { SimulatedBadge } from '../components/StatusBadge';
import { DomainHero } from '../components/DomainVisuals';
import LeafletMap from '../components/LeafletMap';
import { getLocationFreshness } from '../lib/locationFreshness';

const SCOPE_LABELS = {
  emergency_status: 'Emergency Status',
  ambulance_tracking: 'Ambulance Tracking',
  hospital_destination: 'Hospital Destination',
  appointments: 'Appointments',
  medical_records: 'Selected Medical Records',
  medication_reminders: 'Medication Reminders',
  recovery_updates: 'Recovery Updates',
  emergency_notifications: 'Emergency Notifications',
};

export default function FamilyCarePage() {
  const { currentUser, showToast } = useApp();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [invite, setInvite] = useState({ email: '', relationship: 'Spouse', initial_scopes: ['emergency_status'] });
  const [busy, setBusy] = useState('');

  const load = useCallback(async () => {
    if (!currentUser) return;
    setLoading(true);
    setError('');
    try {
      setData(await api.familyDashboard());
    } catch (err) {
      setError(err.message || 'Unable to load Family Circle.');
    } finally {
      setLoading(false);
    }
  }, [currentUser]);

  useEffect(() => { load(); }, [load]);

  // Lightweight background sync so consented family sees status & simulated GPS updates automatically
  useEffect(() => {
    if (!currentUser) return undefined;
    const id = setInterval(() => {
      if (document.visibilityState === 'visible' && navigator.onLine) {
        api.familyDashboard().then(setData).catch(() => {});
      }
    }, 8000);
    return () => clearInterval(id);
  }, [currentUser]);

  if (!currentUser) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <div className="card p-8">
          <Lock className="mx-auto h-8 w-8 text-domain-family" />
          <h1 className="mt-4 font-display text-2xl font-bold text-navy-800">Sign In to Manage Your Family Circle</h1>
          <p className="mt-2 text-sm text-slate-600">Every adult family member uses their own independent account with granular consent controls.</p>
          <Link to="/login" className="btn-primary mt-6">Sign In / Register</Link>
        </div>
      </div>
    );
  }

  const handleInvite = async (e) => {
    e.preventDefault();
    setBusy('invite');
    setError('');
    try {
      await api.familyInvite({ ...invite, account_type: 'adult_independent' });
      setInvite({ email: '', relationship: 'Spouse', initial_scopes: ['emergency_status'] });
      showToast('Invitation Sent', 'Demo invitation recorded for independent account.', 'success');
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy('');
    }
  };

  const togglePerm = async (memId, scope, currentlyGranted) => {
    setBusy(`${memId}:${scope}`);
    try {
      await api.familyUpdatePermissions(memId, [{ scope, granted: !currentlyGranted }]);
      showToast('Permission Updated', `${SCOPE_LABELS[scope]} ${!currentlyGranted ? 'granted' : 'revoked'}.`, 'info');
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy('');
    }
  };

  const respondInvite = async (id, decision) => {
    setBusy(id);
    try {
      await api.familyRespondInvite(id, decision);
      showToast(decision === 'accept' ? 'Invitation Accepted' : 'Invitation Declined', '', 'success');
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy('');
    }
  };

  const removeMember = async (id) => {
    setBusy(id);
    try {
      await api.familyRemoveMember(id);
      showToast('Member Removed', 'All sharing permissions revoked immediately.', 'warning');
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy('');
    }
  };

  const leaveCircle = async (circleId) => {
    setBusy(circleId);
    try {
      await api.familyLeaveCircle(circleId);
      showToast('Left Family Circle', '', 'info');
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy('');
    }
  };

  const ownMembers = data?.own_members || [];
  const pendingInvites = data?.pending_invitations || [];
  const sharedWithMe = data?.shared_with_me || [];
  const scopes = data?.available_scopes || Object.keys(SCOPE_LABELS);

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 space-y-6">
      <DomainHero
        domain="family"
        badge="PULSE FAMILY · Independent Accounts"
        title="Family Circle & Caregiver Consent"
        subtitle="Membership never grants unrestricted medical record access. Every permission can be restricted, expired, or revoked instantly."
        actions={
          <Link to="/patient?tab=consent" className="btn-secondary text-xs">
            <ShieldCheck className="h-4 w-4 text-tealcare" aria-hidden="true" /> Consent Centre
          </Link>
        }
      />

      {data?.guardianship_notice && (
        <div className="rounded-xl border border-domain-route-border bg-domain-route-soft px-4 py-3 text-xs text-domain-route-text">
          <strong>Important Policy:</strong> {data.guardianship_notice}
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-4 py-3 text-xs text-domain-emergency-text">
          {error}
        </div>
      )}

      {pendingInvites.length > 0 && (
        <section className="card border-l-4 border-l-domain-family p-5">
          <h2 className="text-base font-bold text-navy-800">Pending Invitations ({pendingInvites.length})</h2>
          <div className="mt-3 space-y-2">
            {pendingInvites.map((inv) => (
              <div key={inv.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <div>
                  <div className="font-bold text-navy-800">Invitation ({inv.relationship})</div>
                  <div className="text-slate-600">From circle {inv.circle_id} · Expires {new Date(inv.invite_expires_at).toLocaleDateString()}</div>
                </div>
                <div className="flex gap-2">
                  <button type="button" disabled={busy === inv.id} onClick={() => respondInvite(inv.id, 'accept')} className="btn-teal px-3 py-1.5 text-xs">
                    <Check className="h-3.5 w-3.5" aria-hidden="true" /> Accept
                  </button>
                  <button type="button" disabled={busy === inv.id} onClick={() => respondInvite(inv.id, 'decline')} className="btn-secondary px-3 py-1.5 text-xs">
                    <X className="h-3.5 w-3.5" aria-hidden="true" /> Decline
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <form onSubmit={handleInvite} className="card p-5 lg:col-span-4 space-y-3 h-fit">
          <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
            <MailPlus className="h-4 w-4 text-domain-family" aria-hidden="true" /> Invite Adult Family Member
          </h2>
          <p className="text-[11px] text-slate-500">No external email is sent in demo mode. Registered users see invitations here immediately.</p>
          <div>
            <label htmlFor="fam-email" className="label-text">Member Email *</label>
            <input id="fam-email" type="email" required className="input-field text-xs" value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} placeholder="family@example.com" />
          </div>
          <div>
            <label htmlFor="fam-rel" className="label-text">Relationship Label *</label>
            <input id="fam-rel" required className="input-field text-xs" value={invite.relationship} onChange={(e) => setInvite({ ...invite, relationship: e.target.value })} placeholder="Spouse, Parent, Sibling…" />
          </div>
          <div>
            <div className="label-text">Initial Opt-In Permissions</div>
            <div className="mt-1 space-y-1">
              {scopes.map((sc) => (
                <label key={sc} className="flex items-center gap-2 text-[11px] text-slate-700">
                  <input
                    type="checkbox"
                    checked={invite.initial_scopes.includes(sc)}
                    onChange={(e) => {
                      const next = e.target.checked
                        ? [...invite.initial_scopes, sc]
                        : invite.initial_scopes.filter((x) => x !== sc);
                      setInvite({ ...invite, initial_scopes: next });
                    }}
                  />
                  <span>{SCOPE_LABELS[sc] || sc}</span>
                </label>
              ))}
            </div>
          </div>
          <button type="submit" disabled={busy === 'invite'} className="btn-family w-full text-xs">
            {busy === 'invite' ? 'Sending…' : 'Send Independent Invitation'}
          </button>
        </form>

        <section className="card p-5 lg:col-span-8 space-y-4">
          <h2 className="text-base font-bold text-navy-800">My Circle Members &amp; Granular Permissions ({ownMembers.length})</h2>
          {loading ? (
            <p className="text-xs text-slate-500">Loading circle…</p>
          ) : ownMembers.length === 0 ? (
            <p className="text-xs text-slate-500">No members invited yet. Invite an adult family member to share selected care updates.</p>
          ) : (
            <div className="space-y-4">
              {ownMembers.map((m) => (
                <div key={m.id} className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-bold text-navy-800">{m.member_name || m.invited_email}</span>
                      <span className="ml-2 text-slate-500">({m.relationship})</span>
                      <span className="badge ml-2 border border-slate-300 bg-white capitalize text-[10px]">{m.status}</span>
                    </div>
                    {m.status !== 'revoked' && (
                      <button type="button" onClick={() => removeMember(m.id)} className="btn-secondary border-red-200 px-2.5 py-1 text-[11px] text-emergency hover:bg-red-50">
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" /> Remove
                      </button>
                    )}
                  </div>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    {scopes.map((sc) => {
                      const p = m.permissions?.[sc];
                      const active = Boolean(p?.granted && !p?.revoked_at);
                      return (
                        <button
                          key={sc}
                          type="button"
                          disabled={m.status === 'revoked' || busy === `${m.id}:${sc}`}
                          onClick={() => togglePerm(m.id, sc, active)}
                          className={`flex items-center justify-between rounded-lg border px-2.5 py-1.5 text-left text-[11px] transition disabled:opacity-50 ${
                            active
                              ? 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text font-semibold'
                              : 'border-slate-200 bg-white text-slate-600'
                          }`}
                        >
                          <span>{SCOPE_LABELS[sc] || sc}</span>
                          <span>{active ? 'Granted' : 'Off'}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-navy-800">Shared With Me ({sharedWithMe.length})</h2>
          <button type="button" onClick={load} className="btn-secondary px-2.5 py-1 text-[11px]">
            <RefreshCw className="h-3 w-3" aria-hidden="true" /> Refresh
          </button>
        </div>
        {sharedWithMe.length === 0 ? (
          <p className="text-xs text-slate-500">No family members are currently sharing care updates with your account.</p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {sharedWithMe.map((view) => (
              <div key={view.circle_id} className="rounded-xl border border-domain-family-border bg-domain-family-soft/25 p-4 text-xs space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="font-bold text-navy-800">{view.owner_name}</div>
                    <div className="text-[11px] text-slate-600">Role: {view.relationship} · Scopes: {view.active_scopes.length}</div>
                  </div>
                  <button type="button" onClick={() => leaveCircle(view.circle_id)} className="btn-secondary px-2.5 py-1 text-[11px]">
                    <LogOut className="h-3 w-3" aria-hidden="true" /> Leave
                  </button>
                </div>
                {view.shared_emergencies?.length > 0 && (
                  <div className="rounded-lg bg-white p-2.5 border border-slate-200 space-y-1.5">
                    <div className="font-semibold text-domain-emergency-text">Shared Emergency Status (Simulated)</div>
                    {view.shared_emergencies.map((em) => (
                      <div key={em.id} className="text-[11px] text-slate-700 border-t border-slate-100 pt-1 first:border-t-0 first:pt-0">
                        <div className="font-semibold">{em.id} — {em.status}</div>
                        <div className="text-slate-600">{em.selected_hospital_name}</div>
                        {em.hospital_response_reason && (
                          <div className="text-[10px] text-slate-500">Note: {em.hospital_response_reason}</div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {view.shared_ambulances?.length > 0 && (
                  <div className="rounded-lg bg-amber-50/70 p-2.5 border border-amber-300 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <span className="font-bold text-amber-950">Shared Ambulance Tracking</span>
                      <span className="rounded-full bg-amber-200 px-2 py-0.5 text-[9px] font-extrabold uppercase text-amber-950">
                        Simulated GPS · Not Live
                      </span>
                    </div>
                    {view.shared_ambulances.map((a) => {
                      const f = getLocationFreshness(a.updated_at);
                      return (
                      <div key={a.id} className="space-y-2 text-[11px] text-slate-800">
                        <div className="flex flex-wrap items-center justify-between gap-1">
                          <span className="font-semibold">{a.unit_code || a.id} — {a.status}</span>
                          <span className="flex items-center gap-1.5">
                            <span>ETA ~{a.eta_mins}m (Sim)</span>
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[9px] font-bold ${
                                f.isStale
                                  ? 'border-red-300 bg-red-100 text-red-900'
                                  : 'border-emerald-300 bg-emerald-100 text-emerald-900'
                              }`}
                            >
                              {f.label}
                            </span>
                          </span>
                        </div>
                        {a.current_lat != null && a.current_lng != null && (
                          <LeafletMap
                            patientLocation={
                              a.pickup_lat != null && a.pickup_lng != null
                                ? { label: a.pickup_label || 'Pickup', lat: a.pickup_lat, lng: a.pickup_lng }
                                : null
                            }
                            hospitals={
                              a.destination_lat != null && a.destination_lng != null
                                ? [{
                                    id: a.destination_hospital_id,
                                    name: a.destination_hospital_name,
                                    district: '',
                                    lat: a.destination_lat,
                                    lng: a.destination_lng,
                                    available_beds: '—',
                                    icu_available: '—',
                                    er_available: '—',
                                    acceptance_status: 'Simulated',
                                  }]
                                : []
                            }
                            selectedHospitalId={a.destination_hospital_id}
                            ambulance={a}
                            height="220px"
                            showRoute={Boolean(a.destination_lat != null)}
                          />
                        )}
                      </div>
                      );
                    })}
                  </div>
                )}
                {view.shared_appointments?.length > 0 && (
                  <div className="rounded-lg bg-white p-2 border border-slate-200">
                    <div className="font-semibold text-domain-doctor-text">Shared Appointments</div>
                    {view.shared_appointments.map((ap) => (
                      <div key={ap.id} className="text-[11px] text-slate-700">{ap.doctor_name} — {ap.date_time} ({ap.status})</div>
                    ))}
                  </div>
                )}
                {view.shared_documents?.length > 0 && (
                  <div className="rounded-lg bg-white p-2 border border-slate-200">
                    <div className="font-semibold text-domain-records-text">Shared Medical Documents</div>
                    {view.shared_documents.map((d) => (
                      <div key={d.id} className="text-[11px] text-slate-700">{d.title} ({d.category})</div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
