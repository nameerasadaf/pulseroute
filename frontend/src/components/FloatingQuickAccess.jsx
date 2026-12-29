import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, MessageCircle, Mic, Sparkles, X } from 'lucide-react';
import { useApp } from '../context/AppContext';
import AccessibleDialog from './AccessibleDialog';
import WhatsAppAlertCard from './WhatsAppAlertCard';
import VoiceAssistantDrawer from './VoiceAssistantDrawer';

/**
 * Three compact circular floating icon buttons (Batch 07A):
 * 1. AI Assistant (opens AssistantDrawer)
 * 2. Voice Assistant (opens VoiceAssistantDrawer — consent-gated, never auto-submits)
 * 3. WhatsApp (opens DEMO / NOT CONNECTED consent dialog)
 */
export default function FloatingQuickAccess() {
  const { assistantOpen, setAssistantOpen } = useApp();
  const [waOpen, setWaOpen] = useState(false);
  const [voiceOpen, setVoiceOpen] = useState(false);

  const openAssistant = () => {
    setWaOpen(false);
    setVoiceOpen(false);
    setAssistantOpen(true);
  };

  const openVoice = () => {
    setWaOpen(false);
    setAssistantOpen(false);
    setVoiceOpen(true);
  };

  const openWhatsApp = () => {
    setAssistantOpen(false);
    setVoiceOpen(false);
    setWaOpen(true);
  };

  const anyOpen = assistantOpen || waOpen || voiceOpen;

  return (
    <>
      {!anyOpen && (
        <div
          aria-label="Quick access controls"
          className="fixed bottom-[max(0.9rem,env(safe-area-inset-bottom))] right-4 z-[900] flex flex-col items-center gap-2.5 sm:bottom-5 sm:right-5"
        >
          <button
            type="button"
            onClick={openWhatsApp}
            aria-expanded={waOpen}
            aria-haspopup="dialog"
            aria-label="WhatsApp Updates (Demo, not connected)"
            title="WhatsApp (Demo / Not Connected)"
            className="flex h-12 w-12 items-center justify-center rounded-full border border-domain-pharmacy-border bg-white text-domain-pharmacy-text shadow-[var(--pr-theme-shadow-hover)] transition hover:scale-105 hover:bg-domain-pharmacy-soft motion-reduce:transition-none"
          >
            <MessageCircle className="h-5 w-5" aria-hidden="true" />
          </button>

          <button
            type="button"
            onClick={openVoice}
            aria-expanded={voiceOpen}
            aria-haspopup="dialog"
            aria-label="Open Voice Assistant for emergency form filling"
            title="Voice Assistant"
            className="flex h-12 w-12 items-center justify-center rounded-full border border-domain-records-border bg-white text-domain-records-text shadow-[var(--pr-theme-shadow-hover)] transition hover:scale-105 hover:bg-domain-records-soft motion-reduce:transition-none"
          >
            <Mic className="h-5 w-5" aria-hidden="true" />
          </button>

          <button
            type="button"
            onClick={openAssistant}
            aria-expanded={assistantOpen}
            aria-haspopup="dialog"
            aria-label="Open AI Navigation Assistant"
            title="AI Assistant"
            className="flex h-12 w-12 items-center justify-center rounded-full bg-[var(--pr-theme-btn)] text-white shadow-[var(--pr-theme-shadow-hover)] transition hover:scale-105 hover:bg-[var(--pr-theme-btn-hover)] motion-reduce:transition-none"
          >
            <Sparkles className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>
      )}

      <VoiceAssistantDrawer open={voiceOpen} onClose={() => setVoiceOpen(false)} />

      <AccessibleDialog
        open={waOpen}
        onClose={() => setWaOpen(false)}
        labelledBy="wa-popup-title"
        describedBy="wa-popup-desc"
        backdropClassName="fixed inset-0 z-[1050] flex items-end justify-center bg-navy-900/40 p-3 backdrop-blur-[2px] sm:items-end sm:justify-end sm:p-5"
        containerClassName="flex max-h-[85vh] w-full max-w-lg flex-col overflow-hidden rounded-3xl border border-[var(--pr-theme-border-strong)] bg-[var(--pr-theme-surface)] text-[var(--pr-theme-body)] shadow-[var(--pr-theme-shadow-hover)] animate-fade-up motion-reduce:animate-none"
      >
        <div className="pr-themed-header flex items-center justify-between gap-3 border-b px-5 py-3.5">
          <div>
            <h2 id="wa-popup-title" className="font-display text-sm font-bold text-[var(--pr-theme-heading)]">
              WhatsApp Updates
            </h2>
            <p id="wa-popup-desc" className="text-[11px] text-[var(--pr-theme-muted)]">
              Consent-based preferences — official API not connected
            </p>
          </div>
          <button
            type="button"
            onClick={() => setWaOpen(false)}
            aria-label="Close WhatsApp preferences popup"
            className="touch-target rounded-xl border border-[var(--pr-theme-border)] bg-white p-1.5 text-[var(--pr-theme-heading)] transition hover:bg-[var(--pr-theme-btn-soft-bg)]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto bg-[var(--pr-theme-bg)] p-4">
          <WhatsAppAlertCard compact idPrefix="floating-wa" />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--pr-theme-border)] bg-[var(--pr-theme-surface-tint)] px-5 py-3">
          <Link to="/patient?tab=contacts" onClick={() => setWaOpen(false)} className="inline-flex min-h-[38px] items-center gap-1.5 text-xs font-bold text-[var(--pr-theme-subheading)] hover:underline">
            Family notification preferences <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
          <button type="button" onClick={() => setWaOpen(false)} className="btn-secondary px-4 py-1.5 text-xs">Close</button>
        </div>
      </AccessibleDialog>
    </>
  );
}
