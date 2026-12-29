import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Ambulance,
  UserRound,
  Building2,
  Stethoscope,
  Shield,
  Lock,
  Mail,
  UserPlus,
  LogIn,
  ShieldCheck,
} from 'lucide-react';
import PulseRouteLogo from '../components/PulseRouteLogo';
import AccessibleTabs from '../components/AccessibleTabs';
import { useApp } from '../context/AppContext';

const ROLE_HINTS = [
  {
    role: 'patient',
    title: 'Patient / Bystander',
    email: 'patient@pulseroute.demo',
    home: '/patient',
    icon: UserRound,
    color: 'border-teal-200 bg-tealcare-soft/50 text-teal-800',
    desc: 'Submit emergency requests, view saved hospitals, and manage your medical profile.',
  },
  {
    role: 'hospital_admin',
    title: 'Hospital Administrator',
    email: 'hospital@pulseroute.demo',
    home: '/hospital-portal',
    icon: Building2,
    color: 'border-sky-200 bg-medical-soft/70 text-medical',
    desc: 'Update beds, ICU, ER bays & equipment. Accept or reject requests for your assigned hospital.',
  },
  {
    role: 'ambulance_operator',
    title: 'Ambulance Operator (Demo)',
    email: 'operator@showcase.demo',
    home: '/ambulance',
    icon: Ambulance,
    color: 'border-amber-200 bg-amber-50/80 text-amber-900',
    desc: 'Assign simulated fleet units, advance dispatch stages & move simulated GPS markers (not live dispatch).',
  },
  {
    role: 'doctor',
    title: 'Doctor',
    email: 'doctor@pulseroute.demo',
    home: '/doctors',
    icon: Stethoscope,
    color: 'border-indigo-200 bg-indigo-50/70 text-indigo-800',
    desc: 'Review affiliated doctor rosters, consultations, and follow-up schedules.',
  },
  {
    role: 'platform_admin',
    title: 'Platform Administrator',
    email: 'admin@pulseroute.demo',
    home: '/admin',
    icon: Shield,
    color: 'border-slate-300 bg-slate-100 text-navy-800',
    desc: 'Monitor network-wide capacity and review sanitized audit logs.',
  },
];

export default function LoginPage() {
  const { loginWithEmail, registerPatient, store } = useApp();
  const showDemoCards =
    store?.meta?.storage_backend === 'json' && store?.meta?.demo_mode === true;
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [regName, setRegName] = useState('');
  const [regPhone, setRegPhone] = useState('');
  const [regAge, setRegAge] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();

  const handlePrefillEmail = (hint) => {
    setMode('login');
    setEmail(hint.email);
    setPassword('');
    setError('');
    document.getElementById('login-password')?.focus();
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
      const user = await loginWithEmail(email.trim(), password);
      const target = ROLE_HINTS.find((r) => r.role === user.role)?.home || '/patient';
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
    <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
      <div className="mb-8">
        <PulseRouteLogo size="md" showTagline />
        <h1 className="mt-5 font-display text-3xl font-bold text-navy-800">
          {mode === 'login' ? 'Secure Sign-In' : 'Create Patient Account'}
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Authentication is verified server-side with Argon2id password hashing and HttpOnly session cookies.
        </p>
      </div>

      <div className={showDemoCards ? 'grid gap-8 lg:grid-cols-12' : 'mx-auto max-w-lg'}>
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
              if (next === 'register') setPassword('');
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
                  <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                  <input
                    id="login-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="input-field pl-9"
                    placeholder="you@example.com"
                  />
                </div>
              </div>

              <div>
                <label className="label-text" htmlFor="login-password">Password</label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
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

              {error && (
                <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
                  {error}
                </div>
              )}

              <button type="submit" disabled={submitting} className="btn-primary w-full">
                {submitting ? 'Verifying…' : 'Sign In Securely'}
              </button>
            </form>
          ) : (
            <form role="tabpanel" id="auth-panel-register" aria-labelledby="auth-tab-register" onSubmit={handleRegister} className="space-y-3.5">
              <div>
                <label className="label-text" htmlFor="reg-name">Full Name</label>
                <input
                  id="reg-name"
                  required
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

              <button type="submit" disabled={submitting} className="btn-teal w-full">
                {submitting ? 'Creating Account…' : 'Create Patient Account'}
              </button>
              <p className="text-[11px] text-slate-500">
                Self-registration strictly creates a least-privilege <strong>Patient</strong> account. Hospital and Doctor accounts require administrative onboarding.
              </p>
            </form>
          )}

          <div className="mt-5 flex items-start gap-2 rounded-xl border border-sky-200 bg-sky-50 p-3 text-[11px] leading-relaxed text-sky-900">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-medical" />
            <span>
              <strong>Session Privacy:</strong> Tokens are issued in <code>HttpOnly</code> cookies and are never stored in <code>localStorage</code> or exposed to JavaScript. Sensitive medical data is never cached unencrypted in browser storage.
            </span>
          </div>
        </div>

        {/* Sandbox Reference Directory — hidden in PostgreSQL mode */}
        {showDemoCards && (
        <div className="lg:col-span-7">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-navy-800">Local Development Sandbox Accounts</h2>
            <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
              Password required — no passwordless login
            </span>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {ROLE_HINTS.map((hint) => (
              <button
                key={hint.role}
                type="button"
                onClick={() => handlePrefillEmail(hint)}
                className="card-hover flex flex-col items-start p-5 text-left"
              >
                <div className={`flex h-10 w-10 items-center justify-center rounded-xl border ${hint.color}`}>
                  <hint.icon className="h-5 w-5" />
                </div>
                <h3 className="mt-3 text-sm font-bold text-navy-800">{hint.title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">{hint.desc}</p>
                <div className="mt-3 w-full border-t border-slate-100 pt-2.5 text-[11px]">
                  <span className="font-mono text-slate-600">{hint.email}</span>
                  <span className="mt-1 block font-semibold text-medical">Click to prefill email →</span>
                </div>
              </button>
            ))}
          </div>
        </div>
        )}
      </div>
    </div>
  );
}
