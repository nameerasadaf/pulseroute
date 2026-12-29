import React from 'react';
import { CheckCircle2, Clock, FileCheck2, HelpCircle, PhoneCall, XCircle } from 'lucide-react';
import { classifyRequestStatus } from '../lib/requestStatus';

/**
 * Displays the ACTUAL backend status of an emergency request persistently.
 * NEVER invents acceptance, rejection, or ambulance dispatch.
 */
export default function RequestStatusBanner({ request, className = '' }) {
  if (!request) return null;

  const kind = classifyRequestStatus(request.status);

  let config = {
    label: 'SUBMITTED',
    desc: 'Request recorded. Please confirm hospital selection.',
    classes: 'border-domain-records-border bg-domain-records-soft text-domain-records-text',
    icon: FileCheck2,
  };

  if (kind === 'pending') {
    config = {
      label: 'PENDING HOSPITAL CONFIRMATION (NOT YET ACCEPTED)',
      desc: 'Sent to hospital portal. Do not assume a bed is held until explicitly accepted. Call 112 if symptoms worsen.',
      classes: 'border-domain-route-border bg-domain-route-soft text-domain-route-text',
      icon: Clock,
    };
  } else if (kind === 'rejected') {
    config = {
      label: 'REJECTED / UNABLE TO ACCEPT',
      desc: request.hospital_response_reason || 'Please choose another suitable hospital or call 112.',
      classes: 'border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text',
      icon: XCircle,
    };
  } else if (kind === 'accepted') {
    config = {
      label: 'ACCEPTED / CONFIRMED BY HOSPITAL',
      desc: request.hospital_response_reason || 'Confirmed in the Hospital Portal backend response.',
      classes: 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text',
      icon: CheckCircle2,
    };
  } else if (kind === 'unknown') {
    config = {
      label: 'STATUS UNCONFIRMED (NOT YET ACCEPTED)',
      desc: `Reported status: "${request.status}". Do not assume acceptance or dispatch until confirmed. Call 112 if symptoms worsen.`,
      classes: 'border-slate-300 bg-slate-100 text-slate-700',
      icon: HelpCircle,
    };
  }

  const Icon = config.icon;

  return (
    <div
      role="status"
      aria-live="polite"
      className={`rounded-2xl border p-4 ${config.classes} ${className}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5 text-xs leading-relaxed">
          <Icon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div>
            <div className="font-bold tracking-wide">
              {request.id && <span className="mr-2 font-mono">{request.id}</span>}
              {config.label}
            </div>
            {request.selected_hospital_name && (
              <div className="mt-0.5 font-semibold">
                Target Facility: {request.selected_hospital_name}
                {request.is_simulated && !/simulated/i.test(request.selected_hospital_name) && ' (Simulated)'}
              </div>
            )}
            <p className="mt-0.5">{config.desc}</p>
          </div>
        </div>
        <a
          href="tel:112"
          className="inline-flex min-h-[38px] shrink-0 items-center gap-1.5 rounded-xl bg-domain-emergency px-3 py-1.5 text-xs font-bold text-white transition hover:bg-domain-emergency-text"
        >
          <PhoneCall className="h-3.5 w-3.5" aria-hidden="true" />
          Call 112
        </a>
      </div>
    </div>
  );
}
