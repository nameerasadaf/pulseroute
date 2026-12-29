# PULSEROUTE — Phase 1.0 Product UI & Accessibility Audit

**Audit Date:** 20 December 2026  
**Baseline Git Reference:** `d436458` (housekeeping commit directly after `stage-0-5-complete` / `059f6df`)  
**Scope:** Complete read-only UI, UX, accessibility, responsive, and PWA-readiness audit. **Zero redesign edits, zero package installs, zero backend/auth/DB changes.**

---

## Baseline Verification Summary

- **Git housekeeping (Step 1):** Added `backend/data/sessions.json` and `backend/data/audit.jsonl` to `.gitignore`, untracked via `git rm --cached` (local files preserved intact: `245 B` and `3.2 KB`), committed separately as **`d436458`**.
- **Backend security suite (`pytest -v backend/tests/test_security.py`):** **`12 passed, 0 failed`** (`8.74s`, 1 Starlette/AnyIO deprecation warning).
- **Frontend production build (`npm run build --prefix frontend`):** **Passed** (`12.68s`; `dist/index.html 1.27 kB`, `index-BtfwsPGk.css 41.44 kB`, `index-t0DJ86Ws.js 539.94 kB`).

---

## 1. Current UI Structure & Page Inventory

### Global Shell (`frontend/src/App.jsx`)
- `EmergencyDisclaimerBar.jsx` — Top 112 bar + prototype disclaimer.
- `Navbar.jsx` — Sticky top bar, role-aware nav links, Smart Assistant trigger, notification bell (desktop + mobile drawer), auth controls, SOS button.
- `Footer.jsx` — 4-column footer with Hyderabad pilot demo address, `112` badge, and emergency disclaimer.
- `AssistantDrawer.jsx` — Slide-over right drawer for safe non-diagnostic AI helper.
- `Toast.jsx` — Fixed bottom-right transient toast.
- Shared primitives: `PulseRouteLogo.jsx`, `StatusBadge.jsx` (`SimulatedBadge`, `FreshnessBadge`, `AcceptanceBadge`, `TierBadge`), `LeafletMap.jsx`.

### Pages (10 Routes + Catch-All)

| Route | Component | Audience | Primary Purpose | Current Visual Tone |
|-------|-----------|----------|-----------------|---------------------|
| `/` | `LandingPage.jsx` | Public | Hero, live matching preview, stats, how it works, features, benefits, CTA | Navy / Medical Blue / Teal |
| `/login` | `LoginPage.jsx` | Public | Email+password login, Patient sign-up, sandbox email prefill cards | Navy / Medical Blue / Teal |
| `/emergency` | `EmergencyMatchPage.jsx` | Public / Patient | Emergency form, category buttons, Hyderabad location selector, Leaflet map, ranked hospital cards | Navy / Teal / Red |
| `/patient` | `PatientDashboard.jsx` | Patient *(auth-gated)* | 6 tabs: Overview, History, Medical Profile, Saved Hospitals, Family Contacts, Notifications | Navy / Medical Blue / Teal |
| `/hospitals` | `HospitalsPage.jsx` | Public | Searchable/filterable Hyderabad demo directory + toggleable map | Navy / Medical Blue / Teal |
| `/hospitals/:id` | `HospitalDetailPage.jsx` | Public | Capacity bars, specialities, facilities, equipment, doctors, route map | Navy / Teal / Indigo |
| `/hospital-portal` | `HospitalPortalPage.jsx` | Hospital/Admin *(auth-gated)* | KPI strip, incoming requests accept/reject, capacity editor, `#staff-alerts` | Navy / Medical Blue / Teal |
| `/ambulance` | `AmbulancePage.jsx` | Public / Patient | Simulated ambulance vs own transport toggle, 6-stage timeline, tracking map | Medical Blue / Red |
| `/doctors` | `DoctorsRecordsPage.jsx` | Public / Auth tabs | Doctor directory, records *(auth)*, sample E-Rx *(auth)*, follow-ups *(auth)* | Navy / Medical Blue / Sky |
| `/admin` | `AdminDashboardPage.jsx` | Platform Admin *(auth-gated)* | Network KPIs, hospital capacity registry, all requests table | Navy / Slate / Teal |
| `*` | `LandingPage.jsx` | Public | Silently renders landing page instead of a dedicated 404 screen | — |

---

## 2. Problems Identified (Grouped by Severity)

### Critical / High Usability & Clarity Issues
1. **Unlabelled form controls (30 visible inputs/selects/textareas lack `id`/`htmlFor`/`aria-label`)** — Screen readers cannot announce field purpose across:
   - `HospitalPortalPage.jsx` (12 controls: hospital switcher, accept/reject note inputs, all 9 capacity editor inputs/textareas)
   - `PatientDashboard.jsx` (10 controls: all 7 profile inputs + 3 add-contact inputs)
   - `AmbulancePage.jsx` (4 `<select>` controls)
   - `HospitalsPage.jsx` (3 controls: search, speciality filter, ICU checkbox)
   - `AssistantDrawer.jsx` (1 chat `<input>`)
   - *(Plus 1 visually hidden file input wrapped in `<label>` in `DoctorsRecordsPage.jsx:219`.)*
2. **Missing reduced-motion, skip-to-content, focus-visible ring standards, and live regions** — Zero occurrences of `prefers-reduced-motion`, skip link, `focus-visible`, `aria-live`, `role="dialog"`, `aria-modal`, or `Escape` key closing in `frontend/src`.
3. **External CDN dependencies block offline / PWA readiness** — `index.html` loads Google Fonts (`fonts.googleapis.com`) and Leaflet CSS (`unpkg.com`) from external CDNs with zero local bundled fallback. No `manifest.webmanifest`, no `public/` icons, no service worker.
4. **Domain colour confusion** — Everything currently uses Navy + Medical Blue + Teal + Red. Ambulance pins use **emergency red** (confusing ambulance vs life-threatening alert!), capacity/beds use blue/indigo instead of **violet**, doctors share teal/blue instead of **indigo**, family uses sky/emerald instead of **rose**, and pharmacy/affordability tokens do not exist yet.

### Medium Usability, State & Workflow Issues
5. **Non-semantic clickable hospital card** — `EmergencyMatchPage.jsx:540` attaches `onClick` to a `<div>` without `role="button"`, `tabIndex`, or Enter/Space keyboard handling.
6. **Missing explicit `offline`, `error`, and `loading` states across pages** — Only `PatientDashboard.jsx` handles `loading`; `HospitalsPage`, `HospitalDetailPage`, `EmergencyMatchPage`, `HospitalPortalPage`, `DoctorsRecordsPage`, and `AdminDashboardPage` show brief flash states or silent fallbacks during initial `/api/auth/me` restore or API failures.
7. **28 micro-text (`9px–10px`) occurrences** — Across `EmergencyMatchPage` (6), `HospitalsPage` (5), `LandingPage` (5), `AmbulancePage` (4), `PatientDashboard` (4), `HospitalPortalPage` (1), `LeafletMap` (1), `Navbar` (1), `PulseRouteLogo` (1). Too small to read reliably on mobile screens during stressful emergencies.
8. **Silent 404 fallback** — Unknown routes render `LandingPage` instead of a clear "Page Not Found" view with quick links to `112`, `/emergency`, and `/`.
9. **Inline error & feedback clarity** — `EmergencyMatchPage` validation errors appear only near the bottom submit button (far from the missing field on mobile); `PatientDashboard` profile/contact forms lack inline field validation messages.
10. **Mobile navigation gaps** — Smart Assistant button and API/Local Demo status indicator are hidden on tablet/mobile header (`hidden xl:inline-flex`); `EmergencyDisclaimerBar` hides core instruction text on narrow phones (`hidden sm:inline`).
11. **Single monolithic bundle (`539.94 kB`)** — Triggers Vite's >500 kB chunk warning; no route-level `React.lazy` code splitting.

### Low Polish & Consistency Issues
12. **Mixed terminology** — Navbar uses `"Patient Hub"` / `"Match Finder"` / `"Doctors & Records"` while Footer uses `"Patient Dashboard"` / `"Intelligent Hospital Matching"` / `"Doctor & Records Support"`.
13. **Ambulance unauthenticated UX** — `/ambulance` lets logged-out users view the simulated form & toggle, yet submitting requires backend auth and shows a generic error toast rather than an upfront sign-in nudge (while keeping `112` prominent).
14. **Dense card metadata** — `EmergencyMatchPage` hospital cards pack rank, tier, nearest badge, district, beds/ICU/ER/doctors, 6 mini progress bars, 6 reason/warning lines, acceptance badge, freshness badge, and 2 action buttons into one block; collapsible "Score breakdown" details would cut visual clutter dramatically on mobile.
15. **Tables on small screens** — `PatientDashboard` history, `DoctorsRecordsPage` E-Rx, and `AdminDashboardPage` registry rely on horizontal scrolling without stacked mobile card summaries.
16. **Anchor scroll fragility** — `Navbar.jsx` uses `setTimeout(..., 120/150)` to scroll to `#how-it-works` / `#staff-alerts` after route changes.

---

## 3. Accessibility Findings (WCAG 2.1 AA)

### 3.1 Exact Contrast Math for the Approved 9-Domain Palette

| Domain | Base Hex | vs `#FFFFFF` | vs `#F6F9FC` | Small-Text / Filled-Button Guidance |
|--------|----------|--------------|--------------|-------------------------------------|
| Emergency (coral/red) | `#C9433A` | **4.83:1 (AA)** | **4.57:1 (AA)** | Safe directly for white-text buttons & text on light surfaces. |
| Ambulance & Routes (amber/orange) | `#C77717` | 3.45:1 *(AA-Lg)* | 3.27:1 *(AA-Lg)* | **Use `#9A5A0F` (5.3:1) for small text / white-text buttons**; reserve `#C77717` for borders, icons, map pins, progress fills. |
| Hospitals (teal) | `#147D72` | **4.99:1 (AA)** | **4.73:1 (AA)** | Safe directly for white-text buttons & text. |
| Capacity (violet) | `#7547A8` | **6.52:1 (AA)** | **6.17:1 (AA)** | Safe directly (excellent contrast). |
| Doctors (indigo) | `#315EA8` | **6.37:1 (AA)** | **6.03:1 (AA)** | Safe directly (excellent contrast). |
| Pharmacy (leaf green) | `#47833B` | **4.59:1 (AA)** | 4.34:1 *(AA-Lg)* | Safe on white; **use `#3A6E30` (5.8:1)** on `#F6F9FC` neutral surfaces. |
| Affordability (gold) | `#997016` | 4.48:1 *(AA-Lg)* | 4.24:1 *(AA-Lg)* | **Use `#856010` (5.7:1) for small text / white-text buttons**; reserve `#997016` for icons, borders, highlights. |
| Records (sky blue) | `#327FAD` | 4.40:1 *(AA-Lg)* | 4.16:1 *(AA-Lg)* | **Use `#26668C` (6.3:1) for small text / white-text buttons**; reserve `#327FAD` for icons, borders, accents. |
| Family (rose) | `#B04C88` | **4.96:1 (AA)** | **4.69:1 (AA)** | Safe directly for white-text buttons & text. |

### 3.2 Structural A11y Checklist
- **Keyboard navigation & visible focus:** Add global `:focus-visible` outline (`2px solid` + offset), convert clickable `<div>` card in `EmergencyMatchPage` to semantic `<button>` / radio-group card, add Escape-to-close + focus trap on `AssistantDrawer` and `DoctorsRecordsPage` booking modal.
- **Screen readers:** Label all 30 unlabelled form controls; add `role="dialog" aria-modal="true" aria-labelledby=...` to drawer/modal; add `aria-live="polite"` to `Toast.jsx` and request status alerts; add skip-to-content link in `App.jsx` targeting `<main id="main-content">`.
- **Touch targets:** Enforce minimum `44×44px` hit areas on mobile icon buttons (currently `p-1.5` / `p-2` around `14px–16px` icons ≈ `28–32px`, below WCAG 2.5.8 / mobile emergency ergonomics!).
- **Reduced motion:** Wrap `.pr-pulse-ring` and `.animate-fade-up` in `@media (prefers-reduced-motion: reduce)` disabling non-essential animation.
- **Emergency & honesty cues:** `112` button stays unmistakable in `#C9433A`; never rely solely on colour to communicate `SIMULATED`, `STALE`, `UNCONFIRMED`, or `REJECTED` (always pair icon + clear text label — already strong in `StatusBadge.jsx`!).

---

## 4. Mobile & Desktop Usability Findings

- **Smartphone (`360px–390px`):**
  - Hero, form, and directory stack cleanly, **but** `EmergencyMatchPage` puts the entire form *above* the map and ranked hospitals (users must scroll past ~1000px to see matches after switching categories!). Add a crisp mobile jump pill (`Jump to Ranked Matches (8) ↓`).
  - Dense 6-column score bars wrap to 3×2 cleanly but labels use `10px`.
  - Leaflet map (`340px–520px` height) can trap scroll/touch gestures on phones; `scrollWheelZoom: false` is good, adding a compact `260px` height on mobile improves thumb scrolling.
  - Data tables require sideways scrolling without visual scroll cues or mobile card layouts.
- **Tablet (`768px–1024px`):**
  - Top bar collapses into hamburger at `lg` (`1024px`), leaving nice breathing room, though `Notifications` bell only renders inside `sm:flex` desktop bar and mobile drawer — good after Stage 0.4!
- **Desktop (`1280px–1440px`):**
  - Clean max-width (`max-w-7xl`) rhythm, strong typography (`Plus Jakarta Sans` + `Inter`), calm neutral `#F6F9FC` canvas. Needs consistent domain colour differentiation across cards/icons/section headers and route-based code splitting.
- **PWA Readiness:** Currently **0% installable** (no manifest, no icons, no service worker, external CDN fonts/CSS). Phase 1 should prepare responsive shells, local bundled Leaflet CSS, and clean design tokens ready for **PULSE LITE** PWA installation in the dedicated offline phase.

---

## 5. Recommended Design System & Reusable Components

### 5.1 Tailwind Functional Token Extension (`tailwind.config.js`)
Keep neutral surfaces (`#F6F9FC`, `#FFFFFF`, `#0B1F3A` slate/navy text) and add structured semantic domain tokens (`base`, `text` AA-safe darker shade, `soft` tint, `border`):
- `domain-emergency`: `#C9433A` / text `#A8322A` / soft `#FDF2F1`
- `domain-route`: `#C77717` / text `#9A5A0F` / soft `#FEF7EC`
- `domain-hospital`: `#147D72` / text `#10635A` / soft `#EAF7F5`
- `domain-capacity`: `#7547A8` / text `#5E3887` / soft `#F3EEF9`
- `domain-doctor`: `#315EA8` / text `#274B87` / soft `#EEF3FA`
- `domain-pharmacy`: `#47833B` / text `#3A6E30` / soft `#EFF6ED`
- `domain-afford`: `#997016` / text `#856010` / soft `#FAF4E6`
- `domain-records`: `#327FAD` / text `#26668C` / soft `#EDF5FA`
- `domain-family`: `#B04C88` / text `#8E3B6D` / soft `#F8EEF4`

### 5.2 Reusable UI Components to Introduce (Incremental)
1. `PageHeader.jsx` — Standardized badge row (domain colour + `FreshnessBadge` / `SimulatedBadge`), H1, subtitle, primary/secondary actions.
2. `SectionTabs.jsx` — Accessible ARIA `tablist` / `tab` / `aria-selected` horizontal scrollable tab bar (replaces 3 duplicate tab strips in `PatientDashboard`, `DoctorsRecordsPage`, and `LoginPage`).
3. `FormField.jsx` — Enforces `id`, `htmlFor`, inline error message (`aria-invalid` + `aria-describedby`), and optional helper text on every input.
4. `StateCard.jsx` — Unified `loading`, `empty`, `error`, `offline`, and `auth-required` cards with clear recovery CTAs.
5. `DomainPill.jsx` / `CapacityMeter.jsx` — Consistent domain-coloured badges and accessible violet capacity bars with text ratios.
6. `ResponsiveTable.jsx` — Desktop table + mobile stacked card list for emergency history, E-Rx, and admin registries.
7. `NotFoundPage.jsx` — Clear 404 screen with `112`, `/emergency`, and `/` actions.
8. `AccessibleModal.jsx` / `DrawerShell.jsx` — `role="dialog"`, `aria-modal`, `Escape` handling, and focus restoration.

---

## 6. Prioritised, Incremental Implementation Roadmap

| Stage | Scope | Priority | Risk |
|-------|-------|----------|------|
| **Phase 1.1** | Add **9-domain colour tokens** (with AA-safe `-text` shades), `prefers-reduced-motion`, global `:focus-visible`, skip link, minimum `44px` mobile touch targets, replace `9–10px` micro-text (`>= 11px`/`12px`), bundle Leaflet CSS locally (`import 'leaflet/dist/leaflet.css'`). | **P0** | Low |
| **Phase 1.2** | Introduce shared primitives (`PageHeader`, `SectionTabs`, `FormField`, `StateCard`, `AccessibleModal`, `NotFoundPage`) and fix all **30 unlabelled form controls**, `aria-live` toasts, `EmergencyMatchPage` semantic card selection, and Escape/focus traps on modals & drawer. | **P0** | Low–Med |
| **Phase 1.3** | Apply domain colours & clean visual hierarchy page-by-page: `EmergencyDisclaimerBar`, `Navbar` (consistent labels + mobile utility clarity), `LandingPage`, `EmergencyMatchPage` (mobile jump-to-matches + collapsible score breakdown), `AmbulancePage` (amber/orange routing theme!), `HospitalsPage`/`HospitalDetailPage` (teal + violet capacity!). | **P1** | Medium |
| **Phase 1.4** | Polish `PatientDashboard` (rose family tab, sky records tab, responsive history cards), `HospitalPortalPage`, `DoctorsRecordsPage` (indigo doctors, green future-ready placeholder labels omitted until Phase 2+ — no fake features!), `AdminDashboardPage`, `LoginPage` + inline validation. | **P1** | Low–Med |
| **Phase 1.5** | Performance & resilience pass: `React.lazy` route code splitting (remove >500 kB chunk warning), consistent `loading`/`offline`/`error` states across all pages, responsive verification sweep (`360px`, `390px`, `768px`, `1024px`, `1440px`), and full regression run. | **P2** | Low |

---

## 7. Files Likely to Require Modification

- **Design tokens & global CSS:** `frontend/tailwind.config.js`, `frontend/src/index.css`, `frontend/index.html`, `frontend/src/main.jsx` (bundle `leaflet/dist/leaflet.css`).
- **New reusable UI primitives:** `frontend/src/components/{PageHeader,SectionTabs,FormField,StateCard,CapacityMeter,AccessibleModal,ResponsiveTable}.jsx`, `frontend/src/pages/NotFoundPage.jsx`.
- **Existing components to refine:** `Navbar.jsx`, `Footer.jsx`, `EmergencyDisclaimerBar.jsx`, `StatusBadge.jsx`, `AssistantDrawer.jsx`, `LeafletMap.jsx` (amber ambulance pin!), `Toast.jsx`, `App.jsx` (`React.lazy` + skip link + 404 route).
- **Pages to refine:** All 10 pages in `frontend/src/pages/`.
- **Backend / Auth / DB files:** **None** (zero API or security changes needed for Phase 1 UI work!).

---

## 8. Risks & Regression-Testing Requirements

- **Key Risks:**
  1. Breaking Stage 0.2 auth flows or Stage 0.4 bug fixes (`?tab=` sync, `?hospitalId=`, matching score parity, `<FreshnessBadge />`) during UI refactoring.
  2. Accidentally blurring `SIMULATED` / `UNCONFIRMED` visual cues while polishing cards.
  3. Introducing contrast regressions when applying lighter domain colours (`#C77717`, `#997016`, `#327FAD`).
  4. Map marker/popup regressions when switching ambulance pins to amber/orange (must keep `escapeHtml()` intact!).
- **Mandatory Verification After Every Phase 1 Stage:**
  - `pytest -v backend/tests/test_security.py` (`12/12` must stay green).
  - `npm run build --prefix frontend` (zero errors, monitor chunk split sizes).
  - Cross-language Python/JS matching parity check (56 pairs, 0 diffs).
  - Static security check (zero `dangerouslySetInnerHTML`, zero `localStorage.setItem`, zero `loginAsRole`).
  - Accessibility static check (zero unlabelled visible inputs, zero clickable `<div>`s, `prefers-reduced-motion` present, contrast verified ≥ 4.5:1 on small text).
  - Functional regression review covering all 4 roles, `?tab=`, `?hospitalId=`, invalid IDs, empty states, and simulated/unconfirmed honesty badges.

---

**Audit complete — stopped and awaiting your review before starting Phase 1.1.**
