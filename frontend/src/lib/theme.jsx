import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';

const COLOR_MODE_STORAGE_KEY = 'pulseroute_color_mode';
export const COLOR_MODES = ['light', 'dark', 'system'];

function readStoredColorMode() {
  try {
    const val = window.localStorage.getItem(COLOR_MODE_STORAGE_KEY);
    return COLOR_MODES.includes(val) ? val : 'system';
  } catch {
    return 'system';
  }
}

function getSystemDark() {
  try {
    return typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches;
  } catch {
    return false;
  }
}

export const THEME_META = {
  emergency: {
    key: 'emergency',
    label: 'Emergency',
    shortLabel: 'Emergency',
    subtitle: 'Urgent action hierarchy, SOS access, and honest request status',
    hex: '#C9433A',
  },
  route: {
    key: 'route',
    label: 'Ambulance & Routes',
    shortLabel: 'Routes',
    subtitle: 'Journey-oriented corridor routing and transport coordination',
    hex: '#C77717',
  },
  hospital: {
    key: 'hospital',
    label: 'Hospitals',
    shortLabel: 'Hospitals',
    subtitle: 'Facility discovery, readiness verification, and hospital details',
    hex: '#147D72',
  },
  capacity: {
    key: 'capacity',
    label: 'Beds & Capacity',
    shortLabel: 'Capacity',
    subtitle: 'Bed occupancy graphics, ICU/ER availability, and staff controls',
    hex: '#7547A8',
  },
  doctor: {
    key: 'doctor',
    label: 'Doctors & Staff',
    shortLabel: 'Doctors',
    subtitle: 'Specialist profiles, staff availability, and consultation scheduling',
    hex: '#315EA8',
  },
  pharmacy: {
    key: 'pharmacy',
    label: 'Pharmacy',
    shortLabel: 'Pharmacy',
    subtitle: 'Sample e-prescriptions, medications, and pharmacy continuity',
    hex: '#47833B',
  },
  afford: {
    key: 'afford',
    label: 'Affordability & Admin',
    shortLabel: 'Affordability',
    subtitle: 'Cost transparency, scheme discovery roadmap, and platform governance',
    hex: '#997016',
  },
  records: {
    key: 'records',
    label: 'Medical Records & Privacy',
    shortLabel: 'Records',
    subtitle: 'Document-centric records, consent controls, and secure sign-in',
    hex: '#327FAD',
  },
  family: {
    key: 'family',
    label: 'Patient & Family Circle',
    shortLabel: 'Family',
    subtitle: 'Personal care hub, family contacts, permissions, and alert preferences',
    hex: '#B04C88',
  },
};

export const ALL_THEME_KEYS = Object.keys(THEME_META);

/**
 * Deterministic route-to-domain theme mapping.
 */
export function resolveThemeFromPath(pathname = '/') {
  if (pathname.startsWith('/emergency')) return 'emergency';
  if (pathname.startsWith('/ambulance')) return 'route';
  if (pathname.startsWith('/hospital-portal')) return 'capacity';
  if (pathname.startsWith('/hospitals')) return 'hospital';
  if (pathname.startsWith('/doctors')) return 'doctor';
  if (pathname.startsWith('/patient')) return 'family';
  if (pathname.startsWith('/admin')) return 'afford';
  if (pathname.startsWith('/login')) return 'records';
  return 'hospital';
}

const ThemeContext = createContext({
  theme: 'hospital',
  themeMeta: THEME_META.hospital,
  setThemeOverride: () => {},
  colorMode: 'system',
  resolvedMode: 'light',
  setColorMode: () => {},
});

export function ThemeProvider({ pathname = '/', children }) {
  const [override, setOverride] = useState(null);
  const [colorMode, setColorModeState] = useState(readStoredColorMode);
  const [systemDark, setSystemDark] = useState(getSystemDark);
  const routeTheme = resolveThemeFromPath(pathname);
  const activeKey = override && THEME_META[override] ? override : routeTheme;

  const resolvedMode = colorMode === 'system' ? (systemDark ? 'dark' : 'light') : colorMode;

  const setColorMode = (next) => {
    const safe = COLOR_MODES.includes(next) ? next : 'system';
    setColorModeState(safe);
    try {
      window.localStorage.setItem(COLOR_MODE_STORAGE_KEY, safe);
    } catch {
      // Ignore storage failures (private browsing / quota)
    }
  };

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = (e) => setSystemDark(e.matches);
    setSystemDark(mq.matches);
    if (mq.addEventListener) {
      mq.addEventListener('change', onChange);
      return () => mq.removeEventListener('change', onChange);
    }
    mq.addListener(onChange);
    return () => mq.removeListener(onChange);
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-color-mode', resolvedMode);
    root.style.colorScheme = resolvedMode;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute('content', resolvedMode === 'dark' ? '#0b1520' : '#0f766e');
    }
  }, [resolvedMode]);

  const value = useMemo(
    () => ({
      theme: activeKey,
      themeMeta: THEME_META[activeKey] || THEME_META.hospital,
      setThemeOverride: setOverride,
      colorMode,
      resolvedMode,
      setColorMode,
    }),
    [activeKey, colorMode, resolvedMode]
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  return useContext(ThemeContext);
}
