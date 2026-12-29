import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Clock,
  Eye,
  FileCheck2,
  Info,
  Loader2,
  ShieldCheck,
  ShieldOff,
  XCircle,
} from 'lucide-react';
import { api } from '../lib/api';

const SUPPORTED_PURPOSES = [
  {
    id: 'emergency_alerts',
    label: 'Emergency Status Alerts',
    description: 'Receive in-app and future consented notifications when hospital confirmation status changes.',
    scope: ['emergency_alerts', 'hospital_status_updates'],
    expiryNote: 'Active until withdrawn',
  },
  {
    id: 'whatsapp_alerts',
    label: 'WhatsApp Coordination Updates (DEMO / NOT CONNECTED)',
    description: 'Records your preference for future Meta WhatsApp Business alerts. No live WhatsApp messages are sent in demo mode.',
    scope: ['emergency_alerts', 'appointment_reminders'],
    expiryNote: 'Active until withdrawn (opt-in required before live messaging)',
  },
  {
    id: 'clinical_summary_share',
    label: 'Assigned Clinician Summary Sharing',
    description: 'Allows your assigned treating doctor to review your submitted allergy and condition summary during active care.',
    scope: ['allergies', 'conditions', 'current_medications'],
    expiryNote: 'Scoped strictly to active assigned care relationships',
  },
];

const ACCESS_MATRIX = [
  { role: 'You (Patient)', access: 'Full access to your own profile, requests, records, and consent history.' },
  { role: 'Assigned Treating Doctor', access: 'Only appointments, consultations, and prescriptions assigned directly to them.' },
  { role: 'Hospital Admin', access: 'Facility readiness and emergency requests routed to their hospital (no private prescriptions).' },
  { role: 'Platform Admin', access: 'Operational network overview and sanitized security audit logs (no broad clinical PHI access).' },
  { role: 'Family Caregivers', access: 'Future module — not yet active. Requires independent account and granular permission grant.' },
];

function formatDate(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export default function ConsentCentrePanel() {
  const [data, setData] = useState({ consents: [], history: [], active_purposes: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyPurpose, setBusyPurpose] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.listConsents();
      setData({
        consents: res.consents || [],
        history: res.history || [],
        active_purposes: res.active_purposes || [],
      });
    } catch (err) {
      setError(err.message || 'Unable to load consent records.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleGrant = async (purposeCfg) => {
    setBusyPurpose(purposeCfg.id);
    setError('');
    try {
      await api.recordConsent({
        purpose: purposeCfg.id,
        scope: purposeCfg.scope,
        language: 'en',
        policy_version: 'v1',
        granted: true,
      });
      await load();
    } catch (err) {
      setError(err.message || 'Could not record consent.');
    } finally {
      setBusyPurpose('');
    }
  };

  const handleWithdraw = async (consent) => {
    setBusyPurpose(consent.purpose);
    setError('');
    try {
      await api.withdrawConsent(consent.id);
      await load();
    } catch (err) {
      setError(err.message || 'Could not withdraw consent.');
    } finally {
      setBusyPurpose('');
    }
  };

  const activeMap = new Map(data.consents.map((c) => [c.purpose, c]));

  return (
    <div className="space-y-6">
      <div className="card border border-domain-records-border bg-white p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full border border-domain-records-border bg-domain-records-soft px-3 py-1 text-xs font-semibold text-domain-records-text">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" /> DPDP Consent Centre
            </div>
            <h2 className="mt-2 font-display text-xl font-bold text-navy-800">
              Manage Your Data &amp; Alert Permissions
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-slate-600">
              Every grant and withdrawal is recorded as a new immutable event so your consent history is never overwritten.
              Official emergency dispatch always remains <strong>112</strong> regardless of optional preferences.
            </p>
          </div>
          <button
            type="button"
            onClick={load}
            disabled={loading}
            className="btn-secondary text-xs"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
            Refresh
          </button>
        </div>

        {error && (
          <div role="alert" className="mt-4 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
            <XCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div className="mt-6 flex items-center gap-2 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Loading your consent preferences…
          </div>
        ) : (
          <div className="mt-5 grid gap-4 md:grid-cols-3">
            {SUPPORTED_PURPOSES.map((p) => {
              const active = activeMap.get(p.id);
              const isBusy = busyPurpose === p.id;
              return (
                <div
                  key={p.id}
                  className={`flex flex-col justify-between rounded-2xl border p-4 transition-colors ${
                    active ? 'border-emerald-200 bg-emerald-50/40' : 'border-slate-200 bg-slate-50/60'
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                        active ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'
                      }`}>
                        {active ? (
                          <><CheckCircle2 className="h-3 w-3" aria-hidden="true" /> Active</>
                        ) : (
                          <><ShieldOff className="h-3 w-3" aria-hidden="true" /> Not Granted</>
                        )}
                      </span>
                      <span className="text-[11px] font-medium text-slate-500">Policy v1</span>
                    </div>
                    <h3 className="mt-3 text-sm font-bold text-navy-800">{p.label}</h3>
                    <p className="mt-1 text-xs leading-relaxed text-slate-600">{p.description}</p>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {p.scope.map((s) => (
                        <span key={s} className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-600">
                          {s}
                        </span>
                      ))}
                    </div>
                    <p className="mt-2.5 flex items-center gap-1 text-[11px] text-slate-500">
                      <Clock className="h-3 w-3 shrink-0" aria-hidden="true" /> {p.expiryNote}
                    </p>
                  </div>
                  <div className="mt-4">
                    {active ? (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleWithdraw(active)}
                        className="btn-secondary w-full justify-center border-red-200 text-xs text-red-700 hover:bg-red-50"
                      >
                        {isBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : <ShieldOff className="h-3.5 w-3.5" aria-hidden="true" />}
                        Withdraw Consent
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleGrant(p)}
                        className="btn-primary w-full justify-center text-xs"
                      >
                        {isBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : <FileCheck2 className="h-3.5 w-3.5" aria-hidden="true" />}
                        Grant Consent
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-5 sm:p-6">
          <div className="flex items-center gap-2 text-navy-800">
            <Eye className="h-4 w-4 text-domain-records-text" aria-hidden="true" />
            <h3 className="text-base font-bold">Who Can Access Which Information</h3>
          </div>
          <ul className="mt-4 divide-y divide-slate-100 text-xs">
            {ACCESS_MATRIX.map((row) => (
              <li key={row.role} className="py-2.5">
                <div className="font-bold text-navy-800">{row.role}</div>
                <div className="mt-0.5 text-slate-600">{row.access}</div>
              </li>
            ))}
          </ul>
          <p className="mt-3 flex items-start gap-1.5 rounded-xl bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" aria-hidden="true" />
            No patient record is ever public. Envelope encryption and external messaging integrations require separate activation.
          </p>
        </div>

        <div className="card p-5 sm:p-6">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-navy-800">
              <Clock className="h-4 w-4 text-domain-family-text" aria-hidden="true" />
              <h3 className="text-base font-bold">Append-Only Consent History</h3>
            </div>
            <span className="text-[11px] font-semibold text-slate-500">{data.history.length} event{data.history.length === 1 ? '' : 's'}</span>
          </div>
          {data.history.length === 0 ? (
            <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-xs text-slate-500">
              No consent events recorded yet. Granting or withdrawing a permission above appends a permanent audit entry here.
            </div>
          ) : (
            <ol className="mt-4 max-h-72 space-y-2.5 overflow-y-auto pr-1">
              {data.history.map((ev) => {
                const isGrant = ev.event_type === 'granted';
                return (
                  <li key={ev.id} className="flex items-start justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/70 px-3.5 py-2.5 text-xs">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          isGrant ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                        }`}>
                          {ev.event_type}
                        </span>
                        <span className="font-semibold text-navy-800">{ev.purpose}</span>
                      </div>
                      <div className="mt-1 text-[11px] text-slate-500">
                        Scope: {(ev.scope || []).join(', ') || 'none'} · Policy {ev.policy_version || 'v1'} · ID {ev.id}
                      </div>
                    </div>
                    <time className="shrink-0 text-[11px] text-slate-500">{formatDate(ev.created_at)}</time>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      </div>
    </div>
  );
}
