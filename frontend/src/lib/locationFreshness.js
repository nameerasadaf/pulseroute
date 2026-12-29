/**
 * Compute simulated GPS location freshness from an ISO timestamp.
 * Honest labeling: measures last simulated demo update only — NOT live satellite tracking.
 */
export const STALE_LOCATION_SECONDS = 120; // >2 minutes without an update = stale

export function getLocationFreshness(updatedAt, nowMs = Date.now()) {
  if (!updatedAt) {
    return { status: 'stale', isStale: true, ageSeconds: null, label: 'Stale location · No update yet' };
  }
  const ts = Date.parse(updatedAt);
  if (Number.isNaN(ts)) {
    return { status: 'stale', isStale: true, ageSeconds: null, label: 'Stale location · Unknown time' };
  }
  const ageSeconds = Math.max(0, Math.floor((nowMs - ts) / 1000));
  const fmtAge =
    ageSeconds < 60
      ? `${ageSeconds}s ago`
      : ageSeconds < 3600
      ? `${Math.floor(ageSeconds / 60)}m ago`
      : ageSeconds < 86400
      ? `${Math.floor(ageSeconds / 3600)}h ago`
      : `${Math.floor(ageSeconds / 86400)}d ago`;

  if (ageSeconds > STALE_LOCATION_SECONDS) {
    return {
      status: 'stale',
      isStale: true,
      ageSeconds,
      label: `Stale sim location · ${fmtAge}`,
    };
  }
  if (ageSeconds > 30) {
    return {
      status: 'aging',
      isStale: false,
      ageSeconds,
      label: `Sim GPS updated ${fmtAge}`,
    };
  }
  return {
    status: 'fresh',
    isStale: false,
    ageSeconds,
    label: ageSeconds < 5 ? 'Sim GPS updated just now' : `Sim GPS updated ${fmtAge}`,
  };
}
