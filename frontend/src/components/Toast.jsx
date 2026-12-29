import React from 'react';
import { CheckCircle2, Info, AlertTriangle, X, XCircle } from 'lucide-react';
import { useApp } from '../context/AppContext';

export default function Toast() {
  const { toast, dismissToast } = useApp();
  if (!toast) return null;

  const styles = {
    success: {
      box: 'border-domain-hospital-border border-l-4 border-l-domain-hospital bg-white',
      icon: <CheckCircle2 className="h-5 w-5 text-domain-hospital" aria-hidden="true" />,
    },
    warning: {
      box: 'border-domain-route-border border-l-4 border-l-domain-route bg-white',
      icon: <AlertTriangle className="h-5 w-5 text-domain-route" aria-hidden="true" />,
    },
    error: {
      box: 'border-domain-emergency-border border-l-4 border-l-domain-emergency bg-white',
      icon: <XCircle className="h-5 w-5 text-domain-emergency" aria-hidden="true" />,
    },
    info: {
      box: 'border-domain-records-border border-l-4 border-l-domain-records bg-white',
      icon: <Info className="h-5 w-5 text-domain-records" aria-hidden="true" />,
    },
  };
  const active = styles[toast.tone] || styles.info;

  const isUrgent = toast.tone === 'error' || toast.tone === 'warning';

  return (
    <div
      className="pointer-events-none fixed left-3 right-3 top-[max(4.5rem,calc(env(safe-area-inset-top)+4rem))] z-[1100] mx-auto max-w-sm animate-fade-up sm:bottom-5 sm:left-5 sm:right-auto sm:top-auto sm:mx-0 sm:w-full sm:max-w-sm"
      role={isUrgent ? 'alert' : 'status'}
      aria-live={isUrgent ? 'assertive' : 'polite'}
      aria-atomic="true"
    >
      <div className={`pointer-events-auto flex items-start gap-3 rounded-2xl border p-3 shadow-card-hover sm:p-4 ${active.box}`}>
        <div className="mt-0.5 shrink-0">{active.icon}</div>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-navy-800">{toast.title}</p>
          {toast.message && <p className="mt-0.5 text-xs text-slate-600">{toast.message}</p>}
        </div>
        <button
          type="button"
          onClick={dismissToast}
          aria-label="Dismiss notification"
          className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-navy-800"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
