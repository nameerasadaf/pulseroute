import React from 'react';

/**
 * Custom lightweight medical-tech SVG illustrations (dev-only preview).
 * Zero external URLs, zero new packages, exact PULSEROUTE domain palette.
 */

export function EmergencyPulseIllustration({ className = 'h-32 w-full max-w-[220px]' }) {
  return (
    <svg viewBox="0 0 220 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="204" height="124" rx="22" fill="#FDF2F1" stroke="#F2C2BE" strokeWidth="1.5" />
      <circle cx="110" cy="70" r="46" fill="#FBE3E1" />
      <circle cx="110" cy="70" r="32" fill="#FFFFFF" stroke="#C9433A" strokeWidth="2.5" />
      <path d="M52 70H86L96 48L108 92L120 56L129 70H168" stroke="#C9433A" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="168" cy="70" r="5" fill="#A8322A" />
      <rect x="148" y="20" width="48" height="22" rx="11" fill="#A8322A" />
      <text x="172" y="35" textAnchor="middle" fill="#FFFFFF" fontSize="11" fontWeight="800" fontFamily="Plus Jakarta Sans, sans-serif">112</text>
      <circle cx="42" cy="34" r="6" fill="#E3958F" opacity="0.7" />
      <circle cx="38" cy="108" r="4" fill="#C9433A" opacity="0.5" />
    </svg>
  );
}

export function PathCorridorIllustration({ className = 'h-32 w-full max-w-[240px]' }) {
  return (
    <svg viewBox="0 0 240 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="224" height="124" rx="22" fill="#FEF7EC" stroke="#EFD0A6" strokeWidth="1.5" />
      <path d="M24 102L74 78L114 94L168 46L212 34" stroke="#E7C089" strokeWidth="12" strokeLinecap="round" opacity="0.45" />
      <path d="M38 96C72 92 84 42 128 52C158 58 172 80 198 46" stroke="#C77717" strokeWidth="3.5" strokeLinecap="round" strokeDasharray="7 6" />
      <circle cx="38" cy="96" r="10" fill="#FFFFFF" stroke="#26668C" strokeWidth="3" />
      <circle cx="38" cy="96" r="3.5" fill="#26668C" />
      <circle cx="128" cy="52" r="7" fill="#C77717" />
      <rect x="180" y="24" width="34" height="34" rx="10" fill="#147D72" />
      <path d="M197 33V49M189 41H205" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" />
      <rect x="26" y="22" width="76" height="22" rx="11" fill="#9A5A0F" />
      <text x="64" y="37" textAnchor="middle" fill="#FFFFFF" fontSize="11" fontWeight="700" fontFamily="Inter, sans-serif">EST. ROUTE</text>
    </svg>
  );
}

export function HospitalReadinessIllustration({ className = 'h-32 w-full max-w-[220px]' }) {
  return (
    <svg viewBox="0 0 220 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="204" height="124" rx="22" fill="#EAF7F5" stroke="#B9E2DC" strokeWidth="1.5" />
      <rect x="34" y="56" width="38" height="60" rx="6" fill="#D2EDE8" />
      <rect x="148" y="56" width="38" height="60" rx="6" fill="#D2EDE8" />
      <rect x="68" y="28" width="84" height="88" rx="10" fill="#FFFFFF" stroke="#147D72" strokeWidth="2.5" />
      <rect x="98" y="18" width="24" height="20" rx="6" fill="#147D72" />
      <path d="M110 23V33M105 28H115" stroke="#FFFFFF" strokeWidth="2.5" strokeLinecap="round" />
      {[48, 64, 80].map((y) => (
        <React.Fragment key={y}>
          <rect x="82" y={y} width="12" height="9" rx="2" fill="#B9E2DC" />
          <rect x="104" y={y} width="12" height="9" rx="2" fill="#B9E2DC" />
          <rect x="126" y={y} width="12" height="9" rx="2" fill="#B9E2DC" />
        </React.Fragment>
      ))}
      <rect x="99" y="96" width="22" height="20" rx="4" fill="#10635A" />
      <circle cx="170" cy="36" r="14" fill="#10635A" />
      <path d="M164 36L168 40L176 32" stroke="#FFFFFF" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function CapacityBedIllustration({ className = 'h-32 w-full max-w-[220px]' }) {
  return (
    <svg viewBox="0 0 220 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="204" height="124" rx="22" fill="#F3EEF9" stroke="#D4C2EA" strokeWidth="1.5" />
      {[
        [32, 34, '#7547A8'], [82, 34, '#7547A8'], [132, 34, '#D4C2EA'],
        [32, 76, '#7547A8'], [82, 76, '#147D72'], [132, 76, '#C9433A'],
      ].map(([x, y, fill], i) => (
        <g key={i}>
          <rect x={x} y={y} width="42" height="32" rx="8" fill="#FFFFFF" stroke="#D4C2EA" strokeWidth="1.5" />
          <rect x={x + 6} y={y + 14} width="30" height="8" rx="3" fill={fill} />
          <rect x={x + 6} y={y + 7} width="11" height="5" rx="2" fill={fill} opacity="0.55" />
          <rect x={x + 6} y={y + 24} width="4" height="4" rx="1" fill="#5E3887" opacity="0.6" />
          <rect x={x + 32} y={y + 24} width="4" height="4" rx="1" fill="#5E3887" opacity="0.6" />
        </g>
      ))}
      <rect x="182" y="34" width="12" height="74" rx="6" fill="#E4D7F3" />
      <rect x="182" y="58" width="12" height="50" rx="6" fill="#7547A8" />
    </svg>
  );
}

export function CareConsultIllustration({ className = 'h-32 w-full max-w-[220px]' }) {
  return (
    <svg viewBox="0 0 220 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="204" height="124" rx="22" fill="#EEF3FA" stroke="#C2D3EE" strokeWidth="1.5" />
      <rect x="28" y="26" width="120" height="88" rx="14" fill="#FFFFFF" stroke="#315EA8" strokeWidth="2" />
      <circle cx="64" cy="60" r="16" fill="#DDE7F7" />
      <circle cx="64" cy="56" r="6" fill="#315EA8" />
      <path d="M52 72C52 65 76 65 76 72" fill="#315EA8" />
      <rect x="90" y="48" width="44" height="7" rx="3.5" fill="#274B87" />
      <rect x="90" y="61" width="32" height="5" rx="2.5" fill="#8FB0E3" />
      <rect x="44" y="88" width="88" height="12" rx="6" fill="#EEF3FA" />
      <rect x="44" y="88" width="54" height="12" rx="6" fill="#315EA8" />
      <rect x="134" y="46" width="58" height="54" rx="12" fill="#274B87" />
      <rect x="144" y="56" width="38" height="6" rx="3" fill="#A2BEF0" />
      <rect x="144" y="68" width="16" height="10" rx="3" fill="#FFFFFF" />
      <rect x="166" y="68" width="16" height="10" rx="3" fill="#A2BEF0" opacity="0.6" />
      <rect x="144" y="84" width="38" height="6" rx="3" fill="#FFFFFF" opacity="0.5" />
    </svg>
  );
}

export function PharmacyRxIllustration({ className = 'h-32 w-full max-w-[220px]' }) {
  return (
    <svg viewBox="0 0 220 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="204" height="124" rx="22" fill="#EFF6ED" stroke="#BFDCBA" strokeWidth="1.5" />
      <rect x="44" y="24" width="76" height="92" rx="12" fill="#FFFFFF" stroke="#47833B" strokeWidth="2" />
      <text x="58" y="52" fill="#3A6E30" fontSize="20" fontWeight="800" fontFamily="Plus Jakarta Sans, sans-serif">Rx</text>
      <rect x="58" y="64" width="48" height="6" rx="3" fill="#BFDCBA" />
      <rect x="58" y="76" width="38" height="6" rx="3" fill="#BFDCBA" />
      <rect x="58" y="88" width="44" height="6" rx="3" fill="#47833B" opacity="0.65" />
      <g transform="rotate(-28 156 68)">
        <rect x="128" y="54" width="56" height="28" rx="14" fill="#FFFFFF" stroke="#3A6E30" strokeWidth="2.5" />
        <path d="M156 54H170C177.7 54 184 60.3 184 68C184 75.7 177.7 82 170 82H156V54Z" fill="#47833B" />
      </g>
      <circle cx="152" cy="100" r="10" fill="#D4EAD0" />
      <path d="M148 100L151 103L156 97" stroke="#3A6E30" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function AffordLedgerIllustration({ className = 'h-32 w-full max-w-[220px]' }) {
  return (
    <svg viewBox="0 0 220 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="204" height="124" rx="22" fill="#FAF4E6" stroke="#E5D09C" strokeWidth="1.5" />
      <rect x="36" y="28" width="110" height="84" rx="12" fill="#FFFFFF" stroke="#997016" strokeWidth="2" />
      <rect x="50" y="44" width="50" height="7" rx="3.5" fill="#856010" />
      <rect x="50" y="60" width="80" height="8" rx="4" fill="#F1E5C8" />
      <rect x="50" y="60" width="52" height="8" rx="4" fill="#997016" />
      <rect x="50" y="76" width="80" height="8" rx="4" fill="#F1E5C8" />
      <rect x="50" y="76" width="36" height="8" rx="4" fill="#147D72" />
      <rect x="50" y="92" width="60" height="6" rx="3" fill="#E5D09C" />
      <circle cx="158" cy="70" r="28" fill="#856010" />
      <circle cx="158" cy="70" r="22" fill="none" stroke="#E6C775" strokeWidth="1.5" />
      <text x="158" y="78" textAnchor="middle" fill="#FFFFFF" fontSize="24" fontWeight="800" fontFamily="Plus Jakarta Sans, sans-serif">₹</text>
    </svg>
  );
}

export function PassBridgeIllustration({ className = 'h-32 w-full max-w-[220px]' }) {
  return (
    <svg viewBox="0 0 220 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="204" height="124" rx="22" fill="#EDF5FA" stroke="#BCD9EE" strokeWidth="1.5" />
      <rect x="30" y="28" width="136" height="84" rx="14" fill="#FFFFFF" stroke="#327FAD" strokeWidth="2" />
      <rect x="44" y="42" width="46" height="46" rx="8" fill="#EDF5FA" stroke="#327FAD" strokeWidth="1.5" />
      {[
        [50, 48], [66, 48], [74, 48],
        [50, 56], [58, 64], [74, 64],
        [50, 72], [66, 72], [74, 72],
        [58, 48], [66, 60], [50, 64],
      ].map(([x, y], i) => (
        <rect key={i} x={x} y={y} width="6" height="6" rx="1" fill="#26668C" />
      ))}
      <rect x="102" y="46" width="48" height="8" rx="4" fill="#26668C" />
      <rect x="102" y="60" width="38" height="6" rx="3" fill="#91C6E8" />
      <rect x="102" y="72" width="44" height="6" rx="3" fill="#BCD9EE" />
      <rect x="102" y="84" width="30" height="8" rx="4" fill="#327FAD" opacity="0.4" />
      <path d="M170 42L192 50V68C192 84 180 94 170 98C160 94 148 84 148 68V50L170 42Z" fill="#26668C" stroke="#FFFFFF" strokeWidth="2.5" />
      <rect x="165" y="67" width="10" height="10" rx="2" fill="#FFFFFF" />
      <path d="M167 67V64C167 62 173 62 173 64V67" stroke="#FFFFFF" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function FamilyCircleIllustration({ className = 'h-32 w-full max-w-[220px]' }) {
  return (
    <svg viewBox="0 0 220 140" fill="none" className={className} aria-hidden="true">
      <rect x="8" y="8" width="204" height="124" rx="22" fill="#F8EEF4" stroke="#E3BED4" strokeWidth="1.5" />
      <circle cx="110" cy="70" r="42" fill="none" stroke="#CF8FB5" strokeWidth="2" strokeDasharray="5 5" />
      <circle cx="110" cy="70" r="22" fill="#8E3B6D" />
      <path d="M110 78C110 78 99 71 99 64.5C99 61 101.8 59 104.5 59C106.8 59 108.8 60.2 110 62C111.2 60.2 113.2 59 115.5 59C118.2 59 121 61 121 64.5C121 71 110 78 110 78Z" fill="#FFFFFF" />
      {[
        [110, 26, '#B04C88'],
        [152, 70, '#147D72'],
        [110, 112, '#315EA8'],
        [68, 70, '#47833B'],
      ].map(([cx, cy, fill], i) => (
        <g key={i}>
          <circle cx={cx} cy={cy} r="14" fill="#FFFFFF" stroke={fill} strokeWidth="2.5" />
          <circle cx={cx} cy={cy - 2} r="4" fill={fill} />
          <path d={`M${cx - 6} ${cy + 8}C${cx - 6} ${cy + 4} ${cx + 6} ${cy + 4} ${cx + 6} ${cy + 8}`} fill={fill} />
        </g>
      ))}
    </svg>
  );
}
