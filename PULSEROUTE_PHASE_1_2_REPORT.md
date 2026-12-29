# PULSEROUTE — Phase 1.2 Report: Accessible Components & Forms

**Date:** 20 December 2026  
**Phase 1.1 Closed & Tagged:** `d65172e` (`tag: phase-1-1-complete` and `tag: pre-phase-1-2-checkpoint`)  
**Scope:** Accessible shared primitives (`AccessibleTabs`, `AccessibleDialog`), meaningful labels on all remaining unlabelled form controls, keyboard-accessible hospital match cards, WAI-ARIA tab patterns, and modal/drawer dialog focus management. **Zero backend, auth, DB, dependency, or dashboard-redesign changes.**

---

## 1. Part A — Phase 1.1 Closure Summary
- Verified branch `main`, reviewed `git diff --stat` (`17` modified files + `tokens.css` + `PULSEROUTE_PHASE_1_1_REPORT.md`, zero unrelated files or secrets).
- Verified `pytest -v backend/tests/test_security.py` (`12 passed, 0 failed`, `8.89s`) and `npm run build` (`12.19s`).
- Committed as **`d65172e`** (`feat(ui): complete phase 1.1 design tokens, accessibility foundation, and local leaflet css`).
- Created annotated tags **`phase-1-1-complete`** and **`pre-phase-1-2-checkpoint`** pointing to `d65172e`.

---

## 2. Part B — Phase 1.2 Changes

### Reusable Zero-Dependency Primitives Created
- `frontend/src/components/AccessibleTabs.jsx` — WAI-ARIA `tablist` / `tab` / `aria-selected` / `aria-controls`, roving `tabIndex`, and `ArrowLeft`/`ArrowRight`/`Home`/`End` keyboard navigation (`pill` and `segmented` variants). Used only for in-page tab panels, never route navigation links.
- `frontend/src/components/AccessibleDialog.jsx` — `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, `aria-describedby`, `Escape`-to-close, initial focus placement inside dialog, Tab/Shift+Tab focus containment, backdrop click close, and **focus restoration** to triggering element on close.

### Files Modified
1. **`HospitalPortalPage.jsx`** — Labelled all `12` previously unlabelled controls (`portal-hospital-select`, `accept-note-<id>`, `reject-reason-<id>` with `aria-required` + `aria-describedby` help text + `aria-expanded`/`aria-controls` on toggle button, and all `9` capacity editor inputs/textareas).
2. **`PatientDashboard.jsx`** — Labelled all `10` previously unlabelled controls (`profile-*` 7 fields + `contact-*` 3 required fields with `aria-required`) and upgraded the 6-tab bar to `AccessibleTabs` + `role="tabpanel"`.
3. **`AmbulancePage.jsx`** — Labelled all `4` `<select>` controls (`self-destination-hospital`, `amb-pickup-location`, `amb-destination-hospital`, `amb-vehicle-type`) and upgraded the Ambulance/Own Transport switch to `AccessibleTabs` (`segmented`) + `role="tabpanel"`.
4. **`HospitalsPage.jsx`** — Labelled all `3` filter controls (`hospital-search` `type="search"`, `hospital-speciality-filter`, `hospital-icu-only`).
5. **`AssistantDrawer.jsx`** — Wrapped drawer in `AccessibleDialog` (`labelledBy="assistant-dialog-title"`, `describedBy="assistant-dialog-disclaimer"`) and labelled chat input (`assistant-message-input`). *(Ordinary mobile nav drawer in `Navbar.jsx` was intentionally NOT given a focus trap.)*
6. **`DoctorsRecordsPage.jsx`** — Upgraded 4-tab strip to `AccessibleTabs` + `role="tabpanel"`, upgraded consultation booking modal to `AccessibleDialog`, added `id="medical-doc-upload"` with `sr-only` on the file input, and added `aria-required="true"` on modal inputs.
7. **`LoginPage.jsx`** — Upgraded Sign In / Patient Sign Up switcher to `AccessibleTabs` (`segmented`) + `role="tabpanel"`, added `role="alert"` on error boxes, and added `aria-describedby="reg-password-hint"` on the registration password field.
8. **`LandingPage.jsx`** — Upgraded hero scenario preview switcher (`Cardiac` / `Stroke` / `Maternity`) to `AccessibleTabs` (`segmented`) + `role="tabpanel"`.
9. **`EmergencyMatchPage.jsx`** — Replaced clickable `<div onClick={...}>` with semantic `<article>` card + keyboard-focusable `<button type="button" aria-pressed={isSelected}>` (avoiding nested interactive elements!) and added `role="alert"` on `formError`.

---

## 3. Verification Results

1. **Static JSX accessibility scan (Python regex across all `frontend/src/**/*.jsx`):**
   - Unlabelled form controls (incl. file input): **`0`** *(down from `31`)*
   - Non-semantic clickable `<div>`s: **`0`** *(down from `1`)*
   - ARIA pattern sites (`tablist`, `tabpanel`, `dialog`, `aria-modal`, `role="alert"`): **`23`**
2. **Static security scan:** **`CLEAN`** (zero `dangerouslySetInnerHTML`, zero `loginAsRole`, zero `localStorage.setItem`).
3. **Backend security suite (`pytest -v backend/tests/test_security.py`):** **`12 passed, 0 failed`** (`8.72s`).
4. **Frontend production build (`npm run build --prefix frontend`):** **Passed** (`13.65s`, `1618 modules transformed`; `index-Deb8brgj.css 58.72 kB`, `index-DlomE43W.js 547.27 kB`).
5. **Backend / auth / DB / dependency changes:** **None.**

---

## 4. Remaining Limitations (Honest Assessment)
- **Live browser keyboard/screen-reader testing (Playwright + NVDA/VoiceOver)** is not installed in this environment; focus placement, Tab trapping, Escape close, and Arrow-key tab cycling were verified by code review and static JSX scanning rather than automated Chromium interaction. **Full WCAG 2.2 AA compliance is NOT claimed.**
- **Domain colour rollout** (amber ambulance pins/routes, violet capacity bars, indigo doctor accents, rose family section) is deferred to **Phase 1.3–1.4**.
- **Bundle chunk warning (`547.27 kB`)** and consistent page-level `loading`/`offline`/`error` cards are deferred to **Phase 1.5**.

---

**Phase 1.2 complete — stopped and awaiting your review before starting Phase 1.3.**
