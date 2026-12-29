import React, { useState } from 'react';
import {
  Accessibility,
  Columns3,
  FlaskConical,
  HelpCircle,
  Languages,
  Monitor,
  PhoneCall,
  Smartphone,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import Footer from '../components/Footer';
import PulseRouteLogo from '../components/PulseRouteLogo';
import { getDomainStyle } from '../components/ui/domainStyles';
import { ALL_THEME_KEYS, THEME_META } from '../lib/theme';
import {
  CapacityExperience,
  EmergencyExperience,
  PathExperience,
  ReadyExperience,
} from './ExperienceViewsA';
import {
  AffordExperience,
  CareExperience,
  FamilyExperience,
  PassBridgeExperience,
  PharmacyExperience,
} from './ExperienceViewsB';

// TEMPORARY DEV-ONLY FULL EXPERIENCE SHOWCASE — EXCLUDED FROM PRODUCTION BUILDS.

function renderExperience(domain, props) {
  switch (domain) {
    case 'emergency': return <EmergencyExperience {...props} />;
    case 'route': return <PathExperience {...props} />;
    case 'hospital': return <ReadyExperience {...props} />;
    case 'capacity': return <CapacityExperience {...props} />;
    case 'doctor': return <CareExperience {...props} />;
    case 'pharmacy': return <PharmacyExperience {...props} />;
    case 'afford': return <AffordExperience {...props} />;
    case 'records': return <PassBridgeExperience {...props} />;
    case 'family': return <FamilyExperience {...props} />;
    default: return <ReadyExperience {...props} />;
  }
}

export default function ExperiencePreview() {
  const isEmbeddedMobile =
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).get('frame') === 'mobile';
  const initialDomain =
    typeof window !== 'undefined'
      ? new URLSearchParams(window.location.search).get('domain') || 'emergency'
      : 'emergency';

  const [activeDomain, setActiveDomain] = useState(
    THEME_META[initialDomain] ? initialDomain : 'emergency'
  );
  const [viewMode, setViewMode] = useState('single'); // 'single' | 'compare3'
  const [mobileFrame, setMobileFrame] = useState(false);

  // Supporting PULSE LITE / TRANSLATE / ACCESS / HELP interactive preview controls
  const [offlineMode, setOfflineMode] = useState(false);
  const [syncLabel, setSyncLabel] = useState('SENT');
  const [lang, setLang] = useState('EN');
  const [largeText, setLargeText] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);

  const toggleOffline = () => {
    setOfflineMode((prev) => {
      const next = !prev;
      setSyncLabel(next ? 'NOT SENT / PENDING SYNC' : 'SENT');
      return next;
    });
  };

  if (mobileFrame && !isEmbeddedMobile) {
    return (
      <div className="min-h-screen bg-slate-200 pb-12">
        <div className="sticky top-0 z-50 border-b border-slate-300 bg-white/95 px-4 py-3 backdrop-blur-md">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge border border-slate-300 bg-slate-100 text-slate-700">
                <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
                390px MOBILE IFRAME (TRUE BREAKPOINTS)
              </span>
              <select
                aria-label="Select mobile preview domain"
                className="input-field w-auto py-1 text-xs"
                value={activeDomain}
                onChange={(e) => setActiveDomain(e.target.value)}
              >
                {ALL_THEME_KEYS.map((k) => (
                  <option key={k} value={k}>{THEME_META[k].label}</option>
                ))}
              </select>
            </div>
            <button type="button" onClick={() => setMobileFrame(false)} className="btn-secondary text-xs">
              <Monitor className="h-3.5 w-3.5" aria-hidden="true" /> Back to Desktop
            </button>
          </div>
        </div>
        <div className="mx-auto mt-6 flex flex-col items-center px-4">
          <div className="overflow-hidden rounded-[2rem] border-[6px] border-navy-800 bg-white shadow-card-hover">
            <iframe
              key={activeDomain}
              title={`PULSEROUTE ${activeDomain} 390px preview`}
              src={`/theme-preview.html?frame=mobile&domain=${encodeURIComponent(activeDomain)}`}
              width="390"
              height="780"
              className="block h-[780px] w-[390px] max-w-full border-0"
            />
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      data-pr-theme={activeDomain}
      className={`pr-theme-shell flex min-h-screen flex-col overflow-x-hidden transition-colors duration-200 motion-reduce:transition-none ${largeText ? 'text-[17px]' : ''}`}
    >
      {/* Top Dev Review Bar */}
      {!isEmbeddedMobile && (
        <header className="pr-themed-header sticky top-0 z-50 border-b backdrop-blur-md">
          <div className="mx-auto max-w-7xl space-y-2.5 px-4 py-3 sm:px-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <PulseRouteLogo size="sm" />
                <span className="badge border border-slate-300 bg-slate-100 text-slate-700">
                  <FlaskConical className="h-3 w-3" aria-hidden="true" />
                  DEV DESIGN REVIEW — ALL DATA SIMULATED
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                {/* PULSE LITE + Supporting Utilities */}
                <button type="button" aria-pressed={offlineMode} onClick={toggleOffline} className="btn-secondary px-2.5 py-1.5 text-[11px]">
                  {offlineMode ? <WifiOff className="h-3.5 w-3.5 text-domain-route" aria-hidden="true" /> : <Wifi className="h-3.5 w-3.5 text-domain-hospital" aria-hidden="true" />}
                  PULSE LITE: {offlineMode ? 'OFFLINE' : 'ONLINE'}
                </button>
                <button
                  type="button"
                  onClick={() => setLang((l) => (l === 'EN' ? 'TE' : l === 'TE' ? 'HI' : 'EN'))}
                  className="btn-secondary px-2.5 py-1.5 text-[11px]"
                  title="Preview TRANSLATE switcher (UI strings remain English until Phase 5 i18n)"
                >
                  <Languages className="h-3.5 w-3.5" aria-hidden="true" /> {lang} (Demo)
                </button>
                <button type="button" aria-pressed={largeText} onClick={() => setLargeText((v) => !v)} className="btn-secondary px-2.5 py-1.5 text-[11px]">
                  <Accessibility className="h-3.5 w-3.5" aria-hidden="true" /> ACCESS
                </button>
                <button type="button" onClick={() => setHelpOpen((v) => !v)} className="btn-secondary px-2.5 py-1.5 text-[11px]">
                  <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" /> HELP
                </button>
                <button type="button" aria-pressed={viewMode === 'compare3'} onClick={() => setViewMode((v) => (v === 'compare3' ? 'single' : 'compare3'))} className="btn-secondary px-2.5 py-1.5 text-[11px]">
                  <Columns3 className="h-3.5 w-3.5" aria-hidden="true" /> Compare 3
                </button>
                <button type="button" onClick={() => setMobileFrame(true)} className="btn-secondary px-2.5 py-1.5 text-[11px]">
                  <Smartphone className="h-3.5 w-3.5" aria-hidden="true" /> 390px
                </button>
              </div>
            </div>

            {viewMode === 'single' && (
              <div role="group" aria-label="Select one of nine PULSEROUTE product experiences" className="flex gap-1.5 overflow-x-auto pb-1">
                {ALL_THEME_KEYS.map((k) => {
                  const active = k === activeDomain;
                  const meta = THEME_META[k];
                  const ds = getDomainStyle(k);
                  return (
                    <button
                      key={k}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setActiveDomain(k)}
                      className={`inline-flex min-h-[38px] shrink-0 items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                        active ? `${ds.iconTile} border-transparent shadow-soft` : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      <span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ backgroundColor: active ? '#FFFFFF' : meta.hex }} />
                      {meta.shortLabel}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </header>
      )}

      {/* Optional HELP panel */}
      {helpOpen && !isEmbeddedMobile && (
        <div role="status" className="mx-auto mt-3 w-full max-w-7xl px-4 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-domain-emergency-border bg-domain-emergency-soft p-3.5 text-xs text-domain-emergency-text">
            <span className="inline-flex items-center gap-2 font-semibold">
              <PhoneCall className="h-4 w-4 shrink-0" aria-hidden="true" />
              HELP: For real medical emergencies in India, call <strong>112</strong> immediately. This preview shows planned &amp; simulated experiences only.
            </span>
            <button type="button" onClick={() => setHelpOpen(false)} aria-label="Close help notice" className="rounded-lg p-1 hover:bg-white/60">
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      {/* Dual Booking Journey Quick Strip */}
      {!isEmbeddedMobile && viewMode === 'single' && (
        <div className="mx-auto mt-3 w-full max-w-7xl px-4 sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200/80 bg-white/90 px-4 py-2 text-[11px] shadow-soft">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-bold uppercase tracking-wide text-slate-600">Two Separate Journeys:</span>
              <button type="button" onClick={() => setActiveDomain('emergency')} className="font-bold text-domain-emergency-text hover:underline">
                A. Emergency Assistance
              </button>
              <span aria-hidden="true" className="text-slate-300">|</span>
              <button type="button" onClick={() => setActiveDomain('route')} className="font-bold text-domain-route-text hover:underline">
                B1. Plan &amp; Book: Scheduled Ambulance
              </button>
              <span aria-hidden="true" className="text-slate-300">|</span>
              <button type="button" onClick={() => setActiveDomain('doctor')} className="font-bold text-domain-doctor-text hover:underline">
                B2. Plan &amp; Book: Doctor Appointments
              </button>
            </div>
            <span className="badge border border-slate-300 bg-slate-100 text-slate-700">
              PULSE LITE Sync: {syncLabel}
            </span>
          </div>
        </div>
      )}

      {viewMode === 'compare3' && !isEmbeddedMobile ? (
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6">
          <div className="mb-5">
            <h1 className="font-display text-2xl font-bold">
              Side-by-Side Architecture Comparison: Emergency · Ready · Family
            </h1>
            <p className="mt-1 text-sm opacity-90">
              Three completely different compositions, illustrations, interactions, and footers — not one dashboard recoloured three times.
            </p>
          </div>
          <div className="grid gap-6 xl:grid-cols-3">
            {['emergency', 'hospital', 'family'].map((d) => (
              <div key={d} data-pr-theme={d} className="pr-theme-shell flex flex-col overflow-hidden rounded-3xl border border-[var(--pr-theme-border-strong)] shadow-card">
                <div className="pr-themed-header flex items-center justify-between border-b px-4 py-2.5">
                  <PulseRouteLogo size="sm" />
                  <span className="rounded-full border border-[var(--pr-theme-border)] bg-white px-2.5 py-0.5 text-[11px] font-bold text-[var(--pr-theme-subheading)]">
                    {THEME_META[d].shortLabel}
                  </span>
                </div>
                <div className="flex-1 p-4">
                  {renderExperience(d, { offlineMode, syncLabel, compact: true })}
                </div>
                <Footer domainOverride={d} />
              </div>
            ))}
          </div>
        </main>
      ) : (
        <>
          <main className="mx-auto w-full max-w-7xl flex-1 px-3 py-5 sm:px-6 sm:py-8">
            {renderExperience(activeDomain, { offlineMode, syncLabel, compact: isEmbeddedMobile })}
          </main>
          <Footer domainOverride={activeDomain} />
        </>
      )}
    </div>
  );
}
