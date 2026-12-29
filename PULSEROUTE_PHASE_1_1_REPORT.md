# PULSEROUTE — Phase 1.1 Report: Design Tokens & Accessibility Foundation

**Date:** 20 December 2026  
**Pre-Phase-1.1 Git Checkpoint:** `dbe4b46` (`tag: pre-phase-1-1-checkpoint`, committing `PULSEROUTE_PHASE_1_0_UI_AUDIT.md`)  
**Previous Checkpoints Preserved:** `stage-0-5-complete` (`059f6df`), housekeeping (`d436458`)  
**Scope:** Shared design tokens, basic accessibility foundation, micro-text/touch-target baseline, and local Leaflet CSS bundling. **Zero backend, auth, matching, package, or dashboard-redesign changes.**

---

## 1. Files Created / Modified

- **Created:**
  - `frontend/src/styles/tokens.css` — central CSS custom-property token system (brand colours, 9 domain palettes with AA-safe `-text`/`-soft`/`-border` companions, typography, radii, shadows, focus ring, `44px` touch target, transitions).
- **Modified:**
  - `frontend/tailwind.config.js` — added `domain.*` functional colour tokens (`emergency`, `route`, `hospital`, `capacity`, `doctor`, `pharmacy`, `afford`, `records`, `family`), aligned `tealcare` (`#147D72`) and `emergency` (`#C9433A`), added `touch`, `borderRadius`, and `transitionDuration` tokens.
  - `frontend/src/index.css` — imported `tokens.css`, added global `:focus-visible` indicator, `.skip-link`, `.touch-target` (`44×44px` mobile), minimum `44px` mobile height on `.btn-*` / `.input-field`, adopted `bg-domain-emergency` / `bg-domain-hospital` on buttons, and added `@media (prefers-reduced-motion: reduce)`.
  - `frontend/src/main.jsx` — bundled `leaflet/dist/leaflet.css` locally.
  - `frontend/index.html` — removed external `unpkg.com` Leaflet CSS link.
  - `frontend/src/App.jsx` — added skip-to-main-content link targeting `<main id="main-content" tabIndex={-1}>`.
  - `frontend/src/components/Toast.jsx` — added `role="status"|"alert"`, `aria-live="polite"|"assertive"`, `aria-atomic="true"`.
  - `frontend/src/components/Navbar.jsx` — added `aria-label="Primary navigation"` / `"Mobile navigation"`, `aria-expanded` / `aria-controls` on mobile toggle, `.touch-target` on icon buttons, richer unread bell `aria-label`, `bg-domain-emergency`, and `11px` badge text.
  - `frontend/src/components/AssistantDrawer.jsx`, `frontend/src/pages/DoctorsRecordsPage.jsx` — added `.touch-target` on close icon buttons.
  - `frontend/src/components/PulseRouteLogo.jsx`, `LeafletMap.jsx`, `LandingPage.jsx`, `EmergencyMatchPage.jsx`, `PatientDashboard.jsx`, `HospitalsPage.jsx`, `HospitalPortalPage.jsx`, `AmbulancePage.jsx` — upgraded all `28` occurrences of `9px–10px` micro-text to minimum `11px`, improved descriptive `aria-label`s on bookmark/remove buttons, and added `.touch-target` to mobile icon buttons.

---

## 2. 9-Domain Design Tokens & Verified Contrast Matrix

Calculated mathematically using WCAG relative luminance formula across `#FFFFFF`, `#F6F9FC` (page surface), and each domain's own `soft` tint background:

| Domain | Base Hex | Text Companion | Soft Tint | Border | Base on `#FFF` | Text on `#FFF` | Text on `#F6F9FC` | Text on Soft Tint |
|--------|----------|----------------|-----------|--------|----------------|----------------|-------------------|-------------------|
| Emergency | `#C9433A` | `#A8322A` | `#FDF2F1` | `#F5CCC9` | `4.83:1` AA | `6.66:1` AA | `6.30:1` AA | `6.07:1` AA |
| Ambulance & Routes | `#C77717` | `#9A5A0F` | `#FEF7EC` | `#F2D6B3` | `3.45:1` AA-Lg | `5.46:1` AA | `5.17:1` AA | `5.13:1` AA |
| Hospitals | `#147D72` | `#10635A` | `#EAF7F5` | `#B9E2DC` | `4.99:1` AA | `7.11:1` AA | `6.73:1` AA | `6.47:1` AA |
| Capacity | `#7547A8` | `#5E3887` | `#F3EEF9` | `#D8C9EB` | `6.52:1` AA | `8.78:1` AA | `8.31:1` AA | `7.70:1` AA |
| Doctors | `#315EA8` | `#274B87` | `#EEF3FA` | `#C7D6EE` | `6.37:1` AA | `8.60:1` AA | `8.14:1` AA | `7.71:1` AA |
| Pharmacy | `#47833B` | `#3A6E30` | `#EFF6ED` | `#C5DEC0` | `4.59:1` AA | `6.08:1` AA | `5.76:1` AA | `5.52:1` AA |
| Affordability | `#997016` | `#856010` | `#FAF4E6` | `#E8D5A8` | `4.48:1` AA-Lg | `5.71:1` AA | `5.40:1` AA | `5.21:1` AA |
| Records | `#327FAD` | `#26668C` | `#EDF5FA` | `#C1DCF0` | `4.40:1` AA-Lg | `6.25:1` AA | `5.91:1` AA | `5.66:1` AA |
| Family | `#B04C88` | `#8E3B6D` | `#F8EEF4` | `#E5C3D8` | `4.96:1` AA | `7.01:1` AA | `6.63:1` AA | `6.18:1` AA |

*Note: All 9 accessible `-text` tokens achieve **5.13:1 – 8.78:1** on white, neutral surface, own soft tint, and as white-on-text solid buttons.*

---

## 3. Verification Results

1. **Backend security suite (`pytest -v backend/tests/test_security.py`):** **`12 passed, 0 failed`** (`9.01s`).
2. **Frontend production build (`npm run build --prefix frontend`):** **Passed** (`14.68s`).
   - `dist/index.html` (`1.08 kB`, down from `1.27 kB` after removing CDN link)
   - `dist/assets/index-C43pdLqI.css` (`58.36 kB`, up from `41.44 kB` — confirms local Leaflet CSS + tokens bundled cleanly)
   - `dist/assets/index-BTueetOo.js` (`540.80 kB`)
3. **Compiled CSS verification:** Confirmed `leaflet-pane`, `leaflet-tile`, `prefers-reduced-motion`, `focus-visible`, `skip-link`, `--pr-emergency-base`, and `--pr-capacity-text` exist in `dist/assets/index-C43pdLqI.css`.
4. **Static accessibility & security scans:**
   - `text-[9px]` / `text-[10px]` micro-text: **`0` remaining** (all `28` upgraded — `27` via batch script + `1` in `Navbar.jsx`).
   - External `unpkg.com` Leaflet CDN links: **`0` remaining**.
   - Unsafe HTML / storage / login patterns (`dangerouslySetInnerHTML`, `loginAsRole`, `localStorage.setItem`): **`0` remaining**.
5. **Backend / auth / matching files touched:** **None.**

---

## 4. Remaining Limitations (Scheduled for Phase 1.2+)

- **Form labels (30 remaining controls)**, ARIA `tablist`/`tab` pattern, `role="dialog"` / `Escape` / focus traps on `AssistantDrawer` and consultation modal, and converting `EmergencyMatchPage`'s clickable `<div>` card to semantic keyboard-accessible controls are scheduled for **Phase 1.2**.
- **Full page-level application of all 9 domain colours** (e.g., amber ambulance pins, violet capacity bars, indigo doctor accents, rose family section) is deferred to **Phase 1.3–1.4** (intentionally not redesigned here).
- **No automated Chromium/Playwright visual or keyboard focus-order test** is installed in this environment, so **full WCAG 2.2 AA compliance is NOT claimed yet**.
- **External Google Fonts link** remains in `index.html` (graceful `system-ui` fallback exists); full local font bundling / offline shell is deferred to the **PULSE LITE PWA** phase.
- **Bundle chunk warning (`540.80 kB`)** remains until **Phase 1.5** (`React.lazy` code splitting).

---

**Phase 1.1 complete — stopped and waiting for your review before starting Phase 1.2.**
