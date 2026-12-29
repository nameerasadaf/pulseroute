import React, { useState, useRef, useEffect } from 'react';
import { X, Send, Sparkles, ShieldAlert, Bot, User } from 'lucide-react';
import { useApp } from '../context/AppContext';
import AccessibleDialog from './AccessibleDialog';

const QUICK_PROMPTS = [
  'Why wasn’t the nearest hospital ranked first?',
  'Prepare a handover summary for ER staff',
  'How do I confirm a request as a hospital?',
  'How does simulated ambulance tracking work?',
];

function renderInlineSegments(line, lineIdx) {
  const parts = [];
  const regex = /(\*\*[^*]+\*\*|\*[^*]+\*)/g;
  let lastIndex = 0;
  let match;
  let seg = 0;

  while ((match = regex.exec(line)) !== null) {
    if (match.index > lastIndex) {
      parts.push(<React.Fragment key={`${lineIdx}-${seg++}`}>{line.slice(lastIndex, match.index)}</React.Fragment>);
    }
    const token = match[0];
    if (token.startsWith('**') && token.endsWith('**')) {
      parts.push(<strong key={`${lineIdx}-${seg++}`}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith('*') && token.endsWith('*')) {
      parts.push(<em key={`${lineIdx}-${seg++}`}>{token.slice(1, -1)}</em>);
    } else {
      parts.push(<React.Fragment key={`${lineIdx}-${seg++}`}>{token}</React.Fragment>);
    }
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < line.length) {
    parts.push(<React.Fragment key={`${lineIdx}-${seg++}`}>{line.slice(lastIndex)}</React.Fragment>);
  }
  return parts;
}

function SafeMarkdown({ text }) {
  return String(text ?? '')
    .split('\n')
    .map((line, i) => (
      <p key={i} className={`${line.startsWith('-') ? 'pl-2' : ''} ${i > 0 ? 'mt-1' : ''}`}>
        {renderInlineSegments(line, i)}
      </p>
    ));
}

export default function AssistantDrawer() {
  const { assistantOpen, setAssistantOpen, askAssistant, currentUser, latestRequestDraft, activeMatch } = useApp();
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [mode, setMode] = useState('demo');
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      text: 'Hello! I am the **PULSEROUTE Smart Assistant**. I can help you navigate the platform, explain why a hospital was ranked first, or summarize entered details for emergency staff.\n\n*I cannot diagnose conditions or prescribe medication. For life-threatening emergencies, call **112**.*',
    },
  ]);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, assistantOpen]);

  if (!assistantOpen) return null;

  const sendMessage = async (textOverride) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;
    setInput('');
    setMessages((prev) => [...prev, { role: 'user', text }]);
    setSending(true);
    try {
      const ctx = {
        patient_name: latestRequestDraft?.patient_name || currentUser?.name || 'Patient',
        age: latestRequestDraft?.age || currentUser?.age || '',
        category: latestRequestDraft?.category || activeMatch?.category?.label || '',
        description: latestRequestDraft?.description || '',
        allergies: latestRequestDraft?.allergies || (currentUser?.allergies || []).join(', '),
        conditions: latestRequestDraft?.medical_history || (currentUser?.conditions || []).join(', '),
        selected_hospital: activeMatch?.hospitals?.[0]?.name || '',
      };
      const res = await askAssistant(text, ctx);
      setMode(res.mode || 'demo');
      setMessages((prev) => [...prev, { role: 'assistant', text: res.reply }]);
    } finally {
      setSending(false);
    }
  };

  return (
    <AccessibleDialog
      open={assistantOpen}
      onClose={() => setAssistantOpen(false)}
      labelledBy="assistant-dialog-title"
      describedBy="assistant-dialog-disclaimer"
      backdropClassName="fixed inset-0 z-[1050] flex justify-end bg-navy-900/35 backdrop-blur-[2px]"
      containerClassName="flex h-full w-full max-w-md flex-col bg-white shadow-2xl"
    >
        <div className="flex items-center justify-between border-b border-navy-700 bg-navy-800 px-5 py-4 text-white">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-domain-doctor text-white shadow-soft">
              <Sparkles className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h3 id="assistant-dialog-title" className="text-sm font-bold leading-tight">PULSEROUTE Smart Assistant</h3>
              <p className="text-[11px] text-slate-300">
                {mode === 'gemini' ? 'Powered by Gemini API' : 'Structured Demo Mode (Safe Local AI)'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setAssistantOpen(false)}
            className="touch-target rounded-lg p-1.5 text-slate-300 transition hover:bg-white/10 hover:text-white"
            aria-label="Close assistant"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <div id="assistant-dialog-disclaimer" className="flex items-start gap-2 border-b border-domain-route-border bg-domain-route-soft px-4 py-2.5 text-[11px] text-domain-route-text">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-domain-route" aria-hidden="true" />
          <span>
            <strong>Informational only:</strong> Not a substitute for emergency medical care. Does not diagnose or prescribe. Call <strong>112</strong> in emergencies.
          </span>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto bg-surface p-4">
          {messages.map((m, i) => (
            <div key={i} className={`flex gap-2.5 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              {m.role === 'assistant' && (
                <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-domain-doctor text-white">
                  <Bot className="h-4 w-4" aria-hidden="true" />
                </div>
              )}
              <div
                className={`max-w-[82%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed shadow-sm ${
                  m.role === 'user'
                    ? 'bg-domain-doctor text-white'
                    : 'border border-slate-200 bg-white text-slate-700'
                }`}
              >
                <SafeMarkdown text={m.text} />
              </div>
              {m.role === 'user' && (
                <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-800 text-white">
                  <User className="h-4 w-4" aria-hidden="true" />
                </div>
              )}
            </div>
          ))}
          {sending && (
            <div className="text-xs italic text-slate-500 pl-9">Preparing informational response…</div>
          )}
          <div ref={endRef} />
        </div>

        <div className="border-t border-slate-100 bg-white px-4 pt-3">
          <div className="mb-2 flex flex-wrap gap-1.5">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => sendMessage(q)}
                className="min-h-[34px] rounded-full border border-domain-doctor-border bg-domain-doctor-soft/70 px-3 py-1 text-[11px] font-semibold text-domain-doctor-text transition hover:border-domain-doctor hover:bg-domain-doctor-soft"
              >
                {q}
              </button>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2 pb-4"
          >
            <label htmlFor="assistant-message-input" className="sr-only">
              Message PULSEROUTE Smart Assistant
            </label>
            <input
              id="assistant-message-input"
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about matching, handover, or navigation..."
              className="input-field py-2 text-xs"
            />
            <button
              type="submit"
              disabled={!input.trim() || sending}
              className="btn-doctor px-3.5 py-2"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" aria-hidden="true" />
            </button>
          </form>
        </div>
    </AccessibleDialog>
  );
}
