import React, { useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Mic, MicOff, ShieldAlert, X } from 'lucide-react';
import AccessibleDialog from './AccessibleDialog';
import { useI18n } from '../lib/i18n';

const LANG_MAP = {
  en: { code: 'en-IN', label: 'English' },
  hi: { code: 'hi-IN', label: 'हिन्दी' },
  te: { code: 'te-IN', label: 'తెలుగు' },
};

function extractEmergencyDraft(transcript) {
  const lower = String(transcript || '').toLowerCase();
  let category = 'other';
  if (/chest|heart|cardiac|सीने|ఛాతీ|గుండె/.test(lower)) category = 'cardiac';
  else if (/accident|bleed|fracture|trauma|दुर्घटना|खून|ప్రమాదం|రక్తస్రావం/.test(lower)) category = 'trauma';
  else if (/breath|asthma|oxygen|सांस|ఊపిరి/.test(lower)) category = 'breathing';
  else if (/stroke|paralys|face|speech|लकवा|పక్షవాతం/.test(lower)) category = 'stroke';
  else if (/pregnant|matern|labour|delivery|गर्भ|ప్రసవం/.test(lower)) category = 'maternity';
  else if (/burn|fire|जल|కాల/.test(lower)) category = 'burns';
  return {
    category,
    description: String(transcript || '').trim().slice(0, 400),
    location_hint: '',
  };
}

/**
 * Voice-Assisted Emergency Form Filling (Batch 07A).
 * - Requires explicit microphone consent before invoking browser SpeechRecognition.
 * - Supports EN / HI / TE (`en-IN`, `hi-IN`, `te-IN`) with manual text fallback.
 * - ALWAYS lets user edit extracted details & explicitly confirm before navigating.
 * - NEVER auto-submits or auto-dispatches an emergency request.
 */
export default function VoiceAssistantDrawer({ open, onClose }) {
  const navigate = useNavigate();
  const { language } = useI18n();
  const [voiceLang, setVoiceLang] = useState(language in LANG_MAP ? language : 'en');
  const [micConsent, setMicConsent] = useState(false);
  const [listening, setListening] = useState(false);
  const [transcript, setTranscript] = useState('');
  const [draft, setDraft] = useState({ category: 'other', description: '', location_hint: '' });
  const [statusMsg, setStatusMsg] = useState('');
  const recRef = useRef(null);

  const SpeechRecognition = useMemo(() => {
    if (typeof window === 'undefined') return null;
    return window.SpeechRecognition || window.webkitSpeechRecognition || null;
  }, []);

  const stopListening = () => {
    try { recRef.current?.stop(); } catch {}
    setListening(false);
  };

  const startListening = () => {
    if (!micConsent) {
      setStatusMsg('Please confirm microphone consent first.');
      return;
    }
    if (!SpeechRecognition) {
      setStatusMsg('Speech recognition is unavailable in this browser. Type details manually below.');
      return;
    }
    setStatusMsg('');
    const rec = new SpeechRecognition();
    rec.lang = LANG_MAP[voiceLang].code;
    rec.interimResults = true;
    rec.continuous = false;
    rec.onresult = (event) => {
      const text = Array.from(event.results).map((r) => r[0].transcript).join(' ');
      setTranscript(text);
      setDraft((prev) => ({ ...extractEmergencyDraft(text), location_hint: prev.location_hint }));
    };
    rec.onerror = () => {
      setStatusMsg('Microphone access denied or unavailable. Please type manually below.');
      setListening(false);
    };
    rec.onend = () => setListening(false);
    recRef.current = rec;
    setListening(true);
    try {
      rec.start();
    } catch {
      setListening(false);
      setStatusMsg('Unable to start microphone. Type details manually below.');
    }
  };

  const handleConfirm = () => {
    stopListening();
    onClose();
    navigate('/emergency', {
      state: {
        voiceDraft: {
          category: draft.category,
          description: draft.description,
          location_label: draft.location_hint || undefined,
        },
      },
    });
  };

  return (
    <AccessibleDialog
      open={open}
      onClose={() => { stopListening(); onClose(); }}
      labelledBy="voice-drawer-title"
      describedBy="voice-drawer-desc"
      backdropClassName="fixed inset-0 z-[1060] flex items-end justify-center bg-navy-900/40 p-3 backdrop-blur-[2px] sm:items-end sm:justify-end sm:p-5"
      containerClassName="flex max-h-[88vh] w-full max-w-md flex-col overflow-hidden rounded-3xl border border-[var(--pr-theme-border-strong)] bg-white text-navy-800 shadow-[var(--pr-theme-shadow-hover)]"
    >
      <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
        <div>
          <h2 id="voice-drawer-title" className="font-display text-sm font-bold">Voice Assistant (Form Fill Only)</h2>
          <p id="voice-drawer-desc" className="text-[11px] text-slate-500">Never auto-submits or dispatches requests</p>
        </div>
        <button type="button" onClick={() => { stopListening(); onClose(); }} aria-label="Close voice assistant" className="touch-target rounded-xl border border-slate-200 p-1.5 hover:bg-slate-50">
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4 text-xs">
        <div className="flex items-start gap-2 rounded-xl border border-domain-emergency-border bg-domain-emergency-soft p-2.5 text-[11px] text-domain-emergency-text">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>In life-threatening emergencies, call <strong>112</strong> directly.</span>
        </div>

        <div className="flex gap-1.5">
          {Object.entries(LANG_MAP).map(([k, v]) => (
            <button
              key={k}
              type="button"
              onClick={() => setVoiceLang(k)}
              className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold ${voiceLang === k ? 'border-domain-hospital bg-domain-hospital-soft text-domain-hospital-text' : 'border-slate-200 bg-white text-slate-600'}`}
            >
              {v.label}
            </button>
          ))}
        </div>

        <label className="flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 p-2.5 text-[11px]">
          <input type="checkbox" checked={micConsent} onChange={(e) => setMicConsent(e.target.checked)} className="mt-0.5" />
          <span>I consent to temporary browser microphone use for transcribing my emergency form details.</span>
        </label>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={listening ? stopListening : startListening}
            className={`inline-flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-bold text-white transition ${listening ? 'bg-domain-emergency' : 'bg-tealcare hover:bg-teal-700'}`}
          >
            {listening ? <MicOff className="h-4 w-4" aria-hidden="true" /> : <Mic className="h-4 w-4" aria-hidden="true" />}
            {listening ? 'Stop Listening' : SpeechRecognition ? 'Start Voice Input' : 'Voice Unavailable — Type Below'}
          </button>
        </div>

        {statusMsg && <p className="text-[11px] font-medium text-domain-route-text">{statusMsg}</p>}

        <div>
          <label htmlFor="voice-transcript" className="label-text">Transcript / Manual Input</label>
          <textarea
            id="voice-transcript"
            rows={2}
            className="input-field text-xs"
            placeholder="e.g., Father having chest pain near Banjara Hills…"
            value={transcript}
            onChange={(e) => {
              const val = e.target.value;
              setTranscript(val);
              setDraft((prev) => ({ ...extractEmergencyDraft(val), location_hint: prev.location_hint }));
            }}
          />
        </div>

        <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
          <div className="text-[11px] font-bold uppercase text-slate-600">Editable Extracted Details</div>
          <div>
            <label htmlFor="voice-cat" className="label-text">Emergency Category</label>
            <select id="voice-cat" className="input-field py-1.5 text-xs" value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
              {['cardiac', 'trauma', 'breathing', 'stroke', 'maternity', 'burns', 'other'].map((c) => (
                <option key={c} value={c} className="capitalize">{c}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="voice-desc" className="label-text">Situation Summary</label>
            <input id="voice-desc" className="input-field py-1.5 text-xs" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
          </div>
          <div>
            <label htmlFor="voice-loc" className="label-text">Location Hint (Optional)</label>
            <input id="voice-loc" className="input-field py-1.5 text-xs" placeholder="Area or landmark" value={draft.location_hint} onChange={(e) => setDraft({ ...draft, location_hint: e.target.value })} />
          </div>
        </div>
      </div>

      <div className="flex items-center justify-end gap-2 border-t border-slate-200 bg-slate-50 px-5 py-3">
        <button type="button" onClick={() => { stopListening(); onClose(); }} className="btn-secondary px-3 py-1.5 text-xs">Cancel</button>
        <button
          type="button"
          disabled={!draft.description.trim()}
          onClick={handleConfirm}
          className="btn-primary px-4 py-1.5 text-xs disabled:opacity-50"
        >
          Confirm &amp; Fill Form
        </button>
      </div>
    </AccessibleDialog>
  );
}
