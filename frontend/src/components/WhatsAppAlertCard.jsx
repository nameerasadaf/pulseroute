import React, { useState } from 'react';
import { Lock, MessageCircle, ShieldCheck, Unplug } from 'lucide-react';

const PREFERENCE_ITEMS = [
  { key: 'emergency_status', label: 'Emergency request status changes', hint: 'Generic status alert only (no symptoms)' },
  { key: 'hospital_decision', label: 'Hospital acceptance / decline updates', hint: 'Links securely back to your account' },
  { key: 'ambulance_stage', label: 'Ambulance journey stage updates', hint: 'ETA estimate link when available' },
  { key: 'appointments', label: 'Appointment reminders', hint: 'Date & time reminder only' },
  { key: 'family_alerts', label: 'Family Circle permission-based alerts', hint: 'Only to opted-in consented contacts' },
];

/**
 * Consent-based WhatsApp Communication Preview Card (PULSE WHATSAPP).
 *
 * Honesty rules:
 * - Official WhatsApp Business API is NOT configured in this prototype.
 * - Always labelled DEMO / NOT CONNECTED in neutral slate.
 * - NEVER invents a WhatsApp phone number or claims message delivery.
 * - Preview messages contain ZERO medical records, diagnoses, or allergies.
 */
export default function WhatsAppAlertCard({ compact = false, idPrefix = 'wa', className = '' }) {
  const [optedIn, setOptedIn] = useState(false);
  const [prefs, setPrefs] = useState({
    emergency_status: true,
    hospital_decision: true,
    ambulance_stage: true,
    appointments: false,
    family_alerts: false,
  });

  const togglePref = (key) => {
    setPrefs((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const optInId = `${idPrefix}-demo-opt-in`;

  return (
    <section
      aria-label="WhatsApp notification preferences demo"
      className={`card overflow-hidden ${className}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-domain-pharmacy-border bg-domain-pharmacy-soft/70 px-5 py-4">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-domain-pharmacy-text text-white shadow-soft">
            <MessageCircle className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-bold text-navy-800">
                PULSE WHATSAPP Alerts
              </h3>
              <span className="badge border border-slate-300 bg-slate-100 text-slate-700">
                <Unplug className="h-3 w-3 shrink-0" aria-hidden="true" />
                DEMO / NOT CONNECTED
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-700">
              Official WhatsApp Business API is not connected. No messages are sent or delivered in demo mode.
            </p>
          </div>
        </div>
      </div>

      <div className={`space-y-4 p-5 ${compact ? 'text-xs' : 'text-xs sm:text-sm'}`}>
        {/* Consent-based opt-in toggle */}
        <label
          htmlFor={optInId}
          className="flex min-h-[44px] cursor-pointer items-start gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5 transition hover:border-domain-pharmacy-border"
        >
          <input
            id={optInId}
            type="checkbox"
            checked={optedIn}
            onChange={(e) => setOptedIn(e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0 rounded border-slate-300 text-domain-pharmacy-text focus:ring-domain-pharmacy"
          />
          <span className="min-w-0">
            <span className="block text-xs font-bold text-navy-800">
              Preview opt-in consent for WhatsApp alerts (local demo state only)
            </span>
            <span className="mt-0.5 block text-[11px] text-slate-600">
              Official Business Number: <strong>Not connected</strong>. Enabling this switch previews your preferences locally without transmitting data or sending messages.
            </span>
          </span>
        </label>

        {/* Granular notification preferences */}
        <fieldset disabled={!optedIn} className={!optedIn ? 'opacity-65' : ''}>
          <legend className="label-text">Alert Categories (Consent-Scoped)</legend>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            {PREFERENCE_ITEMS.map((item) => {
              const id = `${idPrefix}-pref-${item.key}`;
              return (
                <label
                  key={item.key}
                  htmlFor={id}
                  className="flex min-h-[44px] cursor-pointer items-start gap-2.5 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-xs transition hover:border-domain-pharmacy-border"
                >
                  <input
                    id={id}
                    type="checkbox"
                    checked={Boolean(prefs[item.key])}
                    onChange={() => togglePref(item.key)}
                    className="mt-0.5 h-4 w-4 shrink-0 rounded border-slate-300 text-domain-pharmacy-text focus:ring-domain-pharmacy"
                  />
                  <span className="min-w-0">
                    <span className="block font-semibold text-navy-800">{item.label}</span>
                    <span className="block text-[11px] text-slate-600">{item.hint}</span>
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>

        {/* Non-PHI template preview */}
        <div className="rounded-2xl border border-domain-records-border bg-domain-records-soft p-3.5 text-xs text-domain-records-text">
          <div className="flex items-center gap-1.5 font-bold">
            <Lock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Template Preview (Sample — Not Sent)</span>
          </div>
          <p className="mt-1.5 rounded-lg border border-domain-records-border/70 bg-white px-3 py-2 font-mono text-[11px] leading-relaxed text-navy-800">
            PULSEROUTE Update: Your request status changed. Sign in via your secure link to view details. For urgent help, dial 112.
          </p>
          <p className="mt-2 flex items-start gap-1.5 text-[11px] leading-snug">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              <strong>Zero-PHI Guarantee:</strong> No medical records, diagnoses, allergies, prescriptions, or sensitive health details are ever included in WhatsApp messages.
            </span>
          </p>
        </div>
      </div>
    </section>
  );
}
