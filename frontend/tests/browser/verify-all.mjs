import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const PW_MODULE_PATH = process.env.PR_PW_PACKAGE || '/tmp/pr-playwright/package.json';
const require = createRequire(PW_MODULE_PATH);
const { chromium } = require('playwright');

const BASE_URL = 'http://127.0.0.1:5173';
const OUT_DIR = process.env.PR_SCREENSHOT_DIR || '/tmp/pr-verification-output';
const PATIENT_EMAIL = process.env.PR_PATIENT_EMAIL || 'patient@pulseroute.demo';
const PATIENT_PASSWORD = process.env.PR_PATIENT_PASSWORD || '';

fs.mkdirSync(OUT_DIR, { recursive: true });

const report = {
  timestamp: new Date().toISOString(),
  mode: 'production-dist + live-fastapi-backend (isolated store copy)',
  desktop: {},
  tablet: {},
  mobile: {},
  auth: { loggedIn: false, loggedOut: false },
  consoleErrors: [],
  pageErrors: [],
  failedLocalRequests: [],
  failedExternalRequests: [],
  screenshots: [],
};

async function shot(page, name) {
  try {
    await page.screenshot({ path: path.join(OUT_DIR, name), animations: 'disabled', timeout: 45000 });
    report.screenshots.push(name);
    console.log('  [shot]', name);
  } catch (e) {
    report.screenshots.push(`FAILED:${name}`);
    console.log('  [shot-fail]', name, e.message.split('\n')[0]);
  }
}

async function overflow(page) {
  return page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
    overflows: document.documentElement.scrollWidth > window.innerWidth + 1,
  }));
}

async function theme(page) {
  return page.evaluate(() => document.querySelector('[data-pr-theme]')?.getAttribute('data-pr-theme') || null);
}

async function dupSim(page) {
  return page.evaluate(() => {
    const t = document.body.innerText || '';
    const bad = [];
    for (const re of [/\(\s*simulated\s*\)\s*\(\s*simulated\s*\)/gi, /simulated[^.\n]{0,35}\(\s*simulated\s*\)/gi]) {
      let m;
      while ((m = re.exec(t)) !== null) bad.push(m[0]);
    }
    return { count: bad.length, samples: bad.slice(0, 6) };
  });
}

async function legendVsZoom(page) {
  return page.evaluate(() => {
    const l = document.querySelector('[aria-label="Map marker legend"]');
    const z = document.querySelector('.leaflet-control-zoom');
    if (!l || !z) return { present: false };
    const lr = l.getBoundingClientRect();
    const zr = z.getBoundingClientRect();
    return {
      present: true,
      overlap: !(lr.right <= zr.left || lr.left >= zr.right || lr.bottom <= zr.top || lr.top >= zr.bottom),
      gapPx: Math.round(zr.top - lr.bottom),
    };
  });
}

async function dockVsFooter(page) {
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await page.waitForTimeout(250);
  return page.evaluate(() => {
    const dock = document.querySelector('[aria-label="Quick access shortcuts"]');
    const copy = Array.from(document.querySelectorAll('footer span, footer p')).find((el) => (el.textContent || '').includes('© 2026 PULSEROUTE'));
    if (!dock || !copy) return { present: false };
    const dr = dock.getBoundingClientRect();
    const cr = copy.getBoundingClientRect();
    return {
      present: true,
      overlap: !(dr.right <= cr.left || dr.left >= cr.right || dr.bottom <= cr.top || dr.top >= cr.bottom),
      clearancePx: Math.round(dr.top - cr.bottom),
    };
  });
}

async function jumpState(page) {
  return page.evaluate(() =>
    Array.from(document.querySelectorAll('nav[aria-label="Jump to emergency section"] a')).map((a) => ({
      href: a.getAttribute('href'),
      text: (a.textContent || '').trim(),
      ariaCurrent: a.getAttribute('aria-current'),
      activeBtn: a.className.includes('btn-emergency'),
    }))
  );
}

async function run() {
  const browser = await chromium.launch({
    headless: true,
    args: ['--disable-dev-shm-usage', '--disable-gpu', '--disable-extensions'],
  });

  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
    const page = await context.newPage();

    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        const txt = msg.text();
        // Separate expected unauth 401 console notice
        report.consoleErrors.push({ path: new URL(page.url()).pathname, text: txt });
      }
    });
    page.on('pageerror', (err) => report.pageErrors.push({ path: new URL(page.url()).pathname, message: err.message }));
    page.on('response', (res) => {
      if (res.status() >= 400) {
        const url = res.url();
        const entry = { url, status: res.status(), expectedUnauthMe: url.includes('/api/auth/me') && res.status() === 401 };
        if (url.startsWith(BASE_URL)) report.failedLocalRequests.push(entry);
        else report.failedExternalRequests.push(entry);
      }
    });

    // === 1. DESKTOP LOGIN (Real Patient Demo Account) ===
    if (!PATIENT_PASSWORD) {
      throw new Error('Set PR_PATIENT_PASSWORD environment variable before running verify-all.mjs.');
    }
    console.log('=== DESKTOP 1440x900 (LOGGED IN) ===');
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForSelector('#login-email', { timeout: 15000 });
    await page.fill('#login-email', PATIENT_EMAIL);
    await page.fill('#login-password', PATIENT_PASSWORD);
    await page.click('button[type="submit"]');
    await page.waitForURL('**/patient', { timeout: 15000 });
    await page.waitForTimeout(500);
    report.auth.loggedIn = true;

    // Check API Live badge + single-line navbar + sign-in toast overlap
    report.desktop.signinToast = await page.evaluate(() => {
      const toast = document.querySelector('[role="status"][aria-live], [role="alert"][aria-live]');
      const dock = document.querySelector('[aria-label="Quick access shortcuts"]');
      const header = document.querySelector('header');
      const tr = toast?.getBoundingClientRect() || null;
      const dr = dock?.getBoundingClientRect() || null;
      const hr = header?.getBoundingClientRect() || null;
      const navBtns = Array.from(document.querySelectorAll('header nav[aria-label="Primary navigation"] button'));
      const tops = navBtns.map((b) => Math.round(b.getBoundingClientRect().top));
      return {
        present: Boolean(toast),
        text: (toast?.textContent || '').trim(),
        ariaLive: toast?.getAttribute('aria-live') || null,
        hasDismiss: Boolean(toast?.querySelector('button[aria-label="Dismiss notification"]')),
        overlapDock: tr && dr ? !(tr.right <= dr.left || tr.left >= dr.right || tr.bottom <= dr.top || tr.top >= dr.bottom) : false,
        overlapHeader: tr && hr ? !(tr.right <= hr.left || tr.left >= hr.right || tr.bottom <= hr.top || tr.top >= hr.bottom) : false,
        toastRect: tr ? { left: Math.round(tr.left), top: Math.round(tr.top), right: Math.round(tr.right), bottom: Math.round(tr.bottom) } : null,
        apiLiveShown: /API Live/i.test(header?.innerText || ''),
        navbarSingleLine: tops.length > 0 && Math.max(...tops) - Math.min(...tops) <= 4,
        hasAssistantInHeader: /assistant/i.test(header?.innerText || ''),
      };
    });
    await shot(page, 'desktop-signin-toast.png');

    // Dismiss toast cleanly
    if (report.desktop.signinToast.hasDismiss) {
      await page.click('button[aria-label="Dismiss notification"]');
      await page.waitForTimeout(150);
    }

    // Patient Hub - Overview
    report.desktop.patientOverview = {
      theme: await theme(page),
      overflow: await overflow(page),
      dupSimulated: await dupSim(page),
      ambulanceCardHeading: await page.evaluate(() => {
        const el = Array.from(document.querySelectorAll('h2')).find((h) => h.textContent?.includes('Ambulance Coordination Status'));
        return el?.parentElement?.parentElement?.innerText?.slice(0, 180) || '';
      }),
      dockVsFooter: await dockVsFooter(page),
    };
    await page.evaluate(() => window.scrollTo(0, 0));
    await shot(page, 'desktop-patient-overview.png');

    // Patient Hub - Profile
    await page.click('#patient-tab-profile');
    await page.waitForTimeout(200);
    report.desktop.patientProfile = await page.evaluate(() => {
      const f = document.querySelector('#patient-panel-profile');
      const p = f?.parentElement;
      const fr = f?.getBoundingClientRect();
      const pr = p?.getBoundingClientRect();
      return fr && pr ? { formW: Math.round(fr.width), centered: Math.abs((fr.left - pr.left) - (pr.right - fr.right)) <= 4 } : null;
    });
    await shot(page, 'desktop-patient-profile.png');

    // Patient Hub - Saved Hospitals
    await page.click('#patient-tab-saved');
    await page.waitForTimeout(200);
    report.desktop.patientSaved = await page.evaluate(() => {
      const btns = Array.from(document.querySelectorAll('#patient-panel-saved a'));
      const bottoms = btns.map((b) => Math.round(b.getBoundingClientRect().bottom));
      return {
        count: btns.length,
        bottoms,
        aligned: bottoms.length <= 1 || Math.max(...bottoms) - Math.min(...bottoms) <= 2,
      };
    });
    await shot(page, 'desktop-patient-saved.png');

    // Patient Hub - Contacts & Notifications
    await page.click('#patient-tab-contacts');
    await page.waitForTimeout(200);
    report.desktop.patientContacts = { overflow: await overflow(page), hasDemoNotConnected: await page.evaluate(() => document.body.innerText.includes('DEMO / NOT CONNECTED')) };
    await page.click('#patient-tab-notifications');
    await page.waitForTimeout(200);
    report.desktop.patientNotifications = { overflow: await overflow(page) };

    // === 2. DOCTORS & RECORDS (ALL 4 LOGGED-IN TABS + DOMAIN THEME SWITCHING) ===
    await page.locator('header nav button:has-text("Doctors & Records")').click();
    await page.waitForSelector('#care-tab-doctors', { timeout: 10000 });
    await page.waitForTimeout(250);
    report.desktop.doctorsTab = { theme: await theme(page), overflow: await overflow(page), dupSimulated: await dupSim(page) };

    await page.click('#care-tab-records');
    await page.waitForTimeout(250);
    report.desktop.doctorsRecords = { theme: await theme(page), overflow: await overflow(page) };
    await shot(page, 'desktop-doctors-records.png');

    await page.click('#care-tab-prescriptions');
    await page.waitForTimeout(250);
    report.desktop.doctorsPrescriptions = { theme: await theme(page), overflow: await overflow(page) };
    await shot(page, 'desktop-doctors-rx.png');

    await page.click('#care-tab-appointments');
    await page.waitForTimeout(250);
    report.desktop.doctorsAppointments = {
      theme: await theme(page),
      overflow: await overflow(page),
      layout: await page.evaluate(() => {
        const grid = document.querySelector('#care-panel-appointments')?.firstElementChild;
        const cards = grid ? Array.from(grid.children) : [];
        const gw = grid?.getBoundingClientRect().width || 1;
        return {
          cardCount: cards.length,
          gridWidth: Math.round(gw),
          cardWidths: cards.map((c) => Math.round(c.getBoundingClientRect().width)),
          balancedSingleCard: cards.length !== 1 || cards[0].getBoundingClientRect().width / gw > 0.9,
        };
      }),
    };
    await shot(page, 'desktop-doctors-appointments.png');

    // === 3. THEME RESET CHECK (/hospitals) ===
    await page.locator('header nav button:has-text("Hospitals")').click();
    await page.waitForTimeout(400);
    report.desktop.themeResetToHospitals = { theme: await theme(page), overflow: await overflow(page), mapLegendVsZoom: await legendVsZoom(page) };

    // === 4. AMBULANCE (LOGGED IN — verify real active ambulance card & NOT DISPATCHED!) ===
    await page.locator('header nav button:has-text("Ambulance")').click();
    await page.waitForTimeout(500);
    report.desktop.ambulanceLoggedIn = {
      theme: await theme(page),
      overflow: await overflow(page),
      dupSimulated: await dupSim(page),
      hasNotDispatched: await page.evaluate(() => /NOT DISPATCHED/i.test(document.body.innerText)),
      unitHeading: await page.evaluate(() => Array.from(document.querySelectorAll('h2')).map((h) => h.textContent.trim()).slice(0, 3)),
    };
    await shot(page, 'desktop-ambulance-loggedin.png');

    // === 5. EMERGENCY (LOGGED IN) ===
    await page.locator('header nav button:has-text("Match Finder")').click();
    await page.waitForTimeout(700);
    report.desktop.emergency = {
      theme: await theme(page),
      overflow: await overflow(page),
      mapLegendVsZoom: await legendVsZoom(page),
      dupSimulated: await dupSim(page),
      has112: await page.evaluate(() => Boolean(document.querySelector('a[href="tel:112"]'))),
    };

    // === 6. TABLET 768x1024 ===
    console.log('=== TABLET 768x1024 ===');
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.waitForTimeout(350);
    await page.evaluate(() => window.scrollTo(0, 0));
    report.tablet.emergency = { theme: await theme(page), overflow: await overflow(page), mapLegendVsZoom: await legendVsZoom(page) };
    await shot(page, 'tablet-emergency.png');

    await page.locator('button[aria-label="Open menu"]').click();
    await page.waitForTimeout(150);
    await page.locator('#mobile-nav-drawer button:has-text("Patient Hub")').click();
    await page.waitForTimeout(350);
    report.tablet.patient = { theme: await theme(page), overflow: await overflow(page) };
    await shot(page, 'tablet-patient.png');

    // === 7. MOBILE 390x844 (CRITICAL PHASE 1.3C-5 TEST!) ===
    console.log('=== MOBILE 390x844 ===');
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(350);

    // /emergency via mobile drawer
    await page.locator('button[aria-label="Open menu"]').click();
    await page.waitForTimeout(150);
    await page.locator('#mobile-nav-drawer button:has-text("Match Finder")').click();
    await page.waitForSelector('nav[aria-label="Jump to emergency section"] a', { timeout: 10000 });
    await page.waitForTimeout(600);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(200);

    const mobileEmergencyOverflow = await overflow(page);
    const initial = await jumpState(page);

    // Click 2. Matches
    await page.evaluate(() => document.querySelector('nav[aria-label="Jump to emergency section"] a[href="#emergency-matches"]')?.click());
    await page.waitForTimeout(450);
    const afterClickMatches = await jumpState(page);
    const matchesPos = await page.evaluate(() => ({
      scrollY: Math.round(window.scrollY),
      top: Math.round(document.getElementById('emergency-matches')?.getBoundingClientRect().top ?? -9999),
    }));
    await shot(page, 'mobile-emergency-matches-view.png');

    // Reset to top -> click Map View
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(200);
    await page.evaluate(() => document.querySelector('nav[aria-label="Jump to emergency section"] a[href="#emergency-map"]')?.click());
    await page.waitForTimeout(450);
    const afterClickMap = await jumpState(page);

    // Reset to top -> click 1. Details
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(200);
    await page.evaluate(() => document.querySelector('nav[aria-label="Jump to emergency section"] a[href="#emergency-details"]')?.click());
    await page.waitForTimeout(400);
    const afterClickDetails = await jumpState(page);

    // Manual scroll to Map View
    await page.evaluate(() => {
      const el = document.getElementById('emergency-map');
      if (el) window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 96);
    });
    await page.waitForTimeout(300);
    const afterManualMap = await jumpState(page);

    // Manual scroll to Matches
    await page.evaluate(() => {
      const el = document.getElementById('emergency-matches');
      if (el) window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 96);
    });
    await page.waitForTimeout(300);
    const afterManualMatches = await jumpState(page);

    const mobileFooter = await dockVsFooter(page);
    await shot(page, 'mobile-footer.png');

    report.mobile.emergency = {
      overflow: mobileEmergencyOverflow,
      matchesPos,
      jumpNav: { initial, afterClickMatches, afterClickMap, afterClickDetails, afterManualMap, afterManualMatches },
      dockVsFooter: mobileFooter,
    };

    // Mobile /doctors horizontal tabs
    await page.locator('button[aria-label="Open menu"]').click();
    await page.waitForTimeout(150);
    await page.locator('#mobile-nav-drawer button:has-text("Doctors & Records")').click();
    await page.waitForTimeout(400);
    report.mobile.doctors = {
      overflow: await overflow(page),
      tabs: await page.evaluate(() => {
        const tl = document.querySelector('[role="tablist"]');
        return tl ? {
          scrollbarWidth: window.getComputedStyle(tl).scrollbarWidth,
          hasNoScrollbarClass: tl.classList.contains('no-scrollbar'),
          scrollWidth: tl.scrollWidth,
          clientWidth: tl.clientWidth,
          horizontallyScrollable: tl.scrollWidth > tl.clientWidth,
        } : null;
      }),
    };
    await shot(page, 'mobile-doctors-tabs.png');

    // Mobile /patient + Sign Out toast
    await page.locator('button[aria-label="Open menu"]').click();
    await page.waitForTimeout(150);
    await page.locator('#mobile-nav-drawer button:has-text("Patient Hub")').click();
    await page.waitForTimeout(400);
    report.mobile.patient = { overflow: await overflow(page), theme: await theme(page) };
    await shot(page, 'mobile-patient-overview.png');

    // Logout test + mobile toast check
    await page.locator('button[aria-label="Open menu"]').click();
    await page.waitForTimeout(150);
    await page.locator('#mobile-nav-drawer button:has-text("Sign Out")').click();
    await page.waitForTimeout(600);
    report.auth.loggedOut = true;
    report.auth.loggedOutPath = new URL(page.url()).pathname;
    report.mobile.logoutToast = await page.evaluate(() => {
      const toast = document.querySelector('[role="status"][aria-live], [role="alert"][aria-live]');
      const dock = document.querySelector('[aria-label="Quick access shortcuts"]');
      const tr = toast?.getBoundingClientRect() || null;
      const dr = dock?.getBoundingClientRect() || null;
      return {
        present: Boolean(toast),
        text: (toast?.textContent || '').trim(),
        ariaLive: toast?.getAttribute('aria-live') || null,
        fitsIn390: tr ? tr.left >= 0 && tr.right <= 390 : null,
        overlapDock: tr && dr ? !(tr.right <= dr.left || tr.left >= dr.right || tr.bottom <= dr.top || tr.top >= dr.bottom) : false,
        rect: tr ? { left: Math.round(tr.left), top: Math.round(tr.top), right: Math.round(tr.right), bottom: Math.round(tr.bottom) } : null,
      };
    });
    await shot(page, 'mobile-logout-toast.png');

    await context.close();
  } finally {
    fs.writeFileSync(path.join(OUT_DIR, 'final-verification-report.json'), JSON.stringify(report, null, 2));
    await browser.close();
  }

  console.log('=== FINAL VERIFICATION COMPLETE ===');
  console.log(JSON.stringify(report, null, 2));
}

run().catch((err) => {
  console.error('VERIFY_ALL_ERR:', err);
  process.exit(1);
});
