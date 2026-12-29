import React, { useMemo, useState } from 'react';
import { Check, Copy, Download, ExternalLink, QrCode, ShieldCheck, Smartphone } from 'lucide-react';
import { encodeQRCode, qrToSvgString } from '../lib/qrcode';

const SCOPE_LABELS = {
  blood_group: 'Blood Group',
  allergies: 'Allergies',
  current_medications: 'Current Medications',
  conditions: 'Medical Conditions',
  emergency_contacts: 'Emergency / Family Contacts',
  accessibility_requirements: 'Accessibility Needs',
};

function isLocalHostOrigin(origin) {
  try {
    const h = new URL(origin).hostname;
    return h === 'localhost' || h === '127.0.0.1' || h === '0.0.0.0';
  } catch {
    return false;
  }
}

export default function EmergencyQrCard({ token, passMeta, patientName }) {
  const defaultOrigin = (import.meta.env.VITE_PUBLIC_APP_URL || window.location.origin).replace(/\/$/, '');
  const [baseUrl, setBaseUrl] = useState(defaultOrigin);
  const [copied, setCopied] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [qrError, setQrError] = useState('');

  const scanUrl = useMemo(() => {
    const cleanBase = (baseUrl || defaultOrigin).trim().replace(/\/$/, '');
    return `${cleanBase}/emergency-pass/${token}`;
  }, [baseUrl, defaultOrigin, token]);

  const qr = useMemo(() => {
    setQrError('');
    try {
      return encodeQRCode(scanUrl);
    } catch (err) {
      setQrError(err.message || 'URL is too long for a compact QR code.');
      return null;
    }
  }, [scanUrl]);

  const svgMarkup = useMemo(() => {
    if (!qr) return '';
    return qrToSvgString(qr, { moduleSize: 6, quietZone: 4, darkColor: '#000000', lightColor: '#FFFFFF' });
  }, [qr]);

  const showLocalHint = isLocalHostOrigin(defaultOrigin);
  const passId = passMeta?.id || 'PASS';
  const scopes = passMeta?.allowed_scopes || [];
  const expiresLabel = passMeta?.expires_at
    ? new Date(passMeta.expires_at).toLocaleString()
    : 'Limited time';

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(scanUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback for non-secure local origins
      const el = document.createElement('textarea');
      el.value = scanUrl;
      document.body.appendChild(el);
      el.select();
      document.execCommand('copy');
      document.body.removeChild(el);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleDownloadSvg = () => {
    if (!svgMarkup) return;
    const blob = new Blob([svgMarkup], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `pulseroute-emergency-qr-${passId}.svg`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const handleDownloadPng = async () => {
    if (!qr) return;
    setDownloading(true);
    try {
      const W = 960;
      const H = 1180;
      const canvas = document.createElement('canvas');
      canvas.width = W;
      canvas.height = H;
      const ctx = canvas.getContext('2d');

      // White card background
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(0, 0, W, H);

      // Top emergency header bar
      ctx.fillStyle = '#B91C1C';
      ctx.fillRect(0, 0, W, 128);
      ctx.fillStyle = '#FFFFFF';
      ctx.font = 'bold 34px system-ui, -apple-system, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('PULSEROUTE · EMERGENCY HEALTH PASS', W / 2, 62);
      ctx.font = '22px system-ui, -apple-system, sans-serif';
      ctx.fillStyle = '#FEE2E2';
      ctx.fillText('Scan with any phone camera · No login required for summary', W / 2, 102);

      // Patient name + Pass ID
      ctx.fillStyle = '#0F172A';
      ctx.font = 'bold 32px system-ui, -apple-system, sans-serif';
      ctx.fillText(patientName || 'Patient Emergency Pass', W / 2, 188);
      ctx.fillStyle = '#475569';
      ctx.font = '20px system-ui, -apple-system, sans-serif';
      ctx.fillText(`${passId} · ${passMeta?.purpose || 'Emergency Summary'}`, W / 2, 224);

      // Draw crisp QR matrix with 4-module quiet zone
      const quiet = 4;
      const totalMods = qr.size + quiet * 2;
      const qrBox = 560;
      const modPx = Math.floor(qrBox / totalMods);
      const actualQrPx = modPx * totalMods;
      const startX = Math.floor((W - actualQrPx) / 2);
      const startY = 264;

      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(startX, startY, actualQrPx, actualQrPx);
      ctx.strokeStyle = '#CBD5E1';
      ctx.lineWidth = 3;
      ctx.strokeRect(startX - 4, startY - 4, actualQrPx + 8, actualQrPx + 8);

      ctx.fillStyle = '#000000';
      for (let r = 0; r < qr.size; r++) {
        for (let c = 0; c < qr.size; c++) {
          if (qr.modules[r][c]) {
            ctx.fillRect(startX + (c + quiet) * modPx, startY + (r + quiet) * modPx, modPx, modPx);
          }
        }
      }

      // Details below QR
      let y = startY + actualQrPx + 58;
      ctx.fillStyle = '#0F172A';
      ctx.font = 'bold 21px system-ui, -apple-system, sans-serif';
      ctx.fillText(`Expires: ${expiresLabel}`, W / 2, y);

      y += 40;
      const scopeText = scopes.map((s) => SCOPE_LABELS[s] || s).join('  ·  ');
      ctx.fillStyle = '#334155';
      ctx.font = '19px system-ui, -apple-system, sans-serif';
      ctx.fillText(
        scopeText ? `Shared: ${scopeText.slice(0, 74)}${scopeText.length > 74 ? '…' : ''}` : 'Consent-based summary',
        W / 2,
        y,
      );

      y += 50;
      ctx.fillStyle = '#B91C1C';
      ctx.font = 'bold 26px system-ui, -apple-system, sans-serif';
      ctx.fillText('In a life-threatening emergency, call 112 immediately', W / 2, y);

      y += 42;
      ctx.fillStyle = '#64748B';
      ctx.font = '17px system-ui, -apple-system, sans-serif';
      ctx.fillText('Zero medical data is encoded inside this QR image. Revocable online anytime.', W / 2, y);
      y += 28;
      ctx.fillText('Full medical records & reports remain private. Demo / synthetic data if marked.', W / 2, y);

      const url = canvas.toDataURL('image/png');
      const a = document.createElement('a');
      a.href = url;
      a.download = `pulseroute-emergency-qr-${passId}.png`;
      a.click();
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="rounded-xl border-2 border-domain-records-border bg-white p-4 text-slate-900 shadow-sm dark:border-domain-records-border dark:bg-slate-900 dark:text-slate-100">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2.5 dark:border-slate-700">
        <div className="flex items-center gap-2">
          <QrCode className="h-4 w-4 text-domain-records" aria-hidden="true" />
          <span className="text-sm font-bold">Scannable Emergency Health QR Pass</span>
        </div>
        <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[10px] font-bold text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200">
          Ready · Shown Once
        </span>
      </div>

      {/* High-contrast pure white frame guarantees camera scan even in Dark Mode */}
      <div className="mt-4 flex flex-col items-center">
        {qrError ? (
          <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-xs text-red-800">{qrError}</div>
        ) : (
          <div
            className="rounded-xl border-2 border-slate-300 bg-white p-2 shadow-inner"
            dangerouslySetInnerHTML={{ __html: svgMarkup }}
          />
        )}
        <p className="mt-2 text-center text-[11px] font-medium text-slate-600 dark:text-slate-300">
          {passId} · Expires {expiresLabel}
        </p>
        {qr && (
          <p className="text-[10px] text-slate-500 dark:text-slate-400">
            ISO/IEC 18004 QR v{qr.version} (ECC M) · Contains only a revocable link — zero PHI encoded
          </p>
        )}
      </div>

      {scopes.length > 0 && (
        <div className="mt-3 flex flex-wrap justify-center gap-1.5">
          {scopes.map((sc) => (
            <span
              key={sc}
              className="rounded-full border border-slate-300 bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200"
            >
              {SCOPE_LABELS[sc] || sc.replace(/_/g, ' ')}
            </span>
          ))}
        </div>
      )}

      {showLocalHint && (
        <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-[11px] text-amber-900 dark:border-amber-700 dark:bg-amber-950/50 dark:text-amber-200">
          <div className="flex items-center gap-1.5 font-semibold">
            <Smartphone className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Scanning from a phone on Wi-Fi?
          </div>
          <p className="mt-1">Replace <code className="font-mono">localhost</code> with your computer&apos;s LAN IP (or deployed HTTPS URL) so your phone camera can open it:</p>
          <input
            type="url"
            className="input-field mt-1.5 bg-white text-[11px] font-mono text-slate-900 dark:bg-slate-950 dark:text-slate-100"
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            aria-label="Public scan URL base"
            placeholder="http://192.168.1.x:5173"
          />
        </div>
      )}

      <div className="mt-3 grid grid-cols-2 gap-2">
        <button
          type="button"
          disabled={!qr || downloading}
          onClick={handleDownloadPng}
          className="btn-primary justify-center px-3 py-2 text-xs"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" /> {downloading ? 'Saving…' : 'Download PNG'}
        </button>
        <button
          type="button"
          disabled={!qr}
          onClick={handleDownloadSvg}
          className="btn-secondary justify-center px-3 py-2 text-xs"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" /> Download SVG
        </button>
        <button type="button" onClick={handleCopy} className="btn-secondary justify-center px-3 py-2 text-xs">
          {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" /> : <Copy className="h-3.5 w-3.5" aria-hidden="true" />}
          {copied ? 'Link Copied' : 'Copy Scan Link'}
        </button>
        <a
          href={`/emergency-pass/${encodeURIComponent(token)}`}
          target="_blank"
          rel="noopener noreferrer"
          className="btn-secondary justify-center px-3 py-2 text-xs"
        >
          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" /> Open Summary
        </a>
      </div>

      <div className="mt-3 flex items-start gap-2 rounded-lg bg-slate-50 p-2.5 text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
        <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" aria-hidden="true" />
        <span>
          <strong>Save or download now.</strong> For security, the raw token is never stored or shown again. Only a SHA-256 hash is kept server-side so you can revoke this pass anytime.
        </span>
      </div>
    </div>
  );
}
