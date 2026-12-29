import React from 'react';
import { getDomainStyle } from './domainStyles';

/**
 * Domain-accented KPI metric card with tabular numerals and optional accessible progress bar.
 */
export default function MetricCard({
  domain = 'hospital',
  label,
  value,
  sub,
  icon: Icon,
  progress,
  accent = 'top', // 'top' | 'left' | 'none'
  className = '',
}) {
  const ds = getDomainStyle(domain);
  const accentClass =
    accent === 'top' ? ds.borderTop : accent === 'left' ? ds.borderLeft : '';

  const hasProgress = progress && typeof progress.max === 'number' && progress.max > 0;
  const rawCurrent = hasProgress ? Number(progress.current) || 0 : 0;
  const clampedPct = hasProgress
    ? Math.max(0, Math.min(100, Math.round((rawCurrent / progress.max) * 100)))
    : 0;

  return (
    <div
      className={`rounded-2xl border border-slate-200/90 bg-white p-4 shadow-card sm:p-5 ${accentClass} ${className}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-600">
            {label}
          </div>
          <div className={`mt-1.5 font-display text-2xl font-extrabold tabular-nums sm:text-3xl ${ds.text}`}>
            {value}
          </div>
          {sub && (
            <div className="mt-1 text-xs text-slate-600">{sub}</div>
          )}
        </div>

        {Icon && (
          <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${ds.softIcon}`}>
            <Icon className="h-4 w-4" aria-hidden="true" />
          </div>
        )}
      </div>

      {hasProgress && (
        <div className="mt-3">
          <div
            role="progressbar"
            aria-valuenow={Math.max(0, Math.min(progress.max, rawCurrent))}
            aria-valuemin={0}
            aria-valuemax={progress.max}
            aria-label={progress.label || `${label}: ${rawCurrent} of ${progress.max} (${clampedPct}%)`}
            className={`h-2 w-full overflow-hidden rounded-full ${ds.trackBg}`}
          >
            <div
              className={`h-full rounded-full transition-all duration-300 motion-reduce:transition-none ${ds.solidBg}`}
              style={{ width: `${clampedPct}%` }}
            />
          </div>
          <div className="mt-1 flex items-center justify-between text-[11px] font-medium text-slate-600 tabular-nums">
            <span>{progress.caption || `${rawCurrent} / ${progress.max}`}</span>
            <span>{clampedPct}%</span>
          </div>
        </div>
      )}
    </div>
  );
}
