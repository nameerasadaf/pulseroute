import React from 'react';

export default function PulseRouteLogo({ size = 'md', dark = false, showTagline = false }) {
  const iconSize = size === 'sm' ? 32 : size === 'lg' ? 46 : 38;
  const textClass = size === 'sm' ? 'text-base' : size === 'lg' ? 'text-2xl' : 'text-lg';

  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <svg
        width={iconSize}
        height={iconSize}
        viewBox="0 0 48 48"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="prBgGrad" x1="4" y1="4" x2="44" y2="44" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={dark ? '#0F4C81' : '#0B1F3A'} />
            <stop offset="100%" stopColor="#0D9488" />
          </linearGradient>
        </defs>
        <rect width="48" height="48" rx="13" fill="url(#prBgGrad)" />
        {/* Subtle route location pin contour */}
        <path
          d="M24 9C16.82 9 11 14.82 11 22C11 30.25 21.1 38.22 23.13 39.72C23.65 40.1 24.35 40.1 24.87 39.72C26.9 38.22 37 30.25 37 22C37 14.82 31.18 9 24 9Z"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2"
        />
        {/* Crisp ECG Pulse cutting across the route pin */}
        <path
          d="M9 23.5H16L19.2 16L23.5 31L27.2 19L29.8 23.5H39"
          stroke="#FFFFFF"
          strokeWidth="2.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        {/* Route destination dot */}
        <circle cx="38.5" cy="14" r="3" fill="#5EEAD4" />
      </svg>
      <div className="leading-none">
        <div className={`font-display font-extrabold tracking-tight ${textClass} ${dark ? 'text-white' : 'text-navy-800'}`}>
          PULSE<span className={dark ? 'text-teal-300' : 'text-tealcare'}>ROUTE</span>
        </div>
        {showTagline && (
          <div className={`mt-1 text-[11px] font-medium tracking-wider uppercase ${dark ? 'text-slate-300' : 'text-slate-500'}`}>
            Right Care. Right Hospital. Right Time.
          </div>
        )}
      </div>
    </div>
  );
}
