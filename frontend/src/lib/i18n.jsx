import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';

const DICT = {
  en: {
    brand_tagline: 'Right Care. Right Hospital. Right Route. Right Time.',
    nav_patient: 'Patient Hub',
    nav_hospitals: 'Hospitals',
    nav_match: 'Match Finder',
    nav_plan: 'Plan & Book',
    nav_family: 'Family',
    nav_care: 'Care Hub',
    nav_services: 'Services',
    nav_support: 'Help',
    call_112: 'Call 112',
    emergency_help: 'Get Emergency Help',
    support_title: 'Assistant, Language, Offline & Help Centre',
    lang_label: 'Language',
  },
  hi: {
    brand_tagline: 'सही देखभाल। सही अस्पताल। सही रास्ता। सही समय।',
    nav_patient: 'मरीज़ केंद्र',
    nav_hospitals: 'अस्पताल',
    nav_match: 'मैच फाइंडर',
    nav_plan: 'प्लान और बुक',
    nav_family: 'परिवार',
    nav_care: 'केयर हब',
    nav_services: 'सेवाएँ',
    nav_support: 'सहायता',
    call_112: '112 कॉल करें',
    emergency_help: 'आपातकालीन सहायता',
    support_title: 'सहायक, भाषा, ऑफ़लाइन और सहायता केंद्र',
    lang_label: 'भाषा',
  },
  te: {
    brand_tagline: 'సరైన సంరక్షణ. సరైన ఆసుపత్రి. సరైన మార్గం. సరైన సమయం.',
    nav_patient: 'రోగి కేంద్రం',
    nav_hospitals: 'ఆసుపత్రులు',
    nav_match: 'మ్యాచ్ ఫైండర్',
    nav_plan: 'ప్లాన్ & బుక్',
    nav_family: 'కుటుంబం',
    nav_care: 'కేర్ హబ్',
    nav_services: 'సేవలు',
    nav_support: 'సహాయం',
    call_112: '112 కాల్ చేయండి',
    emergency_help: 'అత్యవసర సహాయం',
    support_title: 'సహాయకుడు, భాష, ఆఫ్‌లైన్ & సహాయ కేంద్రం',
    lang_label: 'భాష',
  },
};

const STORAGE_KEY = 'pulseroute_a11y_prefs_v1';
const I18nContext = createContext(null);

export function I18nProvider({ children }) {
  const [prefs, setPrefs] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
      return {
        language: ['en', 'hi', 'te'].includes(saved.language) ? saved.language : 'en',
        fontScale: Number(saved.fontScale) || 1.0,
        highContrast: Boolean(saved.highContrast),
        reducedMotion: Boolean(saved.reducedMotion),
      };
    } catch {
      return { language: 'en', fontScale: 1.0, highContrast: false, reducedMotion: false };
    }
  });

  useEffect(() => {
    const root = document.documentElement;
    root.lang = prefs.language;
    root.style.fontSize = `${Math.round(Math.min(1.5, Math.max(0.9, prefs.fontScale)) * 100)}%`;
    root.classList.toggle('pr-high-contrast', prefs.highContrast);
    root.classList.toggle('pr-reduced-motion', prefs.reducedMotion);
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs)); } catch {}
  }, [prefs]);

  const updatePrefs = useCallback((patch) => {
    setPrefs((prev) => ({ ...prev, ...patch }));
  }, []);

  const t = useCallback(
    (key) => DICT[prefs.language]?.[key] || DICT.en[key] || key,
    [prefs.language]
  );

  return (
    <I18nContext.Provider value={{ ...prefs, updatePrefs, t, languages: ['en', 'hi', 'te'] }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  return useContext(I18nContext) || {
    language: 'en',
    fontScale: 1.0,
    highContrast: false,
    reducedMotion: false,
    updatePrefs: () => {},
    t: (k) => DICT.en[k] || k,
    languages: ['en', 'hi', 'te'],
  };
}
