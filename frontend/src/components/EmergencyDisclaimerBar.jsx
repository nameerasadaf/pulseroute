import React from 'react';
import { PhoneCall, Info, ShieldAlert } from 'lucide-react';
import { useApp } from '../context/AppContext';

export default function EmergencyDisclaimerBar({ compact = false }) {
  const { store } = useApp();
  const isPostgres = store?.meta?.storage_backend === 'postgres';
  const isPublicReadOnly = store?.meta?.public_demo_mode === true;
  return (
    <div className="border-b border-domain-emergency-border bg-domain-emergency-soft text-navy-800">
      <div
        className={`mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 sm:px-6 ${
          compact ? 'py-1.5 text-xs' : 'py-2 text-xs sm:text-sm'
        }`}
      >
        <div className="flex flex-wrap items-center gap-2 text-domain-emergency-text">
          <ShieldAlert className="h-4 w-4 shrink-0 text-domain-emergency" aria-hidden="true" />
          <span className="font-bold sm:hidden">Emergency? Call 112 first.</span>
          <span className="hidden font-bold sm:inline">Life-threatening emergency?</span>
          <span className="hidden md:inline">
            Do not delay care completing forms. Call India&apos;s official helpline
          </span>
          <a
            href="tel:112"
            aria-label="Call India official emergency helpline 112"
            className="inline-flex min-h-[36px] items-center gap-1.5 rounded-full bg-domain-emergency px-3.5 py-1 text-xs font-bold text-white shadow-sm transition hover:bg-domain-emergency-text sm:min-h-[30px] sm:px-3 sm:py-0.5"
          >
            <PhoneCall className="h-3.5 w-3.5" aria-hidden="true" />
            112
          </a>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] font-medium text-slate-700">
          <Info className="h-3.5 w-3.5 shrink-0 text-domain-doctor-text" aria-hidden="true" />
          <span>
            {isPostgres
              ? 'External SMS, WhatsApp, video & live HMIS integrations are not connected yet.'
              : isPublicReadOnly
              ? 'Public Read-Only Showcase · Synthetic data only — do not enter real personal or medical details.'
              : 'Prototype Mode: Hospital capacity, routing & ambulance statuses are simulated.'}
          </span>
        </div>
      </div>
    </div>
  );
}
