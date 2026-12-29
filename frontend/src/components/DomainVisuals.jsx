import React from 'react';

const DOMAIN_CONFIG = {
  emergency: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full opacity-95" aria-hidden="true">
        <circle cx="215" cy="60" r="46" fill="none" stroke="currentColor" strokeWidth="1.5" opacity="0.24" />
        <circle cx="215" cy="60" r="30" fill="none" stroke="currentColor" strokeWidth="1.5" opacity="0.38" />
        <path
          d="M10 66 H75 L92 26 L112 96 L132 42 L148 66 H195 L210 48 L224 76 L236 66 H272"
          fill="none"
          stroke="currentColor"
          strokeWidth="3.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    ),
  },
  route: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full" aria-hidden="true">
        <path d="M24 92 C78 92 78 32 142 32 C202 32 204 82 256 44" fill="none" stroke="currentColor" strokeWidth="3.5" strokeDasharray="8 7" strokeLinecap="round" />
        <circle cx="24" cy="92" r="9" fill="currentColor" />
        <circle cx="142" cy="32" r="7" fill="var(--pr-hero-art-bg, #ffffff)" stroke="currentColor" strokeWidth="3" />
        <circle cx="256" cy="44" r="11" fill="currentColor" opacity="0.28" />
        <circle cx="256" cy="44" r="5" fill="currentColor" />
      </svg>
    ),
  },
  hospital: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full" aria-hidden="true">
        <rect x="46" y="42" width="44" height="66" rx="6" fill="currentColor" opacity="0.24" />
        <rect x="98" y="18" width="84" height="90" rx="8" fill="currentColor" opacity="0.34" />
        <rect x="190" y="50" width="46" height="58" rx="6" fill="currentColor" opacity="0.24" />
        <path d="M140 34 V56 M129 45 H151" stroke="currentColor" strokeWidth="4.5" strokeLinecap="round" />
        <rect x="114" y="68" width="16" height="12" rx="2" fill="currentColor" opacity="0.55" />
        <rect x="150" y="68" width="16" height="12" rx="2" fill="currentColor" opacity="0.55" />
        <rect x="132" y="88" width="16" height="20" rx="2" fill="currentColor" opacity="0.45" />
      </svg>
    ),
  },
  capacity: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full" aria-hidden="true">
        {[
          { x: 56, h: 48, o: 0.48 },
          { x: 96, h: 74, o: 0.68 },
          { x: 136, h: 62, o: 0.58 },
          { x: 176, h: 86, o: 0.88 },
          { x: 216, h: 52, o: 0.52 },
        ].map((b) => (
          <rect key={b.x} x={b.x} y={102 - b.h} width="26" height={b.h} rx="6" fill="currentColor" opacity={b.o} />
        ))}
        <line x1="36" y1="104" x2="256" y2="104" stroke="currentColor" strokeWidth="2" opacity="0.45" />
      </svg>
    ),
  },
  doctor: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full" aria-hidden="true">
        <rect x="44" y="22" width="108" height="80" rx="12" fill="currentColor" opacity="0.14" stroke="currentColor" strokeWidth="2" />
        <line x1="44" y1="44" x2="152" y2="44" stroke="currentColor" strokeWidth="2" opacity="0.55" />
        {[66, 98, 130].map((cx) => (
          <circle key={cx} cx={cx} cy="68" r="6" fill="currentColor" opacity="0.5" />
        ))}
        <path d="M186 30 V58 C186 78 228 78 228 58 V30" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" />
        <circle cx="207" cy="92" r="10" fill="currentColor" opacity="0.25" stroke="currentColor" strokeWidth="3" />
      </svg>
    ),
  },
  pharmacy: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full" aria-hidden="true">
        <rect x="74" y="34" width="110" height="48" rx="24" transform="rotate(-18 129 58)" fill="currentColor" opacity="0.24" stroke="currentColor" strokeWidth="2.5" />
        <line x1="120" y1="22" x2="138" y2="94" stroke="currentColor" strokeWidth="2.5" opacity="0.72" />
        <circle cx="216" cy="44" r="18" fill="currentColor" opacity="0.22" />
        <path d="M216 35 V53 M207 44 H225" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      </svg>
    ),
  },
  afford: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full" aria-hidden="true">
        <path d="M140 16 L206 38 V66 C206 90 176 104 140 110 C104 104 74 90 74 66 V38 Z" fill="currentColor" opacity="0.16" stroke="currentColor" strokeWidth="2.5" />
        <text x="140" y="72" textAnchor="middle" fill="currentColor" fontSize="38" fontWeight="800" fontFamily="sans-serif">₹</text>
      </svg>
    ),
  },
  records: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full" aria-hidden="true">
        <rect x="64" y="20" width="84" height="84" rx="10" fill="currentColor" opacity="0.18" stroke="currentColor" strokeWidth="2" />
        <rect x="80" y="38" width="52" height="6" rx="3" fill="currentColor" opacity="0.68" />
        <rect x="80" y="54" width="40" height="6" rx="3" fill="currentColor" opacity="0.48" />
        <rect x="80" y="70" width="46" height="6" rx="3" fill="currentColor" opacity="0.48" />
        <rect x="172" y="28" width="60" height="60" rx="8" fill="currentColor" opacity="0.16" stroke="currentColor" strokeWidth="2" />
        <rect x="182" y="38" width="16" height="16" rx="2" fill="currentColor" opacity="0.88" />
        <rect x="206" y="38" width="16" height="16" rx="2" fill="currentColor" opacity="0.45" />
        <rect x="182" y="62" width="16" height="16" rx="2" fill="currentColor" opacity="0.45" />
        <rect x="206" y="62" width="16" height="16" rx="2" fill="currentColor" opacity="0.88" />
      </svg>
    ),
  },
  family: {
    art: (
      <svg viewBox="0 0 280 120" className="h-full w-full" aria-hidden="true">
        <line x1="88" y1="74" x2="142" y2="38" stroke="currentColor" strokeWidth="2.5" strokeDasharray="5 5" opacity="0.55" />
        <line x1="142" y1="38" x2="198" y2="74" stroke="currentColor" strokeWidth="2.5" strokeDasharray="5 5" opacity="0.55" />
        <line x1="88" y1="74" x2="198" y2="74" stroke="currentColor" strokeWidth="2.5" strokeDasharray="5 5" opacity="0.4" />
        <circle cx="142" cy="38" r="18" fill="currentColor" opacity="0.24" stroke="currentColor" strokeWidth="2.5" />
        <circle cx="88" cy="74" r="14" fill="currentColor" opacity="0.18" stroke="currentColor" strokeWidth="2.5" />
        <circle cx="198" cy="74" r="14" fill="currentColor" opacity="0.18" stroke="currentColor" strokeWidth="2.5" />
      </svg>
    ),
  },
};

export function DomainHero({ domain = 'hospital', badge, title, subtitle, actions, className = '' }) {
  const safeDomain = DOMAIN_CONFIG[domain] ? domain : 'hospital';
  const cfg = DOMAIN_CONFIG[safeDomain];
  return (
    <section
      className={`pr-hero pr-hero-${safeDomain} relative overflow-hidden rounded-3xl border px-6 py-6 shadow-soft sm:px-8 sm:py-7 ${className}`}
    >
      <div className="relative z-10 flex flex-wrap items-center justify-between gap-5">
        <div className="max-w-2xl space-y-2">
          {badge && (
            <span className="pr-hero-pill inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-bold uppercase tracking-wide">
              {badge}
            </span>
          )}
          <h1 className="pr-hero-title font-display text-2xl font-extrabold tracking-tight sm:text-3xl">{title}</h1>
          {subtitle && <p className="pr-hero-sub text-sm leading-relaxed">{subtitle}</p>}
          {actions && <div className="flex flex-wrap gap-2 pt-2">{actions}</div>}
        </div>
        <div className="pr-hero-art hidden h-24 w-60 shrink-0 md:block">{cfg.art}</div>
      </div>
    </section>
  );
}

/** Minimal SVG occupancy ring visual for hospital capacity / admin overview. */
export function OccupancyRing({ label, used = 0, total = 1, colorClass = 'text-violet-600' }) {
  const safeTotal = Math.max(1, Number(total) || 1);
  const pct = Math.min(100, Math.max(0, Math.round((Number(used) / safeTotal) * 100)));
  const r = 24;
  const c = 2 * Math.PI * r;
  const offset = c - (pct / 100) * c;
  return (
    <div className="flex items-center gap-3">
      <svg viewBox="0 0 60 60" className={`h-14 w-14 shrink-0 ${colorClass}`} aria-hidden="true">
        <circle cx="30" cy="30" r={r} fill="none" stroke="currentColor" strokeOpacity="0.16" strokeWidth="6" />
        <circle
          cx="30"
          cy="30"
          r={r}
          fill="none"
          stroke="currentColor"
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={offset}
          transform="rotate(-90 30 30)"
        />
        <text x="30" y="34" textAnchor="middle" fill="currentColor" fontSize="11" fontWeight="800">
          {pct}%
        </text>
      </svg>
      <div>
        <div className="text-[11px] font-bold uppercase tracking-wide text-slate-500">{label}</div>
        <div className="font-display text-lg font-extrabold text-navy-800">
          {used}<span className="text-xs font-medium text-slate-400">/{total}</span>
        </div>
      </div>
    </div>
  );
}
