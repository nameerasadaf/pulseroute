import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bell,
  Bot,
  Globe,
  HelpCircle,
  MessageSquare,
  RefreshCw,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { api } from '../lib/api';
import { useApp } from '../context/AppContext';
import { useI18n } from '../lib/i18n';
import { enqueueOfflineItem, flushOfflineQueue, loadOfflineQueue, removeOfflineItem } from '../lib/offlineQueue';
import AccessibleTabs from '../components/AccessibleTabs';

export default function SupportHubPage() {
  const { currentUser, showToast } = useApp();
  const { language, fontScale, highContrast, reducedMotion, updatePrefs, t } = useI18n();
  const [tab, setTab] = useState('assistant');
  const [chatInput, setChatInput] = useState('');
  const [messages, setMessages] = useState([]);
  const [faq, setFaq] = useState([]);
  const [faqQ, setFaqQ] = useState('');
  const [reminders, setReminders] = useState([]);
  const [waState, setWaState] = useState(null);
  const [waCats, setWaCats] = useState({ emergency_status: false, hospital_admission: false, appointment_reminders: false });
  const [waPhone, setWaPhone] = useState('');
  const [waTestCat, setWaTestCat] = useState('emergency_status');
  const [waSending, setWaSending] = useState(false);
  const [waManualCat, setWaManualCat] = useState('emergency_status');
  const [waManualPhone, setWaManualPhone] = useState('');
  const [feedback, setFeedback] = useState({ rating: 5, comment: '', is_safety_flag: false, target_type: 'platform' });
  const [fbList, setFbList] = useState([]);
  const [offlineQueue, setOfflineQueue] = useState(() => loadOfflineQueue());
  const [queueText, setQueueText] = useState('');
  const [isOnline, setIsOnline] = useState(() => typeof navigator !== 'undefined' ? navigator.onLine : true);

  useEffect(() => {
    const on = () => setIsOnline(true);
    const off = () => setIsOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off); };
  }, []);

  const loadData = useCallback(async () => {
    try {
      const hRes = await api.platformHelp(language, faqQ);
      setFaq(hRes.faq || []);
      if (currentUser) {
        const [remRes, waRes, fbRes] = await Promise.all([
          api.platformReminders(),
          api.platformWhatsappReadiness(),
          api.platformListFeedback(),
        ]);
        setReminders(remRes.reminders || []);
        setWaState(waRes);
        setWaCats(
          waRes?.binding?.category_prefs || {
            emergency_status: false,
            hospital_admission: false,
            appointment_reminders: false,
          }
        );
        setFbList(fbRes.feedback || []);
      }
    } catch {}
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentUser, language, faqQ]);

  useEffect(() => { loadData(); }, [loadData]);

  const handleAsk = async (e) => {
    e.preventDefault();
    if (!chatInput.trim()) return;
    const text = chatInput.trim();
    setChatInput('');
    setMessages((prev) => [...prev, { role: 'user', text }]);
    try {
      const res = await api.platformAssistant({ message: text, language });
      setMessages((prev) => [...prev, { role: 'bot', text: res.reply, route: res.suggested_route, call112: res.call_112 }]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: 'bot', text: err.message || 'Assistant unavailable offline. Call 112 for emergencies.', call112: true }]);
    }
  };

  const handleSavePrefs = async (patch) => {
    updatePrefs(patch);
    if (currentUser) {
      try {
        await api.platformUpdatePrefs({
          preferred_language: patch.language ?? language,
          font_scale: patch.fontScale ?? fontScale,
          high_contrast: patch.highContrast ?? highContrast,
          reduced_motion: patch.reducedMotion ?? reducedMotion,
        });
        showToast('Preferences Saved', 'Synced to your account.', 'success');
      } catch {}
    }
  };

  const tabs = [
    { id: 'assistant', label: 'AI Nav Assistant', icon: Bot, domain: 'hospital' },
    { id: 'prefs', label: 'Language & A11y', icon: Globe, domain: 'records' },
    { id: 'reminders', label: 'Reminders & WhatsApp', icon: Bell, domain: 'route' },
    { id: 'offline', label: 'Offline Queue', icon: isOnline ? Wifi : WifiOff, domain: 'capacity' },
    { id: 'help', label: 'Help & Feedback', icon: HelpCircle, domain: 'afford' },
  ];

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="badge border border-domain-hospital-border bg-domain-hospital-soft text-domain-hospital-text">
            {isOnline ? 'Online' : 'Offline Mode'}
          </span>
          <h1 className="mt-2 font-display text-3xl font-bold text-navy-800">{t('support_title')}</h1>
          <p className="mt-1 text-xs text-slate-600">{t('brand_tagline')}</p>
        </div>
        <a href="tel:112" className="btn-emergency text-xs">{t('call_112')}</a>
      </div>

      <AccessibleTabs tabs={tabs} activeId={tab} onChange={setTab} ariaLabel="Support and preferences sections" idPrefix="sup" />

      {tab === 'assistant' && (
        <section className="card p-5 space-y-4">
          <div className="rounded-lg border border-domain-route-border bg-domain-route-soft px-3 py-2 text-xs text-domain-route-text">
            Platform navigation assistant only — <strong>no medical diagnosis, prescriptions, or dosage advice</strong>. Call 112 for emergencies.
          </div>
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {messages.length === 0 && (
              <p className="text-xs text-slate-500">Ask about booking, Family Circle, Care Hub, Services, or emergencies in English, Hindi, or Telugu.</p>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`rounded-xl p-3 text-xs ${m.role === 'user' ? 'ml-auto max-w-md bg-domain-hospital-soft text-navy-900' : 'max-w-lg border bg-slate-50 text-navy-800'}`}>
                <div>{m.text}</div>
                <div className="mt-1.5 flex gap-2">
                  {m.call112 && <a href="tel:112" className="btn-emergency px-2.5 py-1 text-[10px]">Call 112</a>}
                  {m.route && <Link to={m.route} className="btn-secondary px-2.5 py-1 text-[10px]">Open {m.route}</Link>}
                </div>
              </div>
            ))}
          </div>
          <form onSubmit={handleAsk} className="flex gap-2">
            <input className="input-field flex-1 text-xs" placeholder="Ask how to navigate PULSEROUTE…" value={chatInput} onChange={(e) => setChatInput(e.target.value)} />
            <button type="submit" className="btn-primary text-xs">Ask</button>
          </form>
        </section>
      )}

      {tab === 'prefs' && (
        <section className="card max-w-2xl p-6 space-y-4 text-xs">
          <h2 className="text-base font-bold text-navy-800">Language &amp; Accessibility Preferences</h2>
          <div className="flex flex-wrap gap-2">
            {[{ code: 'en', label: 'English' }, { code: 'hi', label: 'हिन्दी (Hindi)' }, { code: 'te', label: 'తెలుగు (Telugu)' }].map((l) => (
              <button
                key={l.code}
                type="button"
                onClick={() => handleSavePrefs({ language: l.code })}
                className={language === l.code ? 'btn-primary px-4 py-2 text-xs' : 'btn-secondary px-4 py-2 text-xs'}
              >
                {l.label}
              </button>
            ))}
          </div>
          <div>
            <label htmlFor="a11y-scale" className="label-text">Text Size: {Math.round(fontScale * 100)}%</label>
            <input
              id="a11y-scale"
              type="range"
              min="0.9"
              max="1.4"
              step="0.05"
              value={fontScale}
              onChange={(e) => handleSavePrefs({ fontScale: Number(e.target.value) })}
              className="w-full"
            />
          </div>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={highContrast} onChange={(e) => handleSavePrefs({ highContrast: e.target.checked })} />
            <span>High Contrast Mode</span>
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={reducedMotion} onChange={(e) => handleSavePrefs({ reducedMotion: e.target.checked })} />
            <span>Reduce Motion / Animations</span>
          </label>
        </section>
      )}

      {tab === 'reminders' && (
        <div className="grid gap-5 md:grid-cols-2 text-xs">
          <section className="card p-5 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Internal Reminders (In-App Only)</h2>
            {!currentUser ? <Link to="/login" className="btn-primary text-xs">Sign In</Link> : reminders.length === 0 ? (
              <p className="text-slate-500">No upcoming appointment or medication reminders yet.</p>
            ) : reminders.map((r) => (
              <div key={r.id} className="rounded-lg border bg-slate-50 p-3">
                <div className="font-bold text-navy-800">{r.title}</div>
                <div className="text-slate-600">{r.when} · In-app only (no external SMS/WhatsApp sent)</div>
              </div>
            ))}
          </section>
          <section className="card p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-navy-800">Meta WhatsApp Cloud API</h2>
              <span
                className={`badge border text-[10px] font-bold ${
                  waState?.connected
                    ? 'border-emerald-300 bg-emerald-100 text-emerald-900'
                    : 'border-slate-300 bg-slate-100 text-slate-700'
                }`}
              >
                {waState?.status_label || 'NOT CONNECTED'}
              </span>
            </div>
            <p className="text-slate-600">
              {waState?.connected
                ? 'Backend test/Cloud API configured. Generic, zero-PHI status updates only — messages count as sent only after Meta confirms a message ID.'
                : 'External Meta WhatsApp Cloud API credentials are not enabled on the backend yet. No messages will be sent or reported as delivered.'}
            </p>
            {waState?.template_preview && (
              <div className="rounded-lg border bg-slate-50 p-2.5 text-[11px] text-slate-700">
                <strong>Generic Message Preview (Zero PHI):</strong> {waState.template_preview}
              </div>
            )}
            {currentUser && (
              <div className="space-y-2">
                <div>
                  <label htmlFor="wa-phone" className="label-text">Recipient WhatsApp Number (international format)</label>
                  <input
                    id="wa-phone"
                    type="tel"
                    className="input-field text-xs"
                    placeholder={waState?.binding?.recipient_masked ? `Saved: ${waState.binding.recipient_masked} (enter to change)` : '+919876543210'}
                    value={waPhone}
                    onChange={(e) => setWaPhone(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  {[
                    ['emergency_status', 'Emergency status updates'],
                    ['hospital_admission', 'Hospital admission updates'],
                    ['appointment_reminders', 'Appointment reminders'],
                  ].map(([k, lbl]) => (
                    <label key={k} className="flex items-center gap-2">
                      <input type="checkbox" checked={Boolean(waCats[k])} onChange={(e) => setWaCats({ ...waCats, [k]: e.target.checked })} />
                      <span>{lbl}</span>
                    </label>
                  ))}
                </div>
                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        await api.platformSaveWhatsappPrefs({
                          consent_opt_in: Object.values(waCats).some(Boolean),
                          phone_number: waPhone.trim() || undefined,
                          category_prefs: waCats,
                        });
                        setWaPhone('');
                        showToast('WhatsApp Consent Saved', 'Stored on backend with consent audit record.', 'success');
                        loadData();
                      } catch (err) {
                        showToast('Could Not Save', err.message, 'warning');
                      }
                    }}
                    className="btn-secondary text-xs"
                  >
                    Save Consent &amp; Number
                  </button>
                </div>

                <div className="mt-3 space-y-2 border-t border-slate-200 pt-3">
                  <div className="font-semibold text-navy-800">Send Generic Test Notification</div>
                  <div className="flex flex-wrap gap-2">
                    <select className="input-field flex-1 text-xs" value={waTestCat} onChange={(e) => setWaTestCat(e.target.value)}>
                      <option value="emergency_status">Emergency Status</option>
                      <option value="hospital_admission">Hospital Admission</option>
                      <option value="appointment_reminders">Appointment Reminder</option>
                    </select>
                    <button
                      type="button"
                      disabled={waSending}
                      onClick={async () => {
                        setWaSending(true);
                        try {
                          const res = await api.platformSendWhatsappTest(waTestCat);
                          const st = res?.delivery?.delivery_status || 'unknown';
                          showToast(
                            st === 'accepted_by_provider' ? 'Accepted by Meta Cloud API' : `Not Sent (${st})`,
                            res?.delivery?.error || `Message ID: ${res?.delivery?.provider_message_id}`,
                            st === 'accepted_by_provider' ? 'success' : 'warning',
                          );
                          loadData();
                        } catch (err) {
                          showToast('WhatsApp Test Blocked', err.message, 'warning');
                        } finally {
                          setWaSending(false);
                        }
                      }}
                      className="btn-primary text-xs"
                    >
                      {waSending ? 'Sending…' : 'Send Test'}
                    </button>
                  </div>
                </div>

                {(waState?.recent_deliveries || []).length > 0 && (
                  <div className="mt-3 space-y-1.5 border-t border-slate-200 pt-3">
                    <div className="font-semibold text-navy-800">Verified Delivery Log</div>
                    {waState.recent_deliveries.slice(0, 6).map((d) => (
                      <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-slate-50 px-2.5 py-2 text-[11px]">
                        <div>
                          <div className="font-semibold capitalize text-navy-800">{String(d.category || '').replace(/_/g, ' ')} · {d.recipient_masked}</div>
                          {d.provider_message_id && <div className="font-mono text-[10px] text-slate-500">{d.provider_message_id}</div>}
                          {d.error && <div className="text-[10px] text-red-700">{d.error}</div>}
                        </div>
                        <span className="badge border border-slate-300 bg-white text-[10px] font-bold uppercase text-slate-700">
                          {d.delivery_status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Manual WhatsApp sharing — requires NO Meta Business account; automated sending stays disabled */}
            <div className="mt-3 space-y-2 border-t border-slate-200 pt-3">
              <div className="font-semibold text-navy-800">Share Generic Update Manually (No Meta Account Needed)</div>
              <p className="text-[11px] text-slate-600">
                Opens your own WhatsApp app so you review and press Send yourself. Automated messaging remains disabled. Zero medical details included.
              </p>
              <div className="grid gap-2 sm:grid-cols-2">
                <select className="input-field text-xs" value={waManualCat} onChange={(e) => setWaManualCat(e.target.value)} aria-label="Generic message type">
                  <option value="emergency_status">Emergency Status</option>
                  <option value="hospital_admission">Hospital Admission</option>
                  <option value="appointment_reminders">Appointment Reminder</option>
                </select>
                <input
                  type="tel"
                  className="input-field text-xs"
                  placeholder="Optional number (e.g. +919876543210)"
                  value={waManualPhone}
                  onChange={(e) => setWaManualPhone(e.target.value)}
                  aria-label="Optional recipient phone for manual WhatsApp share"
                />
              </div>
              {(() => {
                const MANUAL_TEMPLATES = {
                  emergency_status: 'PULSEROUTE Update: Your emergency coordination status has changed. Sign in securely to view details. For urgent help, call 112.',
                  hospital_admission: 'PULSEROUTE Update: There is a hospital admission status update linked to your account. Sign in securely to view details. Call 112 for emergencies.',
                  appointment_reminders: 'PULSEROUTE Update: You have an appointment status update or reminder. Sign in securely to view details. No medical details shared.',
                };
                const msg = MANUAL_TEMPLATES[waManualCat] || MANUAL_TEMPLATES.emergency_status;
                const digits = waManualPhone.replace(/\D+/g, '');
                const waUrl = digits
                  ? `https://wa.me/${digits}?text=${encodeURIComponent(msg)}`
                  : `https://wa.me/?text=${encodeURIComponent(msg)}`;
                return (
                  <div className="flex flex-wrap gap-2">
                    <a
                      href={waUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn-primary text-xs"
                    >
                      Open in WhatsApp
                    </a>
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await navigator.clipboard.writeText(msg);
                          showToast('Message Copied', 'Generic zero-PHI update copied — paste into WhatsApp.', 'info');
                        } catch {
                          showToast('Copy Unavailable', msg, 'info');
                        }
                      }}
                      className="btn-secondary text-xs"
                    >
                      Copy Message
                    </button>
                  </div>
                );
              })()}
            </div>
          </section>
        </div>
      )}

      {tab === 'offline' && (
        <section className="card p-5 space-y-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-navy-800">Offline Queue &amp; Sync Ledger</h2>
              <p className="text-slate-600">Queued items are <strong>never</strong> shown as dispatched or hospital-confirmed until server and provider confirm.</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link to="/emergency-offline" className="btn-primary text-xs">
                Offline Emergency Mode
              </Link>
              <button
                type="button"
                onClick={async () => {
                  const updated = await flushOfflineQueue(api.platformSyncOffline);
                  setOfflineQueue(updated);
                  showToast('Sync Attempt Complete', 'Statuses updated honestly.', 'info');
                }}
                className="btn-secondary text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Sync Pending
              </button>
            </div>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!queueText.trim()) return;
              enqueueOfflineItem({ entity_type: 'note', summary: queueText.trim() });
              setOfflineQueue(loadOfflineQueue());
              setQueueText('');
            }}
            className="flex gap-2"
          >
            <input className="input-field flex-1 text-xs" placeholder="Queue an offline draft note (never auto-dispatched)…" value={queueText} onChange={(e) => setQueueText(e.target.value)} />
            <button type="submit" className="btn-primary text-xs">Queue Locally</button>
          </form>
          <div className="space-y-2">
            {offlineQueue.length === 0 ? <p className="text-slate-500">Queue is empty.</p> : offlineQueue.map((item) => (
              <div key={item.idempotency_key} className="rounded-lg border bg-slate-50 p-3 flex flex-wrap justify-between gap-2">
                <div>
                  <div className="font-bold text-navy-800">{item.summary}</div>
                  <div className="text-[11px] text-slate-600">{item.note}</div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="badge border border-domain-route-border bg-domain-route-soft text-domain-route-text text-[10px]">
                    {item.sync_status === 'queued_offline' ? 'OFFLINE · UNSENT' : item.sync_status}
                  </span>
                  <button
                    type="button"
                    onClick={() => setOfflineQueue(removeOfflineItem(item.idempotency_key))}
                    className="text-[10px] font-semibold text-red-700 underline dark:text-red-300"
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {tab === 'help' && (
        <div className="grid gap-5 lg:grid-cols-12 text-xs">
          <section className="card p-5 lg:col-span-7 space-y-3">
            <h2 className="text-base font-bold text-navy-800">Help Centre FAQ ({language.toUpperCase()})</h2>
            <input className="input-field text-xs" placeholder="Search FAQ…" value={faqQ} onChange={(e) => setFaqQ(e.target.value)} />
            <div className="space-y-2">
              {faq.map((f) => (
                <div key={f.id} className="rounded-lg border bg-slate-50 p-3">
                  <div className="font-bold text-navy-800">{f.question}</div>
                  <div className="mt-1 text-slate-600">{f.answer}</div>
                </div>
              ))}
            </div>
          </section>
          <section className="card p-5 lg:col-span-5 space-y-3">
            <h2 className="flex items-center gap-1.5 text-base font-bold text-navy-800">
              <MessageSquare className="h-4 w-4 text-tealcare" aria-hidden="true" /> Submit Feedback / Safety Flag
            </h2>
            {!currentUser ? <Link to="/login" className="btn-primary text-xs">Sign In to Submit Feedback</Link> : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await api.platformSubmitFeedback(feedback);
                  setFeedback({ rating: 5, comment: '', is_safety_flag: false, target_type: 'platform' });
                  showToast('Feedback Submitted', 'Recorded safely.', 'success');
                  loadData();
                }}
                className="space-y-2"
              >
                <select className="input-field" value={feedback.rating} onChange={(e) => setFeedback({ ...feedback, rating: Number(e.target.value) })}>
                  {[5, 4, 3, 2, 1].map((r) => <option key={r} value={r}>{r} / 5</option>)}
                </select>
                <textarea rows={3} className="input-field" placeholder="Describe feedback or a safety concern…" value={feedback.comment} onChange={(e) => setFeedback({ ...feedback, comment: e.target.value })} />
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={feedback.is_safety_flag} onChange={(e) => setFeedback({ ...feedback, is_safety_flag: e.target.checked })} />
                  <span>Flag as a safety concern</span>
                </label>
                <button type="submit" className="btn-primary w-full text-xs">Submit Feedback</button>
              </form>
            )}
            {fbList.length > 0 && <div className="text-[11px] text-slate-500">Submitted entries: {fbList.length}</div>}
          </section>
        </div>
      )}
    </div>
  );
}
