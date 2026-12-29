import React from 'react';
import { Link } from 'react-router-dom';
import { Palette, PhoneCall, ShieldCheck } from 'lucide-react';
import PulseRouteLogo from './PulseRouteLogo';
import { useTheme } from '../lib/theme';

export default function Footer({ domainOverride }) {
  const ctx = useTheme();
  const themeLabel =
    domainOverride && domainOverride !== ctx.theme
      ? domainOverride.charAt(0).toUpperCase() + domainOverride.slice(1)
      : ctx.themeMeta?.label || 'Hospitals';

  return (
    <footer
      id="contact"
      data-pr-theme={domainOverride || undefined}
      className="pr-themed-footer border-t-4 border-t-[var(--pr-theme-btn)] transition-colors duration-200 motion-reduce:transition-none"
    >
      <div className="mx-auto max-w-7xl px-4 pb-[calc(11.5rem+env(safe-area-inset-bottom))] pt-12 sm:px-6 sm:pb-28">
        <div className="grid gap-8 md:grid-cols-4">
          <div className="space-y-3">
            <PulseRouteLogo dark showTagline />
            <p className="text-xs leading-relaxed opacity-90">
              Calm, transparent emergency and everyday healthcare coordination. All demo capacities and dispatches are simulated.
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <a
                href="tel:112"
                className="inline-flex items-center gap-1.5 rounded-xl border border-domain-emergency/50 bg-domain-emergency/25 px-3 py-1.5 text-xs font-bold text-white hover:bg-domain-emergency/40"
              >
                <PhoneCall className="h-3.5 w-3.5" aria-hidden="true" /> Emergency 112
              </a>
              <span className="pr-themed-footer-panel inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold">
                <Palette className="pr-themed-footer-accent h-3 w-3 shrink-0" aria-hidden="true" />
                {themeLabel}
              </span>
            </div>
          </div>

          <div>
            <h4 className="pr-themed-footer-heading text-xs font-bold uppercase tracking-wider">Emergency Journey</h4>
            <ul className="mt-3 space-y-2 text-xs">
              <li><Link to="/emergency" className="hover:text-white hover:underline">Hospital Match Finder</Link></li>
              <li><Link to="/ambulance" className="hover:text-white hover:underline">Ambulance &amp; Own Transport</Link></li>
              <li><Link to="/emergency-offline" className="hover:text-white hover:underline">Offline Emergency Mode</Link></li>
              <li><Link to="/hospitals" className="hover:text-white hover:underline">Hospital Directory</Link></li>
              <li><Link to="/care?tab=bridge" className="hover:text-white hover:underline">ER Handover (PULSE BRIDGE)</Link></li>
            </ul>
          </div>

          <div>
            <h4 className="pr-themed-footer-heading text-xs font-bold uppercase tracking-wider">Everyday Healthcare</h4>
            <ul className="mt-3 space-y-2 text-xs">
              <li><Link to="/plan-book?tab=doctors" className="hover:text-white hover:underline">Doctors &amp; Appointments</Link></li>
              <li><Link to="/care?tab=records" className="hover:text-white hover:underline">Medical Records &amp; QR Pass</Link></li>
              <li><Link to="/care?tab=diet" className="hover:text-white hover:underline">Medicines, Diet &amp; Recovery</Link></li>
              <li><Link to="/family" className="hover:text-white hover:underline">Family Circle &amp; Consent</Link></li>
              <li><Link to="/services" className="hover:text-white hover:underline">Pharmacy, Labs, Blood &amp; Afford</Link></li>
            </ul>
          </div>

          <div>
            <h4 className="pr-themed-footer-heading text-xs font-bold uppercase tracking-wider">Platform &amp; Access</h4>
            <ul className="mt-3 space-y-2 text-xs">
              <li><Link to="/support" className="hover:text-white hover:underline">Help, Language (EN/HI/TE) &amp; Offline</Link></li>
              <li><Link to="/login" className="hover:text-white hover:underline">Sign In / Register</Link></li>
              <li><Link to="/hospital-portal" className="hover:text-white hover:underline">Hospital Staff Portal</Link></li>
              <li><Link to="/admin" className="hover:text-white hover:underline">Admin Control Centre</Link></li>
            </ul>
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pr-16 pt-5 text-[11px] opacity-85 sm:pr-20">
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            PULSEROUTE · External SMS, WhatsApp, Video &amp; Live HMIS Not Connected
          </span>
          <span>Right Care. Right Hospital. Right Route. Right Time.</span>
        </div>
      </div>
    </footer>
  );
}
