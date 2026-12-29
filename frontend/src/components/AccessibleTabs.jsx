import React, { useCallback, useEffect, useRef, useState } from 'react';
import { getDomainStyle } from './ui/domainStyles';

/**
 * WAI-ARIA compliant tablist with roving tabindex and ArrowLeft/ArrowRight/Home/End navigation.
 * Use ONLY for in-page tab panels (never ordinary route navigation links).
 *
 * Optional per-tab `domain` (or `activeDomain` fallback) applies static AA-safe domain colours.
 * Horizontal scrolling hides distracting native scrollbars while preserving touch, wheel,
 * keyboard scrolling, visible focus outlines, and subtle scroll-edge affordance hints.
 */
export default function AccessibleTabs({
  tabs,
  activeId,
  onChange,
  ariaLabel,
  idPrefix = 'tab',
  className = '',
  variant = 'pill', // 'pill' | 'segmented'
  activeDomain,
}) {
  const buttonRefs = useRef([]);
  const listRef = useRef(null);
  const [scrollHints, setScrollHints] = useState({ left: false, right: false });

  const updateScrollHints = useCallback(() => {
    const el = listRef.current;
    if (!el || variant !== 'pill') return;
    const maxScroll = el.scrollWidth - el.clientWidth;
    if (maxScroll <= 2) {
      setScrollHints((prev) => (prev.left || prev.right ? { left: false, right: false } : prev));
      return;
    }
    const left = el.scrollLeft > 4;
    const right = el.scrollLeft < maxScroll - 4;
    setScrollHints((prev) => (prev.left === left && prev.right === right ? prev : { left, right }));
  }, [variant]);

  useEffect(() => {
    updateScrollHints();
    const el = listRef.current;
    if (!el || variant !== 'pill') return undefined;

    window.addEventListener('resize', updateScrollHints, { passive: true });
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(updateScrollHints) : null;
    if (ro) ro.observe(el);

    return () => {
      window.removeEventListener('resize', updateScrollHints);
      if (ro) ro.disconnect();
    };
  }, [tabs.length, variant, updateScrollHints]);

  // Keep the active tab comfortably visible inside the scroll container on route/tab updates
  useEffect(() => {
    const idx = tabs.findIndex((t) => t.id === activeId);
    if (idx < 0) return;
    const btn = buttonRefs.current[idx];
    if (!btn || variant !== 'pill') return;
    const el = listRef.current;
    if (!el || el.scrollWidth <= el.clientWidth + 2) return;
    btn.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
  }, [activeId, tabs, variant]);

  const handleKeyDown = (e, idx) => {
    const last = tabs.length - 1;
    let nextIdx = null;
    if (e.key === 'ArrowRight') nextIdx = idx === last ? 0 : idx + 1;
    else if (e.key === 'ArrowLeft') nextIdx = idx === 0 ? last : idx - 1;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = last;

    if (nextIdx !== null) {
      e.preventDefault();
      const target = tabs[nextIdx];
      onChange(target.id);
      const nextBtn = buttonRefs.current[nextIdx];
      nextBtn?.focus();
      nextBtn?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
    }
  };

  if (variant === 'segmented') {
    return (
      <div
        role="tablist"
        aria-label={ariaLabel}
        className={`no-scrollbar flex min-w-0 overflow-x-auto rounded-xl border border-slate-200 bg-slate-50 p-1 ${className}`}
      >
        {tabs.map((t, idx) => {
          const selected = t.id === activeId;
          const Icon = t.icon;
          const tabDomain = t.domain || activeDomain;
          const ds = tabDomain ? getDomainStyle(tabDomain) : null;
          return (
            <button
              key={t.id}
              ref={(el) => {
                buttonRefs.current[idx] = el;
              }}
              id={`${idPrefix}-tab-${t.id}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`${idPrefix}-panel-${t.id}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => onChange(t.id)}
              onKeyDown={(e) => handleKeyDown(e, idx)}
              className={`flex min-h-[44px] flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-lg border px-3 py-2 text-xs font-semibold transition sm:min-h-[40px] ${
                selected
                  ? ds
                    ? `${ds.border} ${ds.softBg} ${ds.text} shadow-sm`
                    : 'border-slate-200 bg-white text-navy-800 shadow-sm'
                  : 'border-transparent text-slate-600 hover:text-navy-800'
              }`}
            >
              {Icon && (
                <Icon
                  className={`h-3.5 w-3.5 shrink-0 ${selected && ds ? ds.accentText : ''}`}
                  aria-hidden="true"
                />
              )}
              {t.label}
            </button>
          );
        })}
      </div>
    );
  }

  return (
    <div className={`relative ${className}`}>
      {/* Subtle non-interactive edge fades hint at off-screen tabs without native scrollbar clutter */}
      {scrollHints.left && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 left-0 z-10 w-6 rounded-l-lg bg-gradient-to-r from-[var(--pr-theme-bg)] to-transparent"
        />
      )}
      {scrollHints.right && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 right-0 z-10 w-8 rounded-r-lg bg-gradient-to-l from-[var(--pr-theme-bg)] to-transparent"
        />
      )}
      <div
        ref={listRef}
        role="tablist"
        aria-label={ariaLabel}
        onScroll={updateScrollHints}
        className="no-scrollbar flex snap-x gap-1.5 overflow-x-auto px-1 py-1.5"
      >
        {tabs.map((t, idx) => {
          const selected = t.id === activeId;
          const Icon = t.icon;
          const tabDomain = t.domain || activeDomain;
          const ds = tabDomain ? getDomainStyle(tabDomain) : null;
          return (
            <button
              key={t.id}
              ref={(el) => {
                buttonRefs.current[idx] = el;
              }}
              id={`${idPrefix}-tab-${t.id}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`${idPrefix}-panel-${t.id}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => onChange(t.id)}
              onKeyDown={(e) => handleKeyDown(e, idx)}
              className={`inline-flex min-h-[44px] shrink-0 snap-start items-center gap-1.5 whitespace-nowrap rounded-xl px-4 py-2 text-xs font-semibold transition sm:min-h-[38px] ${
                selected
                  ? ds
                    ? `${ds.iconTile} shadow-sm`
                    : 'bg-navy-800 text-white shadow-sm'
                  : ds
                  ? `border border-slate-200 bg-white text-slate-700 ${ds.hoverBorder} hover:bg-slate-50 hover:text-navy-800`
                  : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-navy-800'
              }`}
            >
              {Icon && (
                <Icon
                  className={`h-3.5 w-3.5 shrink-0 ${!selected && ds ? ds.accentText : ''}`}
                  aria-hidden="true"
                />
              )}
              {t.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
