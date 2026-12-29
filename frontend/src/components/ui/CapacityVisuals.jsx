import React from 'react';
import { getDomainStyle } from './domainStyles';

function toSafeRatio(value, total) {
  const numTotal = Number(total);
  const numVal = Number(value);
  if (!Number.isFinite(numTotal) || numTotal <= 0 || !Number.isFinite(numVal)) {
    return { valid: false, safeVal: 0, safeTotal: 0, pct: 0 };
  }
  const safeVal = Math.max(0, Math.min(numTotal, numVal));
  const pct = Math.round((safeVal / numTotal) * 100);
  return { valid: true, safeVal, safeTotal: numTotal, pct };
}

/**
 * Compact inline SVG ring gauge showing supplied availability/occupancy ratio.
 * Never invents values; displays "N/A" cleanly when total is 0 or missing.
 */
export function OccupancyRing({
  value,
  total,
  label,
  sublabel,
  domain = 'capacity',
  size = 64,
  strokeWidth = 6,
  ariaLabel,
  className = '',
}) {
  const ds = getDomainStyle(domain);
  const { valid, safeVal, safeTotal, pct } = toSafeRatio(value, total);
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (pct / 100) * circumference;

  const computedAria =
    ariaLabel ||
    (valid
      ? `${label}: ${safeVal} of ${safeTotal} (${pct}%)`
      : `${label}: unavailable`);

  return (
    <div className={`flex items-center gap-3.5 ${className}`}>
      <div
        role="img"
        aria-label={computedAria}
        className="relative shrink-0"
        style={{ width: size, height: size }}
      >
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="#E2E8F0"
            strokeWidth={strokeWidth}
          />
          {valid && (
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={ds.hex}
              strokeWidth={strokeWidth}
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              transform={`rotate(-90 ${size / 2} ${size / 2})`}
              className="transition-all duration-300 motion-reduce:transition-none"
            />
          )}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <span className={`font-display text-xs font-extrabold tabular-nums ${ds.text}`}>
            {valid ? `${pct}%` : 'N/A'}
          </span>
        </div>
      </div>

      <div className="min-w-0">
        <div className="text-xs font-bold text-navy-800">{label}</div>
        <div className={`mt-0.5 text-sm font-extrabold tabular-nums ${ds.text}`}>
          {valid ? `${safeVal} / ${safeTotal}` : 'Unavailable'}
        </div>
        {sublabel && <div className="text-[11px] text-slate-600">{sublabel}</div>}
      </div>
    </div>
  );
}

/**
 * Accessible horizontal capacity meter accepting supplied numerator and denominator.
 */
export function CapacityBar({
  value,
  total,
  label,
  domain = 'capacity',
  showPercent = true,
  showCounts = true,
  height = 'md', // 'sm' | 'md'
  ariaLabel,
  className = '',
}) {
  const ds = getDomainStyle(domain);
  const { valid, safeVal, safeTotal, pct } = toSafeRatio(value, total);
  const barHeight = height === 'sm' ? 'h-1.5' : 'h-2';

  const computedAria =
    ariaLabel ||
    (valid
      ? `${label || 'Capacity'}: ${safeVal} of ${safeTotal} (${pct}%)`
      : `${label || 'Capacity'}: unavailable`);

  return (
    <div className={className}>
      {(label || showCounts || showPercent) && (
        <div className="mb-1 flex items-center justify-between gap-2 text-[11px]">
          {label ? <span className="font-semibold text-slate-700">{label}</span> : <span />}
          <span className="font-bold tabular-nums text-navy-800">
            {valid ? (
              <>
                {showCounts && `${safeVal}/${safeTotal}`}
                {showCounts && showPercent && ' · '}
                {showPercent && <span className={ds.text}>{pct}%</span>}
              </>
            ) : (
              <span className="text-slate-500">N/A</span>
            )}
          </span>
        </div>
      )}

      <div
        role="progressbar"
        aria-valuenow={valid ? safeVal : 0}
        aria-valuemin={0}
        aria-valuemax={valid ? safeTotal : 100}
        aria-label={computedAria}
        className={`${barHeight} w-full overflow-hidden rounded-full ${ds.trackBg}`}
      >
        <div
          className={`h-full rounded-full transition-all duration-300 motion-reduce:transition-none ${ds.solidBg}`}
          style={{ width: `${valid ? pct : 0}%` }}
        />
      </div>
    </div>
  );
}

/**
 * Compact multi-metric bed/ICU/ER strip using supplied counts only.
 */
export function SegmentedBedStrip({
  beds = 0,
  bedsTotal = 0,
  icu = 0,
  icuTotal = 0,
  er = 0,
  erTotal = 0,
  doctors = null,
  label = 'Reported facility capacity',
  className = '',
}) {
  const showDoctors = doctors !== null && doctors !== undefined;
  const segments = [
    { name: 'Beds', value: beds, total: bedsTotal, domain: 'capacity' },
    { name: 'ICU', value: icu, total: icuTotal, domain: 'hospital' },
    { name: 'ER', value: er, total: erTotal, domain: 'emergency' },
  ];

  return (
    <div
      role="group"
      aria-label={label}
      className={`grid gap-2.5 rounded-xl border border-slate-200/80 bg-slate-50/80 p-3 ${
        showDoctors ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-3'
      } ${className}`}
    >
      {segments.map((seg) => {
        const ds = getDomainStyle(seg.domain);
        const { valid, safeVal, safeTotal, pct } = toSafeRatio(seg.value, seg.total);
        return (
          <div key={seg.name} className="min-w-0">
            <div className="flex items-center justify-between gap-1 text-[11px]">
              <span className="font-semibold text-slate-600">{seg.name}</span>
              <span className={`font-bold tabular-nums ${ds.text}`}>
                {valid ? `${safeVal}` : Number.isFinite(Number(seg.value)) ? seg.value : 'N/A'}
              </span>
            </div>
            <div
              role="progressbar"
              aria-valuenow={valid ? safeVal : 0}
              aria-valuemin={0}
              aria-valuemax={valid ? safeTotal : 100}
              aria-label={
                valid
                  ? `${seg.name}: ${safeVal} of ${safeTotal} (${pct}%)`
                  : `${seg.name}: ${Number.isFinite(Number(seg.value)) ? seg.value : 'unavailable'}`
              }
              className={`mt-1 h-1.5 w-full overflow-hidden rounded-full ${ds.trackBg}`}
            >
              <div
                className={`h-full rounded-full transition-all duration-300 motion-reduce:transition-none ${ds.solidBg}`}
                style={{ width: `${valid ? pct : 0}%` }}
              />
            </div>
          </div>
        );
      })}

      {showDoctors && (
        <div className="flex flex-col justify-center rounded-lg border border-domain-doctor-border bg-domain-doctor-soft/70 px-2.5 py-1 text-center">
          <span className="text-[11px] font-semibold text-slate-700">Doctors</span>
          <span className="font-display text-sm font-extrabold tabular-nums text-domain-doctor-text">
            {doctors}
          </span>
        </div>
      )}
    </div>
  );
}

/**
 * Accessible horizontal factor score bar (e.g. matching breakdown factors).
 */
export function ScoreBar({
  label,
  value = 0,
  max = 100,
  domain = 'hospital',
  className = '',
}) {
  const ds = getDomainStyle(domain);
  const { valid, safeVal, safeTotal, pct } = toSafeRatio(value, max);

  return (
    <div className={className}>
      <div className="mb-1 flex items-center justify-between gap-2 text-[11px]">
        <span className="font-medium text-slate-700">{label}</span>
        <span className={`font-bold tabular-nums ${ds.text}`}>
          {valid ? `${safeVal}/${safeTotal}` : 'N/A'}
        </span>
      </div>
      <div
        role="progressbar"
        aria-valuenow={valid ? safeVal : 0}
        aria-valuemin={0}
        aria-valuemax={valid ? safeTotal : 100}
        aria-label={`${label} score: ${valid ? `${safeVal} out of ${safeTotal}` : 'unavailable'}`}
        className={`h-1.5 w-full overflow-hidden rounded-full ${ds.trackBg}`}
      >
        <div
          className={`h-full rounded-full transition-all duration-300 motion-reduce:transition-none ${ds.solidBg}`}
          style={{ width: `${valid ? pct : 0}%` }}
        />
      </div>
    </div>
  );
}
