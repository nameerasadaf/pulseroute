import React from 'react';
import {
  CheckCircle2,
  Clock,
  AlertTriangle,
  XCircle,
  FlaskConical,
  HelpCircle,
  ShieldCheck,
  ShieldAlert,
} from 'lucide-react';
import { getHospitalFreshness } from '../lib/freshness';

/**
 * Shared semantic status badges (Phase 1.3C-2).
 *
 * Colour semantics:
 * - SIMULATED / UNKNOWN: neutral slate (never medical-record blue)
 * - VERIFIED / CONFIRMED / ACCEPTED: hospital teal (never pharmacy green)
 * - PENDING / STALE / UNVERIFIED / NOT DISPATCHED: route amber
 * - REJECTED / DECLINED / UNABLE: emergency coral
 */

export function SimulatedBadge({ label = 'Simulated Demo Data', className = '' }) {
  return (
    <span className={`badge border border-slate-300 bg-slate-100 text-slate-700 ${className}`}>
      <FlaskConical className="h-3 w-3 shrink-0" aria-hidden="true" />
      {label}
    </span>
  );
}

export function VerifiedBadge({ label = 'Verified', className = '' }) {
  return (
    <span className={`badge border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text ${className}`}>
      <ShieldCheck className="h-3 w-3 shrink-0" aria-hidden="true" />
      {label}
    </span>
  );
}

export function NotDispatchedBadge({ label = 'NOT DISPATCHED', className = '' }) {
  return (
    <span className={`badge border border-domain-route-border bg-domain-route-soft text-domain-route-text ${className}`}>
      <ShieldAlert className="h-3 w-3 shrink-0" aria-hidden="true" />
      {label}
    </span>
  );
}

export function FreshnessBadge({ hospital, className = '' }) {
  const info = getHospitalFreshness(hospital);
  const Icon =
    info.status === 'simulated'
      ? FlaskConical
      : info.status === 'verified'
      ? ShieldCheck
      : info.status === 'stale'
      ? AlertTriangle
      : info.status === 'unknown'
      ? HelpCircle
      : Clock;

  return (
    <span className={`badge border ${info.tone} ${className}`} title={info.detail}>
      <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
      {info.label}
    </span>
  );
}

export function AcceptanceBadge({ status = 'Pending Confirmation', className = '' }) {
  const s = String(status || '').toLowerCase();
  if (s.includes('accepted') || s.includes('confirmed')) {
    return (
      <span className={`badge border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text ${className}`}>
        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        {status}
      </span>
    );
  }
  if (s.includes('reject') || s.includes('declined') || s.includes('unable')) {
    return (
      <span className={`badge border border-domain-emergency-border bg-domain-emergency-soft text-domain-emergency-text ${className}`}>
        <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        {status}
      </span>
    );
  }
  if (s.includes('not dispatched')) {
    return <NotDispatchedBadge label={status} className={className} />;
  }
  return (
    <span className={`badge border border-domain-route-border bg-domain-route-soft text-domain-route-text ${className}`}>
      <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      {status}
    </span>
  );
}

export function TierBadge({ tier = '', className = '' }) {
  if (tier.includes('High')) {
    return (
      <span className={`badge border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text ${className}`}>
        {tier}
      </span>
    );
  }
  if (tier.includes('Moderate')) {
    return (
      <span className={`badge border border-domain-doctor-border bg-domain-doctor-soft text-domain-doctor-text ${className}`}>
        {tier}
      </span>
    );
  }
  return (
    <span className={`badge border border-domain-route-border bg-domain-route-soft text-domain-route-text ${className}`}>
      <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
      {tier}
    </span>
  );
}
