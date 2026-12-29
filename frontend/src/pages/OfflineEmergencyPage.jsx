import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  CheckCircle2,
  Droplets,
  HeartPulse,
  Lock,
  PhoneCall,
  RefreshCw,
  ShieldAlert,
  Trash2,
  Wifi,
  WifiOff,
  XCircle,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { useI18n } from '../lib/i18n';
import { api } from '../lib/api';
import {
  OFFLINE_INSTRUCTIONS,
  clearOptInEmergencyCard,
  loadOptInEmergencyCard,
  saveOptInEmergencyCard,
} from '../lib/offlineEmergency';
import {
  enqueueOfflineItem,
  flushOfflineQueue,
  loadOfflineQueue,
  removeOfflineItem,
} from '../lib/offlineQueue';

const EMPTY_CARD_FORM = {
  display_name: '',
  blood_group: '',
  allergies: '',
  emergency_contact_name: '',
  emergency_contact_phone: '',
};

const EMPTY_DRAFT = {
  patient_name: '',
  contact_number: '',
  location_label: '',
  category: 'cardiac',
  description: '',
  transport_mode: 'ambulance',
};

export default function OfflineEmergencyPage() {
  const { currentUser, showToast } = useApp();
  const { language, updatePrefs } = useI18n();
  const navigate = useNavigate();

  const [isOnline, setIsOnline] = useState(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true,
  );
  const [savedCard, setSavedCard] = useState(() => loadOptInEmergencyCard());
  const [cardForm, setCardForm] = useState(() => {
    const existing = loadOptInEmergencyCard();
    return existing
      ? {
          display_name: existing.display_name || '',
          blood_group: existing.blood_group || '',
          allergies: existing.allergies || '',
          emergency_contact_name: existing.emergency_contact_name || '',
          emergency_contact_phone: existing.emergency_contact_phone || '',
        }
      : EMPTY_CARD_FORM;
  });
  const [optInConsent, setOptInConsent] = useState(() => Boolean(loadOptInEmergencyCard()));
  const [editingCard, setEditingCard] = useState(() => !loadOptInEmergencyCard());
  const [draft, setDraft] = useState(EMPTY_DRAFT);
  const [queue, setQueue] = useState(() => loadOfflineQueue());
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    const on = () => setIsOnline(true);
    const off = () => setIsOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    return () => {
      window.removeEventListener('online', on);
      window.removeEventListener('offline', off);
    };
  }, []);

  const langKey = OFFLINE_INSTRUCTIONS[language] ? language : 'en';
  const guide = OFFLINE_INSTRUCTIONS[langKey];

  const handlePrefillFromAccount = () => {
    if (!currentUser) return;
    const ec = currentUser.emergency_contacts?.[0] || {};
    setCardForm({
      display_name: currentUser.name || '',
      blood_group: currentUser.blood_group || '',
      allergies: Array.isArray(currentUser.allergies) ? currentUser.allergies.join(', ') : '',
      emergency_contact_name: ec.name || '',
      emergency_contact_phone: ec.phone || '',
    });
    setEditingCard(true);
  };

  const handleSaveCard = (e) => {
    e.preventDefault();
    if (!optInConsent) return;
    const card = saveOptInEmergencyCard(cardForm);
    setSavedCard(card);
    setEditingCard(false);
    showToast('Emergency Card Saved Locally', 'Minimal opt-in card saved on this device only.', 'success');
  };

  const handleDeleteCard = () => {
    clearOptInEmergencyCard();
    setSavedCard(null);
    setCardForm(EMPTY_CARD_FORM);
    setOptInConsent(false);
    setEditingCard(true);
    showToast('Local Card Deleted', 'Removed from this device storage.', 'info');
  };

  const handleSaveDraft = (e) => {
    e.preventDefault();
    const summaryParts = [
      draft.category.toUpperCase(),
      draft.patient_name.trim() || 'Unnamed patient',
      draft.location_label.trim() ? `@ ${draft.location_label.trim()}` : '',
    ].filter(Boolean);
    enqueueOfflineItem({
      entity_type: 'emergency_request_draft',
      summary: summaryParts.join(' · '),
      details: draft,
    });
    setQueue(loadOfflineQueue());
    setDraft(EMPTY_DRAFT);
    showToast(
      'Draft Saved Locally (UNSENT)',
      'Saved on this device only — NOT sent or dispatched. Call 112 for emergencies.',
      'warning',
    );
  };

  const handleSync = async () => {
    if (!isOnline || !currentUser) return;
    setSyncing(true);
    try {
      const updated = await flushOfflineQueue(api.platformSyncOffline);
      setQueue(updated);
      showToast('Ledger Sync Checked', 'Drafts remain NOT dispatched until submitted live.', 'info');
    } finally {
      setSyncing(false);
    }
  };

  const handleDeleteDraft = (key) => {
    setQueue(removeOfflineItem(key));
  };

  const handleOpenInLiveFinder = (item) => {
    navigate('/emergency', {
      state: {
        offlineDraft: item.details || { description: item.summary },
      },
    });
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6 space-y-5">
      {/* Hero with live connectivity status & direct 112 calling */}
      <section className="rounded-2xl bg-red-700 p-5 text-white shadow-md">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2 text-xs font-bold">
              <span className="inline-flex items-center gap-1 rounded-full bg-white/20 px-2.5 py-0.5">
                {isOnline ? <Wifi className="h-3.5 w-3.5" aria-hidden="true" /> : <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />}
                {isOnline ? 'Online · Offline Ready' : 'OFFLINE MODE'}
              </span>
              <span className="text-red-100">PULSEROUTE PWA Emergency Mode</span>
            </div>
            <h1 className="font-display text-2xl font-bold sm:text-3xl">
              Offline Emergency Guidance &amp; Drafts
            </h1>
            <p className="text-xs text-red-100">
              Your phone dialer works without internet. Private medical records are never cached offline.
            </p>
          </div>
          <a
            href="tel:112"
            className="inline-flex min-h-[48px] items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-extrabold text-red-700 shadow hover:bg-red-50"
          >
            <PhoneCall className="h-5 w-5" aria-hidden="true" />
            Call 112 Now
          </a>
        </div>
      </section>

      {/* Honest Offline Capability Strip */}
      <section className="grid gap-3 sm:grid-cols-2 text-xs">
        <div className="rounded-xl border border-emerald-300 bg-emerald-50 p-3.5 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100">
          <div className="flex items-center gap-1.5 font-bold">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            Available Offline
          </div>
          <ul className="mt-1.5 space-y-0.5 list-disc pl-4">
            <li>Direct <strong>112</strong> emergency calling (phone dialer)</li>
            <li>Bundled emergency safety steps (EN / HI / TE)</li>
            <li>Your opt-in minimal Emergency Card on this device</li>
            <li>Saving unsent emergency drafts locally</li>
          </ul>
        </div>
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
          <div className="flex items-center gap-1.5 font-bold">
            <XCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            Requires Internet (Unavailable Offline)
          </div>
          <ul className="mt-1.5 space-y-0.5 list-disc pl-4">
            <li>Live hospital bed capacity &amp; clinical matching</li>
            <li>Submitting requests, ambulance dispatch &amp; routing</li>
            <li>Medical records, lab reports &amp; QR pass lookups</li>
            <li>AI assistant, voice cloud &amp; hospital confirmations</li>
          </ul>
        </div>
      </section>

      {/* Essential Static Emergency Instructions */}
      <section className="card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
            <ShieldAlert className="h-4 w-4 text-red-600" aria-hidden="true" />
            {guide.heading}
          </h2>
          <div className="flex gap-1.5">
            {['en', 'hi', 'te'].map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => updatePrefs({ language: code })}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-bold uppercase ${
                  langKey === code
                    ? 'bg-red-700 text-white'
                    : 'border border-slate-300 text-slate-700 dark:border-slate-600 dark:text-slate-200'
                }`}
              >
                {code}
              </button>
            ))}
          </div>
        </div>
        <p className="text-[11px] text-slate-600 dark:text-slate-300">{guide.note}</p>
        <ol className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3 text-xs">
          {guide.steps.map((s, idx) => (
            <li
              key={idx}
              className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800/80"
            >
              <div className="font-bold text-navy-800">
                {idx + 1}. {s.title}
              </div>
              <p className="mt-1 text-slate-600 dark:text-slate-300">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Opt-In Minimal Emergency Card */}
        <section className="card p-5 lg:col-span-5 space-y-3 h-fit">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-bold text-navy-800">
              <HeartPulse className="h-4 w-4 text-red-600" aria-hidden="true" />
              Opt-In Emergency Card
            </h2>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-700 dark:bg-slate-800 dark:text-slate-200">
              Local Device Only
            </span>
          </div>
          <p className="flex items-start gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
            <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Off by default. Stored unencrypted in this browser only — do not save on shared devices. Never caches full records or reports.
          </p>

          {savedCard && !editingCard ? (
            <div className="space-y-3 rounded-xl border-2 border-red-200 bg-red-50/70 p-4 text-xs text-slate-900 dark:border-red-800 dark:bg-red-950/40 dark:text-slate-100">
              <div className="flex items-center justify-between gap-2">
                <div className="text-base font-bold">{savedCard.display_name || 'Emergency Card'}</div>
                {savedCard.blood_group && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-red-700 px-2.5 py-0.5 text-xs font-extrabold text-white">
                    <Droplets className="h-3 w-3" aria-hidden="true" /> {savedCard.blood_group}
                  </span>
                )}
              </div>
              <div>
                <span className="font-semibold">Allergies:</span> {savedCard.allergies || 'None saved'}
              </div>
              {savedCard.emergency_contact_phone && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white p-2.5 dark:bg-slate-900">
                  <div>
                    <div className="font-bold">{savedCard.emergency_contact_name || 'Emergency Contact'}</div>
                    <div className="text-[11px] text-slate-600 dark:text-slate-300">{savedCard.emergency_contact_phone}</div>
                  </div>
                  <a
                    href={`tel:${savedCard.emergency_contact_phone}`}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-3 py-1.5 text-[11px] font-bold text-white"
                  >
                    <PhoneCall className="h-3 w-3" aria-hidden="true" /> Call
                  </a>
                </div>
              )}
              <div className="text-[10px] text-slate-600 dark:text-slate-300">
                Saved offline: {new Date(savedCard.saved_at).toLocaleString()}
              </div>
              <div className="flex gap-2">
                <button type="button" onClick={() => setEditingCard(true)} className="btn-secondary flex-1 text-xs">
                  Edit Card
                </button>
                <button
                  type="button"
                  onClick={handleDeleteCard}
                  className="btn-secondary border-red-300 text-xs text-red-700 dark:text-red-300"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" /> Delete
                </button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSaveCard} className="space-y-2.5 text-xs">
              {currentUser && (
                <button
                  type="button"
                  onClick={handlePrefillFromAccount}
                  className="btn-secondary w-full text-[11px]"
                >
                  Copy Minimal Fields from My Signed-In Profile
                </button>
              )}
              <input
                className="input-field text-xs"
                placeholder="Display name"
                value={cardForm.display_name}
                onChange={(e) => setCardForm({ ...cardForm, display_name: e.target.value })}
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  className="input-field text-xs"
                  placeholder="Blood group (e.g. B+)"
                  value={cardForm.blood_group}
                  onChange={(e) => setCardForm({ ...cardForm, blood_group: e.target.value })}
                />
                <input
                  className="input-field text-xs"
                  placeholder="Allergies (short)"
                  value={cardForm.allergies}
                  onChange={(e) => setCardForm({ ...cardForm, allergies: e.target.value })}
                />
              </div>
              <input
                className="input-field text-xs"
                placeholder="Emergency contact name"
                value={cardForm.emergency_contact_name}
                onChange={(e) => setCardForm({ ...cardForm, emergency_contact_name: e.target.value })}
              />
              <input
                className="input-field text-xs"
                placeholder="Emergency contact phone"
                value={cardForm.emergency_contact_phone}
                onChange={(e) => setCardForm({ ...cardForm, emergency_contact_phone: e.target.value })}
              />
              <label className="flex items-start gap-2 text-[11px] text-slate-700 dark:text-slate-200">
                <input
                  type="checkbox"
                  checked={optInConsent}
                  onChange={(e) => setOptInConsent(e.target.checked)}
                />
                <span>I opt in to store these minimal emergency details locally on this device for offline viewing.</span>
              </label>
              <div className="flex gap-2">
                <button type="submit" disabled={!optInConsent} className="btn-primary flex-1 text-xs">
                  Save Card on This Device
                </button>
                {savedCard && (
                  <button type="button" onClick={() => setEditingCard(false)} className="btn-secondary text-xs">
                    Cancel
                  </button>
                )}
              </div>
            </form>
          )}
        </section>

        {/* Local Unsent Emergency Drafts */}
        <section className="card p-5 lg:col-span-7 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-navy-800">Offline Emergency Drafts (UNSENT)</h2>
              <p className="text-[11px] text-slate-600 dark:text-slate-300">
                Saved drafts are <strong>never</strong> dispatched or sent to a hospital automatically when connectivity returns.
              </p>
            </div>
            {isOnline && currentUser && queue.length > 0 && (
              <button type="button" disabled={syncing} onClick={handleSync} className="btn-secondary text-[11px]">
                <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} aria-hidden="true" />
                Sync Draft Ledger
              </button>
            )}
          </div>

          <form onSubmit={handleSaveDraft} className="grid gap-2.5 sm:grid-cols-2 text-xs">
            <input
              required
              className="input-field text-xs"
              placeholder="Patient name"
              value={draft.patient_name}
              onChange={(e) => setDraft({ ...draft, patient_name: e.target.value })}
            />
            <input
              required
              className="input-field text-xs"
              placeholder="Callback phone number"
              value={draft.contact_number}
              onChange={(e) => setDraft({ ...draft, contact_number: e.target.value })}
            />
            <input
              className="input-field text-xs"
              placeholder="Location / street / landmark"
              value={draft.location_label}
              onChange={(e) => setDraft({ ...draft, location_label: e.target.value })}
            />
            <select
              className="input-field text-xs"
              value={draft.category}
              onChange={(e) => setDraft({ ...draft, category: e.target.value })}
            >
              <option value="cardiac">Cardiac / Chest Pain</option>
              <option value="trauma">Trauma / Accident</option>
              <option value="breathing">Breathing Difficulty</option>
              <option value="stroke">Stroke Signs</option>
              <option value="maternity">Maternity</option>
              <option value="burns">Burns</option>
              <option value="other">Other Emergency</option>
            </select>
            <textarea
              rows={2}
              className="input-field text-xs sm:col-span-2"
              placeholder="Brief notes / symptom start time (saved locally only, NOT sent)…"
              value={draft.description}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })}
            />
            <button type="submit" className="btn-emergency sm:col-span-2 text-xs">
              Save Draft Locally — OFFLINE / UNSENT
            </button>
          </form>

          <div className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-700 text-xs">
            <div className="font-semibold text-navy-800">Saved Local Drafts ({queue.length})</div>
            {queue.length === 0 ? (
              <p className="text-slate-500">No unsent offline drafts stored on this device.</p>
            ) : (
              queue.map((item) => (
                <div
                  key={item.idempotency_key}
                  className="rounded-xl border border-amber-300 bg-amber-50/70 p-3 space-y-2 dark:border-amber-800 dark:bg-amber-950/30"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="font-bold text-navy-800">{item.summary}</div>
                      <div className="text-[11px] text-slate-600 dark:text-slate-300">
                        {item.note} · {new Date(item.created_at).toLocaleString()}
                      </div>
                    </div>
                    <span className="rounded-full border border-amber-500 bg-amber-200 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-950">
                      {item.sync_status === 'queued_offline' ? 'OFFLINE · UNSENT' : 'LEDGER ONLY · NOT DISPATCHED'}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {isOnline && item.entity_type === 'emergency_request_draft' && (
                      <button
                        type="button"
                        onClick={() => handleOpenInLiveFinder(item)}
                        className="btn-primary px-3 py-1 text-[11px]"
                      >
                        Review in Live Emergency Finder
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleDeleteDraft(item.idempotency_key)}
                      className="btn-secondary px-2.5 py-1 text-[11px] text-red-700 dark:text-red-300"
                    >
                      <Trash2 className="h-3 w-3" aria-hidden="true" /> Delete
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="flex flex-wrap justify-between gap-2 border-t border-slate-200 pt-3 text-[11px] text-slate-600 dark:border-slate-700 dark:text-slate-300">
            <Link to="/emergency" className="font-semibold underline">
              {isOnline ? 'Go to Live Emergency Finder →' : 'View Cached Emergency Form →'}
            </Link>
            <Link to="/support" className="font-semibold underline">
              Support &amp; Language Settings →
            </Link>
          </div>
        </section>
      </div>
    </div>
  );
}
