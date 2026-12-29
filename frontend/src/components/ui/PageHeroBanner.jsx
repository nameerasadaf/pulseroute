import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { getDomainStyle } from './domainStyles';

/**
 * Reusable domain-tinted page hero banner providing distinct module identity
 * while preserving consistent PULSEROUTE typography, radii, and elevation.
 */
export default function PageHeroBanner({
  domain = 'hospital',
  eyebrow,
  title,
  subtitle,
  icon: Icon,
  badges,
  actions,
  metrics = [],
  backLink,
  headingLevel = 'h1',
  className = '',
}) {
  const ds = getDomainStyle(domain);
  const Heading = headingLevel === 'h2' ? 'h2' : 'h1';

  const metricsGridCols =
    metrics.length === 1
      ? 'grid-cols-1'
      : metrics.length === 2
      ? 'grid-cols-1 sm:grid-cols-2'
      : metrics.length === 3
      ? 'grid-cols-1 sm:grid-cols-3'
      : 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4';

  return (
    <section
      className={`min-w-0 overflow-hidden rounded-3xl border shadow-card ${ds.border} ${ds.heroSurface} p-4 sm:p-6 lg:p-7 ${className}`}
    >
      {backLink?.to && backLink?.label && (
        <Link
          to={backLink.to}
          className={`mb-3 inline-flex min-h-[36px] items-center gap-1.5 text-xs font-semibold hover:underline ${ds.text}`}
        >
          <ArrowLeft className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{backLink.label}</span>
        </Link>
      )}

      {/* Desktop: content + right actions. Mobile (<1024px): clean vertical stack so heading gets 100% width. */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between lg:gap-6">
        <div className="min-w-0 flex-1">
          {/* Mobile row 1: icon + domain identity. Row 2 (wraps naturally): secondary badges such as SIMULATED. */}
          <div className="flex flex-col gap-2.5 sm:flex-row sm:items-start sm:gap-4">
            <div className="flex items-center gap-3 sm:block">
              {Icon && (
                <div
                  className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl shadow-soft sm:h-12 sm:w-12 ${ds.iconTile}`}
                >
                  <Icon className="h-5 w-5 sm:h-6 sm:w-6" aria-hidden="true" />
                </div>
              )}
              {eyebrow && (
                <span className={`${ds.badge} sm:hidden`}>
                  {eyebrow}
                </span>
              )}
            </div>

            <div className="min-w-0 flex-1">
              {(eyebrow || badges) && (
                <div className="flex flex-wrap items-center gap-2">
                  {eyebrow && (
                    <span className={`${ds.badge} hidden sm:inline-flex`}>
                      {eyebrow}
                    </span>
                  )}
                  {badges}
                </div>
              )}

              <Heading className="mt-2 break-words font-display text-xl font-bold leading-snug tracking-tight text-navy-800 sm:text-2xl lg:text-3xl">
                {title}
              </Heading>

              {subtitle && (
                <p className="mt-1.5 max-w-3xl break-words text-sm leading-relaxed text-slate-600">
                  {subtitle}
                </p>
              )}
            </div>
          </div>
        </div>

        {actions && (
          <div className="flex w-full shrink-0 flex-col gap-2 sm:w-auto sm:flex-row sm:flex-wrap lg:justify-end [&>*]:w-full sm:[&>*]:w-auto">
            {actions}
          </div>
        )}
      </div>

      {metrics.length > 0 && (
        <div
          className={`mt-5 grid gap-3 border-t pt-4 ${ds.border} ${metricsGridCols}`}
        >
          {metrics.map((m) => {
            const ms = getDomainStyle(m.domain || domain);
            const MetricIcon = m.icon;
            return (
              <div
                key={m.label}
                className={`min-w-0 rounded-2xl border bg-white/95 px-4 py-3 shadow-soft ${ms.border}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                    {m.label}
                  </span>
                  {MetricIcon && (
                    <MetricIcon className={`h-3.5 w-3.5 shrink-0 ${ms.accentText}`} aria-hidden="true" />
                  )}
                </div>
                <div className="mt-1 flex items-baseline justify-between gap-2 sm:block">
                  <div className={`font-display text-2xl font-extrabold leading-tight tabular-nums ${ms.text}`}>
                    {m.value}
                  </div>
                  {m.sub && (
                    <div className="text-[11px] font-medium text-slate-600 sm:mt-0.5">{m.sub}</div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
