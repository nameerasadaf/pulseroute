import React, { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { PhoneCall, WifiOff } from 'lucide-react';

export default function OfflineStatusBanner() {
  const { pathname } = useLocation();
  const [isOnline, setIsOnline] = useState(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true,
  );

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

  if (isOnline) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="border-b border-amber-400 bg-amber-100 text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
    >
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-2 text-xs sm:px-6">
        <div className="flex items-center gap-2 font-semibold">
          <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Offline Mode — Live hospital capacity, routing &amp; dispatch are unavailable.
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href="tel:112"
            className="inline-flex items-center gap-1 rounded-full bg-red-700 px-3 py-1 text-[11px] font-bold text-white hover:bg-red-800"
          >
            <PhoneCall className="h-3 w-3" aria-hidden="true" /> Call 112
          </a>
          {pathname !== '/emergency-offline' && (
            <Link
              to="/emergency-offline"
              className="rounded-full border border-amber-700 px-3 py-1 text-[11px] font-bold underline-offset-2 hover:underline dark:border-amber-400"
            >
              Open Offline Emergency Mode
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}
