import React, { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  Ambulance,
  UserRound,
  Users,
  Building2,
  Stethoscope,
  Shield,
  Lock,
  Mail,
  UserPlus,
  LogIn,
  ShieldAlert,
  ShieldCheck,
  CheckCircle2,
} from 'lucide-react';
import PulseRouteLogo from '../components/PulseRouteLogo';
import AccessibleTabs from '../components/AccessibleTabs';
import { useApp } from '../context/AppContext';
import { api } from '../lib/api';

const ROLE_HOME_BY_ROLE = {
  patient: '/patient',
  hospital_admin: '/hospital-portal',
  ambulance_operator: '/ambulance',
  doctor: '/doctors',
  platform_admin: '/admin',
};

// Public synthetic showcase accounts ONLY (seeded by backend/scripts/build_demo_showcase.py).
// Passwords are ONLY autofilled after live GET /api/health strictly confirms:
// status === 'ok', public_demo_mode === true, read_only === true, demo_mode === true, storage_backend === 'json'.
const SHOWCASE_ROLE_CARDS = [
  {
    id: 'patient',
    role: 'patient',
    title: 'Patient',
    persona: 'Meera Nair',
    email: 'meera@showcase.demo',
    demoPass: 'MeeraDemo!2026',
    home: '/patient',
    icon: UserRound,
    color: 'border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text',
    desc: 'Requests, reports, prescriptions, diet & QR pass.',
  },
  {
    id: 'family',
    role: 'patient',
    title: 'Consented Family',
    persona: 'Arjun Nair',
    email: 'arjun@showcase.demo',
    demoPass: 'ArjunDemo!2026',
    home: '/family',
    icon: Users,
    color: 'border-domain-family-border bg-domain-family-soft text-domain-family-text',
    desc: 'Shared status & consent-gated tracking view.',
  },
  {
    id: 'hospital_admin',
    role: 'hospital_admin',
    title: 'Hospital Admin',
    persona: 'Apollo Jubilee Hills',
    email: 'hospital@showcase.demo',
    demoPass: 'HospDemo!2026',
    home: '/hospital-portal',
    icon: Building2,
    color: 'border-domain-capacity-border bg-domain-capacity-soft text-domain-capacity-text',
    desc: 'Pending requests, beds, ICU/ER & handovers.',
  },
  {
    id: 'ambulance_operator',
    role: 'ambulance_operator',
    title: 'Ambulance Operator',
    persona: 'Demo EMS Fleet',
    email: 'operator@showcase.demo',
    demoPass: 'OpDemo!2026',
    home: '/ambulance',
    icon: Ambulance,
    color: 'border-domain-route-border bg-domain-route-soft text-domain-route-text',
    desc: 'Simulated units, dispatch stages & GPS marker.',
  },
  {
    id: 'doctor',
    role: 'doctor',
    title: 'Doctor',
    persona: 'Dr. Kavya Reddy',
    email: 'doctor@showcase.demo',
    demoPass: 'DocDemo!2026',
    home: '/doctors',
    icon: Stethoscope,
    color: 'border-domain-doctor-border bg-domain-doctor-soft text-domain-doctor-text',
    desc: 'Rosters, consultations & follow-up schedule.',
  },
  {
    id: 'platform_admin',
    role: 'platform_admin',
    title: 'Platform Admin',
    persona: 'System Overview',
    email: 'admin@showcase.demo',
    demoPass: 'AdminDemo!2026',
    home: '/admin',
    icon: Shield,
    color: 'border-slate-300 bg-slate-100 text-navy-800',
    desc: 'Network capacity & sanitized audit log review.',
  },
];

// Local writable JSON dev fallback emails (never autofills passwords).
const DEV_EMAIL_MAP = {
  patient: 'patient@pulseroute.demo',
  family: 'sample-patient-2@pulseroute.demo',
  hospital_admin: 'hospital@pulseroute.demo',
  ambulance_operator: 'operator@showcase.demo',
  doctor: 'doctor@pulseroute.demo',
  platform_admin: 'admin@pulseroute.demo',
};

function isConfirmedPublicReadOnly(health) {
  return (
    Boolean(health) &&
    health.status === 'ok' &&
    health.public_demo_mode === true &&
    health.read_only === true &&
    health.demo_mode === true &&
    health.storage_backend === 'json'
  );
}

export default function LoginPage() {
  const { loginWithEmail, registerPatient, store } = useApp();
  const [healthState, setHealthState] = useState({ status: 'checking', data: null });
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [selectedCardId, setSelectedCardId] = useState(null);
  const [regName, setRegName] = useState('');
  const [regPhone, setRegPhone] = useState('');
  const [regAge, setRegAge] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  // Confirm backend mode directly from GET /api/health before enabling any credential autofill.
  useEffect(() => {
    let active = true;
    api
      .health()
      .then((data) => {
        if (!active) return;
        setHealthState({ status: 'ready', data });
      })
      .catch(() => {
        if (!active) return;
        setHealthState({ status: 'error', data: null });
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (location.hash === '#demo-roles') {
      const el = document.getElementById('demo-roles');
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [location.hash, healthState.status]);

  const publicReadOnlyConfirmed =
    healthState.status === 'ready' && isConfirmedPublicReadOnly(healthState.data);

  const isLocalJsonDemo =
    healthState.status === 'ready' &&
    healthState.data?.status === 'ok' &&
    healthState.data?.storage_backend === 'json' &&
    healthState.data?.demo_mode === true &&
    healthState.data?.public_demo_mode !== true;

  const isPostgres =
    healthState.data?.storage_backend === 'postgres' ||
    store?.meta?.storage_backend === 'postgres';

  const isShowcaseDataset = store?.meta?.showcase === 'connected_journey_demo';

  // Show the 6 compact role cards only in confirmed public read-only showcase or local JSON demo mode.
  const showDemoCards = !isPostgres && (publicReadOnlyConfirmed || isLocalJsonDemo);

  const roleCards = SHOWCASE_ROLE_CARDS.map((card) => {
    if (publicReadOnlyConfirmed || isShowcaseDataset) {
      return card;
    }
    return {
      ...card,
      email: DEV_EMAIL_MAP[card.id] || card.email,
      demoPass: null,
    };
  });

  const handleSelectRoleCard = (card) => {
    setMode('login');
    setError('');
    setSelectedCardId(card.id);
    setEmail(card.email);

    if (publicReadOnlyConfirmed && card.demoPass) {
      // Autofill synthetic showcase credentials ONLY after backend confirmed public read-only mode.
      // Does NOT auto-submit or bypass Argon2id / CSRF / rate-limit / HttpOnly cookie authentication.
      setPassword(card.demoPass);
      requestAnimationFrame(() => {
        document.getElementById('login-submit-btn')?.focus();
      });
    } else {
      setPassword('');
      requestAnimationFrame(() => {
        document.getElementById('login-password')?.focus();
      });
    }
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setError('');
    if (!email.trim() || !password) {
      setError('Both email and password are required.');
      return;
    }
    setSubmitting(true);
    try {
      const normalizedEmail = email.trim().toLowerCase();
      const user = await loginWithEmail(normalizedEmail, password);
      const isFamilyDemoAccount = user.email?.toLowerCase() === 'arjun@showcase.demo';
      const target = isFamilyDemoAccount
        ? '/family'
        : ROLE_HOME_BY_ROLE[user.role] || '/patient';
      navigate(target);
    } catch (err) {
      setError(err.message || 'Sign-in failed. Please check your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setError('');
    if (publicReadOnlyConfirmed) {
      setError(
        'Self-registration is disabled in the public read-only showcase. Select a synthetic role card and sign in normally.'
      );
      return;
    }
    if (regName.trim().length < 2) {
      setError('Please enter your full name.');
      return;
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    setSubmitting(true);
    try {
      await registerPatient({
        name: regName.trim(),
        email: email.trim(),
        password,
        phone: regPhone.trim(),
        age: regAge ? Number(regAge) : null,
      });
      navigate('/patient');
    } catch (err) {
      setError(err.message || 'Registration failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <div className="mb-6">
        <PulseRouteLogo size="md" showTagline />
        <h1 className="mt-4 font-display text-3xl font-bold text-navy-800">
          {mode === 'login' ? 'Secure Sign-In' : 'Create Patient Account'}
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Authentication is verified server-side with Argon2id password hashing and HttpOnly session cookies.
        </p>
      </div>

      {publicReadOnlyConfirmed && (
        <div
          role="note"
          className="mb-6 flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-relaxed text-amber-900"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
          <div>
            <strong>Public Read-Only Showcase — Synthetic Data Only.</strong> Do not enter real personal or medical details. Selecting a role card below autofills only its synthetic showcase credentials; you still sign in through normal server verification. Writes, uploads, self-registration, live ambulance dispatch, and external SMS/WhatsApp/video are disabled. Call <strong>112</strong> for real emergencies.
          </div>
        </div>
      )}

      <div className={showDemoCards ? 'grid gap-6 lg:grid-cols-12' : 'mx-auto max-w-lg'}>
        {/* Login / Registration Card */}
        <div className={showDemoCards ? 'card p-6 lg:col-span-5' : 'card p-6'}>
          <AccessibleTabs
            tabs={[
              { id: 'login', label: 'Sign In', icon: LogIn },
              { id: 'register', label: 'Patient Sign Up', icon: UserPlus },
            ]}
            activeId={mode}
            onChange={(next) => {
              setMode(next);
              setError('');
              if (next === 'register') {
                setPassword('');
                setSelectedCardId(null);
              }
            }}
            ariaLabel="Authentication mode"
            idPrefix="auth"
            variant="segmented"
            className="mb-5"
          />

          {mode === 'login' ? (
            <form role="tabpanel" id="auth-panel-login" aria-labelledby="auth-tab-login" onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="label-text" htmlFor="login-email">Email Address</label>
                <div className="relative">
                  <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" aria-hidden="true" />
                  <input
                    id="login-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => {
                      setEmail(e.target.value);
                      setSelectedCardId(null);
                    }}
                    className="input-field pl-9"
                    placeholder="you@example.com"
                  />
                </div>
              </div>

              <div>
                <label className="label-text" htmlFor="login-password">Password</label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" aria-hidden="true" />
                  <input
                    id="login-password"
                    type="password"
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="input-field pl-9"
                    placeholder="Enter your password"
                  />
                </div>
              </div>

              {selectedCardId && publicReadOnlyConfirmed && (
                <div className="flex items-center gap-1.5 rounded-xl border border-domain-hospital-border bg-domain-hospital-soft px-3 py-2 text-[11px] font-medium text-domain-hospital-text">
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Synthetic showcase credentials filled. Click <strong>Sign In Securely</strong> to authenticate.</span>
                </div>
              )}

              {error && (
                <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
                  {error}
                </div>
              )}

              <button id="login-submit-btn" type="submit" disabled={submitting} className="btn-primary w-full">
                {submitting ? 'Verifying…' : 'Sign In Securely'}
              </button>
            </form>
          ) : (
            <form role="tabpanel" id="auth-panel-register" aria-labelledby="auth-tab-register" onSubmit={handleRegister} className="space-y-3.5">
              {publicReadOnlyConfirmed && (
                <div role="note" className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs text-amber-900">
                  Self-registration is disabled in public read-only mode to prevent real personal or medical data entry. Use a synthetic role card to explore.
                </div>
              )}
              <div>
                <label className="label-text" htmlFor="reg-name">Full Name</label>
                <input
                  id="reg-name"
                  required
                  disabled={publicReadOnlyConfirmed}
                  value={regName}
                  onChange={(e) => setRegName(e.target.value)}
                  className="input-field"
                  placeholder="Your full name"
                />
              </div>
              <div>
                <label className="label-text" htmlFor="reg-email">Email Address</label>
                <input
                  id="reg-email"
                  type="email"
                  required
                  disabled={publicReadOnlyConfirmed}
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="input-field"
                  placeholder="you@example.com"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="label-text" htmlFor="reg-phone">Phone (Optional)</label>
                  <input
                    id="reg-phone"
                    disabled={publicReadOnlyConfirmed}
                    value={regPhone}
                    onChange={(e) => setRegPhone(e.target.value)}
                    className="input-field"
                    placeholder="+91 ..."
                  />
                </div>
                <div>
                  <label className="label-text" htmlFor="reg-age">Age (Optional)</label>
                  <input
                    id="reg-age"
                    type="number"
                    min={0}
                    max={120}
                    disabled={publicReadOnlyConfirmed}
                    value={regAge}
                    onChange={(e) => setRegAge(e.target.value)}
                    className="input-field"
                    placeholder="Age"
                  />
                </div>
              </div>
              <div>
                <label className="label-text" htmlFor="reg-password">Password (min 8 chars) *</label>
                <input
                  id="reg-password"
                  type="password"
                  required
                  disabled={publicReadOnlyConfirmed}
                  aria-required="true"
                  aria-describedby="reg-password-hint"
                  minLength={8}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="input-field"
                  placeholder="At least 8 characters"
                />
                <p id="reg-password-hint" className="mt-1 text-[11px] text-slate-500">Use at least 8 characters with a mix of letters and numbers.</p>
              </div>

              {error && (
                <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
                  {error}
                </div>
              )}

              <button type="submit" disabled={submitting || publicReadOnlyConfirmed} className="btn-teal w-full">
                {submitting ? 'Creating Account…' : 'Create Patient Account'}
              </button>
              <p className="text-[11px] text-slate-500">
                Self-registration strictly creates a least-privilege <strong>Patient</strong> account. Hospital and Doctor accounts require administrative onboarding.
              </p>
            </form>
          )}

          <div className="mt-5 flex items-start gap-2 rounded-xl border border-sky-200 bg-sky-50 p-3 text-[11px] leading-relaxed text-sky-900">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-medical" aria-hidden="true" />
            <span>
              <strong>Session Privacy:</strong> Tokens are issued in <code>HttpOnly</code> cookies and are never stored in <code>localStorage</code> or exposed to JavaScript. Sensitive medical data is never cached unencrypted in browser storage.
            </span>
          </div>

          {!isPostgres && healthState.status === 'checking' && (
            <p className="mt-3 text-center text-[11px] text-slate-500">
              Checking backend mode before enabling demo role options…
            </p>
          )}
        </div>

        {/* Six Compact Demo Role-Selection Cards — strictly hidden in PostgreSQL / non-demo modes */}
        {showDemoCards && (
          <section id="demo-roles" aria-label="Synthetic demo role selection" className="lg:col-span-7 scroll-mt-24">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-navy-800">
                  {publicReadOnlyConfirmed
                    ? 'Explore Synthetic Showcase Roles'
                    : 'Local Development Sandbox Accounts'}
                </h2>
                <p className="text-[11px] text-slate-600">
                  {publicReadOnlyConfirmed
                    ? 'Confirmed public read-only mode. Select a role to autofill synthetic credentials — normal sign-in still runs.'
                    : 'Local JSON mode detected. Click to prefill email only — enter the account password manually.'}
                </p>
              </div>
              <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                {publicReadOnlyConfirmed ? 'Read-Only · Synthetic Only' : 'Password required'}
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              {roleCards.map((card) => {
                const isSelected = selectedCardId === card.id;
                return (
                  <button
                    key={card.id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => handleSelectRoleCard(card)}
                    className={`card-hover flex flex-col items-start rounded-2xl p-3.5 text-left transition ${
                      isSelected ? 'ring-2 ring-[var(--pr-theme-focus)] ring-offset-1' : ''
                    }`}
                  >
                    <div className="flex w-full items-center gap-2.5">
                      <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${card.color}`}>
                        <card.icon className="h-4 w-4" aria-hidden="true" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-1">
                          <h3 className="truncate text-xs font-bold text-navy-800">{card.title}</h3>
                          <span className="shrink-0 font-mono text-[10px] text-slate-500">{card.home}</span>
                        </div>
                        <p className="truncate text-[11px] font-medium text-slate-500">{card.persona}</p>
                      </div>
                    </div>
                    <p className="mt-2 line-clamp-2 text-[11px] leading-snug text-slate-600">{card.desc}</p>
                    <div className="mt-2.5 flex w-full items-center justify-between gap-2 border-t border-slate-100 pt-2 text-[11px]">
                      <span className="truncate font-mono text-slate-600">{card.email}</span>
                      <span className="shrink-0 font-semibold text-medical">
                        {publicReadOnlyConfirmed ? 'Autofill →' : 'Prefill →'}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-[11px] leading-relaxed text-slate-600">
              <strong>Demo limitations:</strong> Hospital beds, doctors, ambulance tracking, ETAs, and reports are synthetic and simulated. No live dispatch, real clinical records, SMS, WhatsApp, or video calls are connected.
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
