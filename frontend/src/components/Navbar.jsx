import React, { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Ambulance,
  Bell,
  Building2,
  ChevronDown,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Shield,
  Stethoscope,
  Sun,
  UserRound,
  X,
} from 'lucide-react';
import PulseRouteLogo from './PulseRouteLogo';
import { useApp } from '../context/AppContext';
import { useI18n } from '../lib/i18n';
import { useTheme } from '../lib/theme';
import { getDomainStyle } from './ui/domainStyles';

const COLOR_MODE_OPTIONS = [
  { id: 'light', label: 'Light', icon: Sun },
  { id: 'dark', label: 'Dark', icon: Moon },
  { id: 'system', label: 'System', icon: Monitor },
];

const ROLE_META = {
  patient: { label: 'Patient', home: '/patient', icon: UserRound, badge: 'border border-domain-family-border bg-domain-family-soft text-domain-family-text' },
  hospital_admin: { label: 'Hospital Admin', home: '/hospital-portal', icon: Building2, badge: 'border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text' },
  ambulance_operator: { label: 'Ambulance Operator', home: '/ambulance', icon: Ambulance, badge: 'border border-domain-route-border bg-domain-route-soft text-domain-route-text' },
  doctor: { label: 'Doctor', home: '/doctors', icon: Stethoscope, badge: 'border border-domain-doctor-border bg-domain-doctor-soft text-domain-doctor-text' },
  platform_admin: { label: 'Admin', home: '/admin', icon: Shield, badge: 'border border-domain-afford-border bg-domain-afford-soft text-domain-afford-text' },
};

const NAV_GROUPS = [
  {
    id: 'plan',
    label: 'Plan & Book',
    domain: 'doctor',
    items: [
      { label: 'Doctors & Appointments', desc: 'Online or in-person consultations', to: '/plan-book?tab=doctors', domain: 'doctor' },
      { label: 'Scheduled Transport', desc: 'Planned non-emergency ambulance', to: '/plan-book?tab=ambulance', domain: 'route' },
      { label: 'Hospital Directory', desc: 'Browse capacity & specialities', to: '/hospitals', domain: 'hospital' },
      { label: 'Ambulance & Own Transport', desc: 'Emergency transport options', to: '/ambulance', domain: 'route' },
    ],
  },
  {
    id: 'care',
    label: 'My Care',
    domain: 'records',
    items: [
      { label: 'Patient Hub', desc: 'Overview, requests & alerts', to: '/patient', domain: 'family' },
      { label: 'Medical Records', desc: 'Hospital & uploaded reports', to: '/care?tab=records', domain: 'records' },
      { label: 'Medicines, Diet & Recovery', desc: 'Prescriptions, meals & check-ins', to: '/care?tab=meds', domain: 'pharmacy' },
      { label: 'QR Pass & ER Handover', desc: 'Time-limited secure sharing', to: '/care?tab=pass', domain: 'records' },
      { label: 'Family Circle', desc: 'Independent caregiver consent', to: '/family', domain: 'family' },
    ],
  },
  {
    id: 'services',
    label: 'Services',
    domain: 'pharmacy',
    items: [
      { label: 'Pharmacy', desc: 'Availability requests (Sim)', to: '/services', domain: 'pharmacy' },
      { label: 'Labs & Diagnostics', desc: 'Test catalogue & bookings', to: '/services', domain: 'records' },
      { label: 'Blood Assistance', desc: 'Group & component lookup', to: '/services', domain: 'emergency' },
      { label: 'Affordability & Schemes', desc: 'Cost check, PM-JAY, insurance', to: '/services', domain: 'afford' },
    ],
  },
];

export default function Navbar() {
  const { currentUser, logout, unreadCount, apiOnline } = useApp();
  const { t } = useI18n();
  const { colorMode, setColorMode } = useTheme();
  const [openMenu, setOpenMenu] = useState(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const navRef = useRef(null);
  const location = useLocation();
  const navigate = useNavigate();

  const roleInfo = currentUser ? ROLE_META[currentUser.role] : null;

  useEffect(() => {
    setOpenMenu(null);
    setMobileOpen(false);
  }, [location.pathname, location.search]);

  useEffect(() => {
    const onClickOutside = (e) => {
      if (navRef.current && !navRef.current.contains(e.target)) setOpenMenu(null);
    };
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setOpenMenu(null);
        setMobileOpen(false);
      }
    };
    document.addEventListener('mousedown', onClickOutside);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onClickOutside);
      document.removeEventListener('keydown', onKey);
    };
  }, []);

  const notifRoute = () => {
    if (!currentUser) return '/login';
    if (currentUser.role === 'hospital_admin') return '/hospital-portal#staff-alerts';
    if (currentUser.role === 'ambulance_operator') return '/ambulance';
    if (currentUser.role === 'platform_admin') return '/admin';
    if (currentUser.role === 'doctor') return '/doctors';
    return '/patient?tab=notifications';
  };

  return (
    <header ref={navRef} className="pr-themed-header sticky top-0 z-50 border-b backdrop-blur-md transition-colors duration-200 motion-reduce:transition-none">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link to="/" className="shrink-0 whitespace-nowrap">
          <PulseRouteLogo size="md" />
        </Link>

        {/* Simplified grouped desktop navigation (5 clean single-line items) */}
        <nav aria-label="Primary navigation" className="hidden items-center gap-1 lg:flex">
          <Link
            to="/emergency"
            aria-current={location.pathname === '/emergency' ? 'page' : undefined}
            className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border px-3 py-2 text-sm font-medium transition ${
              location.pathname === '/emergency'
                ? 'border-domain-emergency-border bg-domain-emergency-soft font-semibold text-domain-emergency-text'
                : 'border-transparent text-slate-700 hover:bg-slate-100 hover:text-[var(--pr-theme-heading)]'
            }`}
          >
            <span aria-hidden="true" className="h-2 w-2 rounded-full bg-domain-emergency" />
            Emergency
          </Link>

          {NAV_GROUPS.map((grp) => {
            const isOpen = openMenu === grp.id;
            const ds = getDomainStyle(grp.domain);
            return (
              <div key={grp.id} className="relative">
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-haspopup="menu"
                  onClick={() => setOpenMenu(isOpen ? null : grp.id)}
                  className={`inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-xl border px-3 py-2 text-sm font-medium transition ${
                    isOpen
                      ? `${ds.border} ${ds.softBg} ${ds.text} font-semibold`
                      : 'border-transparent text-slate-700 hover:bg-slate-100 hover:text-[var(--pr-theme-heading)]'
                  }`}
                >
                  <span>{grp.label}</span>
                  <ChevronDown className={`h-3.5 w-3.5 transition-transform ${isOpen ? 'rotate-180' : ''}`} aria-hidden="true" />
                </button>

                {isOpen && (
                  <div
                    role="menu"
                    className="absolute left-0 top-[calc(100%+0.45rem)] z-[60] w-72 rounded-2xl border border-[var(--pr-theme-border)] bg-white p-2 shadow-[var(--pr-theme-shadow-hover)] animate-fade-up motion-reduce:animate-none"
                  >
                    {grp.items.map((item) => {
                      const ids = getDomainStyle(item.domain);
                      return (
                        <Link
                          key={item.label}
                          role="menuitem"
                          to={item.to}
                          onClick={() => setOpenMenu(null)}
                          className="flex items-start gap-2.5 rounded-xl px-3 py-2.5 transition hover:bg-slate-50"
                        >
                          <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${ids.solidBg}`} />
                          <div>
                            <div className="text-xs font-bold text-navy-800">{item.label}</div>
                            <div className="text-[11px] text-slate-500">{item.desc}</div>
                          </div>
                        </Link>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}

          <Link
            to="/support"
            aria-current={location.pathname === '/support' ? 'page' : undefined}
            className={`inline-flex shrink-0 items-center whitespace-nowrap rounded-xl border px-3 py-2 text-sm font-medium transition ${
              location.pathname === '/support'
                ? 'border-domain-afford-border bg-domain-afford-soft font-semibold text-domain-afford-text'
                : 'border-transparent text-slate-700 hover:bg-slate-100 hover:text-[var(--pr-theme-heading)]'
            }`}
          >
            {t('nav_support')}
          </Link>

          {currentUser && (currentUser.role === 'hospital_admin' || currentUser.role === 'platform_admin') && (
            <Link
              to={currentUser.role === 'platform_admin' ? '/admin' : '/hospital-portal'}
              className="inline-flex shrink-0 items-center whitespace-nowrap rounded-xl border border-domain-capacity-border bg-domain-capacity-soft px-3 py-2 text-xs font-bold text-domain-capacity-text transition hover:brightness-95"
            >
              {currentUser.role === 'platform_admin' ? 'Admin' : 'Portal'}
            </Link>
          )}
        </nav>

        {/* Right actions */}
        <div className="hidden shrink-0 items-center gap-2 sm:flex">
          <div
            role="group"
            aria-label="Color theme"
            className="inline-flex items-center rounded-xl border border-[var(--pr-theme-border)] bg-[var(--pr-theme-surface-tint)] p-0.5"
          >
            {COLOR_MODE_OPTIONS.map(({ id, label, icon: Icon }) => {
              const active = colorMode === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setColorMode(id)}
                  aria-pressed={active}
                  aria-label={`${label} theme`}
                  title={`${label} theme`}
                  className={`inline-flex h-8 w-8 items-center justify-center rounded-lg transition ${
                    active
                      ? 'bg-[var(--pr-theme-btn)] text-white shadow-sm'
                      : 'text-[var(--pr-theme-muted)] hover:text-[var(--pr-theme-heading)]'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              );
            })}
          </div>

          <span
            title={apiOnline ? 'Connected to FastAPI backend' : 'Local demo mode'}
            className={`hidden h-2 w-2 rounded-full xl:inline-block ${apiOnline ? 'bg-domain-hospital' : 'bg-domain-route'}`}
          />

          {currentUser && (
            <button
              type="button"
              onClick={() => navigate(notifRoute())}
              className="touch-target relative rounded-xl border border-slate-200 bg-white p-2 text-slate-600 transition hover:bg-slate-50"
              aria-label={`Notifications${unreadCount > 0 ? `, ${unreadCount} unread` : ''}`}
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-domain-emergency px-1 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </button>
          )}

          {currentUser ? (
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => navigate(roleInfo.home)}
                className={`inline-flex min-h-[38px] items-center gap-1.5 whitespace-nowrap rounded-xl px-3 py-2 text-xs font-semibold transition ${roleInfo.badge}`}
              >
                <roleInfo.icon className="h-3.5 w-3.5" aria-hidden="true" />
                {roleInfo.label}
              </button>
              <button
                type="button"
                onClick={() => { logout(); navigate('/'); }}
                className="touch-target rounded-xl border border-slate-200 p-2 text-slate-500 transition hover:bg-slate-100 hover:text-navy-800"
                title="Sign out"
                aria-label="Sign out"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          ) : (
            <Link to="/login" className="btn-secondary px-4 py-2 text-xs">Login</Link>
          )}

          <Link to="/emergency" className="btn-emergency shrink-0 whitespace-nowrap px-3.5 py-2 text-xs">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            SOS
          </Link>
        </div>

        {/* Mobile trigger */}
        <div className="flex items-center gap-2 lg:hidden">
          <Link to="/emergency" className="btn-emergency px-3 py-2 text-xs sm:hidden">SOS</Link>
          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            className="touch-target rounded-xl border border-slate-200 p-2 text-navy-800"
            aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={mobileOpen}
            aria-controls="mobile-nav-drawer"
          >
            {mobileOpen ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
          </button>
        </div>
      </div>

      {/* Grouped mobile drawer */}
      {mobileOpen && (
        <nav id="mobile-nav-drawer" aria-label="Mobile navigation" className="max-h-[80vh] overflow-y-auto border-t border-slate-200 bg-white px-4 py-4 lg:hidden space-y-4">
          <Link to="/emergency" className="flex items-center justify-between rounded-xl border border-domain-emergency-border bg-domain-emergency-soft px-3.5 py-2.5 text-sm font-bold text-domain-emergency-text">
            <span>Emergency Match Finder</span>
            <AlertCircle className="h-4 w-4" aria-hidden="true" />
          </Link>

          {NAV_GROUPS.map((grp) => (
            <div key={grp.id}>
              <div className="px-2 text-[11px] font-bold uppercase tracking-wider text-slate-400">{grp.label}</div>
              <div className="mt-1 space-y-0.5">
                {grp.items.map((item) => {
                  const ids = getDomainStyle(item.domain);
                  return (
                    <Link key={item.label} to={item.to} className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm font-medium text-navy-800 hover:bg-slate-50">
                      <span aria-hidden="true" className={`h-2 w-2 rounded-full ${ids.solidBg}`} />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}

          <div className="border-t border-slate-100 pt-3">
            <div className="mb-1.5 px-1 text-[11px] font-bold uppercase tracking-wider text-slate-400">Appearance</div>
            <div role="group" aria-label="Color theme" className="grid grid-cols-3 gap-1.5">
              {COLOR_MODE_OPTIONS.map(({ id, label, icon: Icon }) => {
                const active = colorMode === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setColorMode(id)}
                    aria-pressed={active}
                    className={`inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl border px-2 py-2 text-xs font-semibold transition ${
                      active
                        ? 'border-[var(--pr-theme-btn)] bg-[var(--pr-theme-btn)] text-white'
                        : 'border-[var(--pr-theme-border)] bg-[var(--pr-theme-surface-tint)] text-[var(--pr-theme-heading)]'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
            <Link to="/support" className="btn-secondary flex-1 py-2 text-xs">Help &amp; Language</Link>
            {currentUser ? (
              <button type="button" onClick={() => { logout(); navigate('/'); }} className="btn-secondary flex-1 py-2 text-xs">Sign Out</button>
            ) : (
              <Link to="/login" className="btn-primary flex-1 py-2 text-xs">Sign In</Link>
            )}
          </div>
        </nav>
      )}
    </header>
  );
}
