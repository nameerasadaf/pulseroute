import React from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Lock, PhoneCall, ShieldCheck } from 'lucide-react';
import { getDomainStyle } from './domainStyles';

/**
 * Domain-branded authentication gate for protected pages and tabs.
 * Never renders placeholder links; defaults cleanly to `/login` and optional `tel:112`.
 */
export default function AuthGateCard({
  domain = 'hospital',
  icon: Icon = Lock,
  eyebrow = 'Protected Access',
  title,
  description,
  features = [],
  ctaLabel = 'Sign In / Register',
  ctaTo = '/login',
  secondaryAction,
  showEmergencyCta = false,
  privacyNote,
  className = '',
}) {
  const ds = getDomainStyle(domain);
  const hasFeatures = features.length > 0;

  return (
    <section
      className={`overflow-hidden rounded-3xl border bg-white shadow-card ${ds.border} ${
        hasFeatures ? 'mx-auto max-w-4xl' : 'mx-auto max-w-xl'
      } ${className}`}
    >
      <div className={hasFeatures ? 'grid md:grid-cols-12' : ''}>
        <div
          className={`p-6 sm:p-8 ${hasFeatures ? `md:col-span-7 ${ds.heroSurface}` : `text-center ${ds.heroSurface}`}`}
        >
          <div
            className={`inline-flex h-12 w-12 items-center justify-center rounded-2xl shadow-soft ${ds.iconTile} ${
              hasFeatures ? '' : 'mx-auto'
            }`}
          >
            <Icon className="h-6 w-6" aria-hidden="true" />
          </div>

          <div className={`mt-4 ${hasFeatures ? '' : 'flex justify-center'}`}>
            <span className={ds.badge}>{eyebrow}</span>
          </div>

          <h1 className="mt-3 font-display text-2xl font-bold text-navy-800">
            {title}
          </h1>

          {description && (
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              {description}
            </p>
          )}

          {hasFeatures && (
            <ul className="mt-5 space-y-2.5 text-xs text-slate-700 sm:text-sm">
              {features.map((feat, idx) => {
                const text = typeof feat === 'string' ? feat : feat.text;
                const FeatIcon = (typeof feat === 'object' && feat.icon) || CheckCircle2;
                return (
                  <li key={text || idx} className="flex items-start gap-2.5">
                    <FeatIcon className={`mt-0.5 h-4 w-4 shrink-0 ${ds.accentText}`} aria-hidden="true" />
                    <span>{text}</span>
                  </li>
                );
              })}
            </ul>
          )}

          {!hasFeatures && (
            <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
              {ctaTo && (
                <Link to={ctaTo} className={`${ds.btnPrimary} text-sm`}>
                  {ctaLabel}
                </Link>
              )}
              {secondaryAction?.label && secondaryAction.to && (
                <Link to={secondaryAction.to} className="btn-secondary text-sm">
                  {secondaryAction.label}
                </Link>
              )}
              {secondaryAction?.label && !secondaryAction.to && typeof secondaryAction.onClick === 'function' && (
                <button type="button" onClick={secondaryAction.onClick} className="btn-secondary text-sm">
                  {secondaryAction.label}
                </button>
              )}
              {showEmergencyCta && (
                <a
                  href="tel:112"
                  aria-label="Call India official emergency helpline 112"
                  className="btn-emergency text-sm"
                >
                  <PhoneCall className="h-4 w-4" aria-hidden="true" />
                  <span>Call 112 Now</span>
                </a>
              )}
            </div>
          )}
        </div>

        {hasFeatures && (
          <div className="flex flex-col justify-center border-t border-slate-100 bg-white p-6 sm:p-8 md:col-span-5 md:border-l md:border-t-0">
            <div className="space-y-3">
              {ctaTo && (
                <Link to={ctaTo} className={`${ds.btnPrimary} w-full text-sm`}>
                  {ctaLabel}
                </Link>
              )}

              {secondaryAction?.label && secondaryAction.to && (
                <Link to={secondaryAction.to} className="btn-secondary w-full text-sm">
                  {secondaryAction.label}
                </Link>
              )}

              {secondaryAction?.label && !secondaryAction.to && typeof secondaryAction.onClick === 'function' && (
                <button type="button" onClick={secondaryAction.onClick} className="btn-secondary w-full text-sm">
                  {secondaryAction.label}
                </button>
              )}

              {showEmergencyCta && (
                <a
                  href="tel:112"
                  aria-label="Call India official emergency helpline 112"
                  className="btn-emergency w-full text-sm"
                >
                  <PhoneCall className="h-4 w-4" aria-hidden="true" />
                  <span>Call 112 Now</span>
                </a>
              )}
            </div>

            {privacyNote && (
              <div className="mt-5 flex items-start gap-2 rounded-xl border border-domain-records-border bg-domain-records-soft p-3 text-[11px] leading-relaxed text-domain-records-text">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{privacyNote}</span>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
