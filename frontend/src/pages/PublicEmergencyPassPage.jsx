import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  Accessibility,
  AlertTriangle,
  Clock,
  Droplets,
  HeartPulse,
  Lock,
  Phone,
  Pill,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { api } from '../lib/api';

function SectionCard({ icon: Icon, title, children, tone = 'slate' }) {
  const toneCls =
    tone === 'emergency'
      ? 'border-red-300 bg-red-50/80 dark:border-red-800 dark:bg-red-950/40'
      : 'border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900';
  const headingCls =
    tone === 'emergency'
      ? 'text-red-900 dark:text-red-200'
      : 'text-slate-900 dark:text-slate-100';
  return (
    <section className={`rounded-xl border p-4 shadow-sm ${toneCls}`}>
      <h2 className={`flex items-center gap-2 text-sm font-bold ${headingCls}`}>
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
        {title}
      </h2>
      <div className="mt-2.5 text-sm text-slate-800 dark:text-slate-100">{children}</div>
    </section>
  );
}

export default function PublicEmergencyPassPage() {
  const { token } = useParams();
  const [state, setState] = useState({ status: 'loading', data: null, error: '', code: 0 });

  useEffect(() => {
    let active = true;
    setState({ status: 'loading', data: null, error: '', code: 0 });
    api
      .careGetPublicPass(token || '')
      .then((data) => {
        if (!active) return;
        setState({ status: 'ready', data, error: '', code: 200 });
      })
      .catch((err) => {
        if (!active) return;
        setState({
          status: 'error',
          data: null,
          error: err.message || 'Unable to load emergency summary.',
          code: err.status || 0,
        });
      });
    return () => {
      active = false;
    };
  }, [token]);

  const data = state.data;
  const sd = data?.shared_data || {};
  const scopes = new Set(data?.allowed_scopes || []);

  return (
    <div className="mx-auto min-h-[75vh] w-full max-w-2xl px-4 py-6 sm:py-10">
      {/* Always-accessible emergency call banner */}
      <div className="rounded-2xl bg-red-700 p-4 text-white shadow-md sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-red-100">
              <HeartPulse className="h-4 w-4" aria-hidden="true" />
              PULSEROUTE · Emergency Health Pass
            </div>
            <h1 className="mt-1 font-display text-xl font-bold sm:text-2xl">
              Consent-Based Emergency Summary
            </h1>
          </div>
          <a
            href="tel:112"
            className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-extrabold text-red-700 shadow hover:bg-red-50"
          >
            <Phone className="h-4 w-4" aria-hidden="true" />
            Call 112
          </a>
        </div>
      </div>

      {state.status === 'loading' && (
        <div className="mt-5 rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
          Verifying pass token, expiry, and patient consent…
        </div>
      )}

      {state.status === 'error' && (
        <div
          role="alert"
          className="mt-5 rounded-xl border border-red-300 bg-red-50 p-6 text-center dark:border-red-800 dark:bg-red-950/40"
        >
          <AlertTriangle className="mx-auto h-9 w-9 text-red-600 dark:text-red-400" aria-hidden="true" />
          <h2 className="mt-3 text-lg font-bold text-red-900 dark:text-red-100">
            {state.code === 410
              ? 'Emergency Pass No Longer Active'
              : state.code === 429
              ? 'Too Many Requests'
              : 'Emergency Pass Unavailable'}
          </h2>
          <p className="mt-1.5 text-sm text-red-800 dark:text-red-200">{state.error}</p>
          <p className="mt-3 text-xs text-slate-700 dark:text-slate-300">
            For immediate emergency help, call <strong>112</strong> directly.
          </p>
          <Link to="/" className="btn-secondary mt-5 text-xs">
            Go to PULSEROUTE Home
          </Link>
        </div>
      )}

      {state.status === 'ready' && data && (
        <div className="mt-5 space-y-4">
          {/* Patient identity & consent metadata */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-900">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Patient Name
                </p>
                <p className="mt-0.5 text-xl font-bold text-slate-900 dark:text-white">
                  {sd.patient_display_name || 'Patient'}
                </p>
                <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">
                  Purpose: {data.purpose} · Pass <span className="font-mono">{data.pass_id}</span>
                </p>
              </div>
              <div className="flex flex-col items-end gap-1.5">
                {data.is_simulated && (
                  <span className="rounded-full border border-amber-300 bg-amber-100 px-2.5 py-0.5 text-[10px] font-bold text-amber-900 dark:border-amber-700 dark:bg-amber-900/50 dark:text-amber-200">
                    Simulated Demo Data
                  </span>
                )}
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[10px] font-bold text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200">
                  <ShieldCheck className="h-3 w-3" aria-hidden="true" /> Active Consent
                </span>
              </div>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-200 pt-2.5 text-[11px] text-slate-600 dark:border-slate-700 dark:text-slate-300">
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                Expires: {new Date(data.expires_at).toLocaleString()}
              </span>
              <span>Source: Patient-entered (unverified unless noted)</span>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {scopes.has('blood_group') && (
              <SectionCard icon={Droplets} title="Blood Group" tone="emergency">
                <p className="text-2xl font-extrabold">{sd.blood_group || 'Not provided'}</p>
              </SectionCard>
            )}

            {scopes.has('allergies') && (
              <SectionCard icon={AlertTriangle} title="Allergies" tone="emergency">
                {Array.isArray(sd.allergies) && sd.allergies.length > 0 ? (
                  <ul className="flex flex-wrap gap-1.5">
                    {sd.allergies.map((item) => (
                      <li
                        key={item}
                        className="rounded-full bg-red-200 px-2.5 py-0.5 text-xs font-bold text-red-950 dark:bg-red-800 dark:text-white"
                      >
                        {item}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-slate-600 dark:text-slate-300">No known allergies entered.</p>
                )}
              </SectionCard>
            )}
          </div>

          {scopes.has('conditions') && (
            <SectionCard icon={HeartPulse} title="Key Medical Conditions">
              {Array.isArray(sd.conditions) && sd.conditions.length > 0 ? (
                <ul className="list-disc space-y-1 pl-5 text-sm">
                  {sd.conditions.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-600 dark:text-slate-300">None entered.</p>
              )}
            </SectionCard>
          )}

          {scopes.has('current_medications') && (
            <SectionCard icon={Pill} title="Current Medications">
              {Array.isArray(sd.current_medications) && sd.current_medications.length > 0 ? (
                <ul className="list-disc space-y-1 pl-5 text-sm">
                  {sd.current_medications.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-600 dark:text-slate-300">None entered.</p>
              )}
            </SectionCard>
          )}

          {scopes.has('accessibility_requirements') && (
            <SectionCard icon={Accessibility} title="Accessibility Requirements">
              {Array.isArray(sd.accessibility_requirements) && sd.accessibility_requirements.length > 0 ? (
                <ul className="list-disc space-y-1 pl-5 text-sm">
                  {sd.accessibility_requirements.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-slate-600 dark:text-slate-300">None entered.</p>
              )}
            </SectionCard>
          )}

          {scopes.has('emergency_contacts') && (
            <SectionCard icon={Users} title="Authorized Family & Emergency Contacts">
              {Array.isArray(sd.emergency_contacts) && sd.emergency_contacts.length > 0 ? (
                <div className="space-y-2.5">
                  {sd.emergency_contacts.map((c, idx) => (
                    <div
                      key={`${c.phone}-${idx}`}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800"
                    >
                      <div>
                        <p className="text-sm font-bold text-slate-900 dark:text-white">{c.name}</p>
                        <p className="text-xs text-slate-600 dark:text-slate-300">
                          {c.relation}
                          {c.source === 'authorized_family' ? ' · Authorized Family Circle' : ' · Emergency Contact'}
                        </p>
                      </div>
                      <a
                        href={`tel:${c.phone}`}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-800"
                      >
                        <Phone className="h-3.5 w-3.5" aria-hidden="true" />
                        {c.phone}
                      </a>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-600 dark:text-slate-300">No emergency contacts shared on this pass.</p>
              )}
            </SectionCard>
          )}

          {/* Privacy boundary notice */}
          <div className="flex items-start gap-2.5 rounded-xl border border-slate-300 bg-slate-100 p-3.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200">
            <Lock className="mt-0.5 h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden="true" />
            <div>
              <strong>Privacy Protection:</strong> Only the details selected by the patient above are shown. Full medical records, lab reports, discharge summaries, prescriptions, and personal account details remain strictly private. This scan event has been recorded for the patient&apos;s security log.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
