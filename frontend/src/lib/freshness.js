/**
 * Pure hospital capacity data freshness helper.
 * NEVER invents timestamps and NEVER labels simulated/stale data as live or verified.
 */

export const STALE_THRESHOLD_MINS = 60;

export function formatRelativeAge(isoString, nowMs = Date.now()) {
  if (!isoString) return null;
  const parsed = Date.parse(isoString);
  if (Number.isNaN(parsed)) return null;
  const diffMs = Math.max(0, nowMs - parsed);
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

export function getHospitalFreshness(hospital, nowMs = Date.now()) {
  if (!hospital) {
    return {
      status: 'unknown',
      label: 'Status Unavailable',
      detail: 'No hospital metadata provided.',
      timestamp: null,
      tone: 'border-slate-200 bg-slate-100 text-slate-700',
    };
  }

  const rawTs = hospital.last_capacity_updated_at || hospital.updated_at || null;
  const parsedMs = rawTs ? Date.parse(rawTs) : NaN;
  const hasValidTs = !Number.isNaN(parsedMs);
  const rel = hasValidTs ? formatRelativeAge(rawTs, nowMs) : null;
  const formattedAbs = hasValidTs ? new Date(parsedMs).toLocaleString() : 'Unavailable';
  const ageMins = hasValidTs ? Math.floor(Math.max(0, nowMs - parsedMs) / 60000) : null;

  // Rule 1: Simulated data is ALWAYS labeled Simulated — never Live or Verified!
  if (hospital.is_simulated || hospital.data_source === 'simulated') {
    return {
      status: 'simulated',
      label: rel ? `Simulated · ${rel}` : 'Simulated · Time Unknown',
      detail: `Simulated demo record (not live hospital capacity). Timestamp: ${formattedAbs}`,
      timestamp: hasValidTs ? rawTs : null,
      tone: 'border-slate-300 bg-slate-100 text-slate-700',
    };
  }

  // Rule 2: Missing/invalid timestamp must say Unknown / Unavailable (never invent one)
  if (!hasValidTs) {
    return {
      status: 'unknown',
      label: 'Update Time Unavailable',
      detail: 'Source did not provide a reliable update timestamp.',
      timestamp: null,
      tone: 'border-slate-200 bg-slate-100 text-slate-700',
    };
  }

  // Rule 3: Outdated capacity warning (> 60 minutes old)
  if (ageMins > STALE_THRESHOLD_MINS) {
    return {
      status: 'stale',
      label: `Stale · ${rel}`,
      detail: `Last updated ${formattedAbs}. Do not assume live availability without confirmation.`,
      timestamp: rawTs,
      tone: 'border-domain-route-border bg-domain-route-soft text-domain-route-text',
    };
  }

  // Rule 4: Verified fresh provider feed (uses hospital teal, NOT pharmacy green)
  if (hospital.verification_status === 'verified') {
    return {
      status: 'verified',
      label: `Verified · ${rel}`,
      detail: `Verified provider updated ${formattedAbs}.`,
      timestamp: rawTs,
      tone: 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text',
    };
  }

  return {
    status: 'unverified',
    label: `Unverified · ${rel}`,
    detail: `Provider not yet verified. Last updated ${formattedAbs}.`,
    timestamp: rawTs,
    tone: 'border-domain-route-border bg-domain-route-soft text-domain-route-text',
  };
}
