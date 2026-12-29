# PULSEROUTE — Phase 1.3A: PULSE EMERGENCY UI Audit & Design Plan

**Date:** 20 December 2026  
**Baseline Git Reference:** `0231413` (`tag: phase-1-2-complete`)  
**Scope:** Read-only inspection and UX/UI design plan exclusively for the **PULSE EMERGENCY** journey (`/`, `/emergency`, `/ambulance`, `EmergencyDisclaimerBar`, `LeafletMap`). **Zero source files modified, zero backend/auth/matching changes, zero packages installed.**

---

## 1. Existing Emergency User Journey (As Built)

1. **Entry Points:**
   - Top `EmergencyDisclaimerBar` (`tel:112` link + simulated disclaimer).
   - `Navbar` **Get Emergency Help** button (`SOS` on phones) → `/emergency`.
   - `LandingPage` hero **Get Emergency Assistance** button & scenario preview CTA → `/emergency?category=<key>`.
   - `HospitalDetailPage` **Request Emergency Slot** button → `/emergency?hospitalId=<id>`.
   - `PatientDashboard` **New Emergency Request** button → `/emergency`.
2. **Emergency Reporting & Matching (`/emergency`, `EmergencyMatchPage.jsx` — 698 lines):**
   - Left column (`lg:col-span-5`): 7 plain-text category buttons, name, age, phone, optional speciality, Hyderabad preset location / GPS, situation summary, medical history, allergies, family contact, transport toggle (`Ambulance (Sim)` / `Own Transport`), and bottom submit button.
   - Right column (`lg:col-span-7`): Leaflet map (`340px`), ranking explanation banner, alternative care warning (when beds unavailable), and 8 ranked hospital `<article>` cards with capacity row, 6 mini progress bars, up to 6 reason/warning lines, `AcceptanceBadge`, `FreshnessBadge`, `View Details`, and `Select & Send Request`.
3. **Submission & Post-Submit:**
   - Calls `POST /api/emergency-requests` (status always starts as `Pending Hospital Confirmation`).
   - If `ambulance` selected, calls `POST /api/ambulances` and redirects to `/ambulance` (`AmbulancePage.jsx`).
   - If `self` selected, redirects to `/patient`.
4. **Ambulance Coordination (`/ambulance`, `AmbulancePage.jsx`):**
   - Segmented `AccessibleTabs` (`Ambulance (Demo)` / `Own Transportation`).
   - Shows prominent amber simulation disclaimer + `tel:112`, simulated unit/crew card, clickable 6-stage tracking timeline, new simulated request form, and `520px` Leaflet tracking map.

---

## 2. Problems & Usability Gaps Found in Existing Code

### High Priority (Safety, Stress Usability & Error Handling)
1. **Unhandled submission error when logged out (`EmergencyMatchPage.jsx:170–216`):** Clicking **Send Request** while signed out throws an uncaught `401` promise rejection because `handleSubmitRequest()` has `try { ... } finally { ... }` with **no `catch` block**. Users get no inline recovery link to `/login`.
2. **No upfront sign-in status or guest guidance on `/emergency` & `/ambulance`:** Logged-out users can fill out the entire form or click simulated ambulance timeline stages before discovering authentication is required to submit/update. *(Note: `112`, Smart Match Finder, Hospital Directory, and map MUST remain 100% open without login.)*
3. **Missing clear confirmation screen after submission:** Redirecting immediately to `/ambulance` or `/patient` with a transient 4.5s toast risks losing the crucial message: *"Request SUBMITTED — status is PENDING HOSPITAL CONFIRMATION (NOT accepted yet). Call 112 if symptoms worsen."*
4. **Mobile `112` CTA is too compact (`EmergencyDisclaimerBar.jsx:11–20`):** Hides `"Do not delay care completing forms."` below `sm:` and uses a small `py-0.5` pill instead of a stress-friendly high-contrast tap target.
5. **Overwhelming vertical mobile layout:** On phones, the entire form stacks above the map and ranked hospitals (~1,000px scroll to reach #1 recommended match after changing category).

### Medium Priority (Visual Hierarchy, Domain Colour Alignment & Clarity)
6. **Domain colour collisions (not aligned with Phase 1.1 tokens):**
   - `LeafletMap.jsx` renders the simulated **Ambulance pin** in **emergency red** (`#DC2626`) instead of **domain amber/orange (`#C77717`)** — visually confusing emergency alerts with vehicle markers!
   - `EmergencyMatchPage.jsx` uses **medical blue** for active category pills and ambulance toggle, **medical blue** for beds, and **teal** for doctors/match — instead of:
     - Emergency / SOS / active category urgency: **coral/red `#C9433A`** (`domain-emergency`)
     - Ambulance & route corridor: **amber/orange `#C77717` / `#9A5A0F`** (`domain-route`)
     - Hospitals & clinical match: **teal `#147D72`** (`domain-hospital`)
     - Beds / ICU / ER capacity: **violet `#7547A8`** (`domain-capacity`)
     - Doctors on duty: **indigo `#315EA8`** (`domain-doctor`)
7. **Plain text category buttons with no icons:** All 7 emergency categories are bare text rectangles, slowing visual scanning under stress.
8. **No user-reported urgency selector:** Currently collects category only. An optional **user-reported urgency tag** (*Immediate / Life-Threatening*, *Urgent*, *Rapid Assessment*) helps emergency staff prioritize — with clear copy stating *"Self-reported only — NOT an AI diagnosis or clinical triage score."*
9. **Dense ranked hospital cards:** 6 mini progress bars + 6 reason/warning lines stay permanently expanded on every single card across all 8 facilities, creating cognitive overload on mobile.
10. **No progressive disclosure for optional medical fields:** Optional `speciality`, `medical history`, `allergies`, and `family contact` take equal vertical weight alongside essential `category`, `location`, `patient name`, and `contact number`.
11. **Missing inline field-level error cues & `aria-pressed`:** Category buttons and transport toggles lack `aria-pressed={active}`, and `formError` appears only at the bottom of the form rather than next to the invalid field.

### Low Priority (Consistency & Copy Honesty)
12. **Copy distinction on ambulance state:** `AmbulancePage.jsx` uses `Sim ETA` inside a red danger box — switching to **amber `domain-route`** clearly separates route/ETA estimates from emergency alerts.
13. **Simulated route line styling:** Use amber dashed line for ambulance-to-pickup corridor and teal solid/dashed line for pickup-to-hospital corridor, keeping **`OSRM Estimate (No Live Traffic)`** and **`Simulated Corridor`** labels prominent.

---

## 3. Proposed PULSE EMERGENCY Screen Structure

### A. Persistent Top Emergency Strip (`EmergencyDisclaimerBar.jsx`)
- Crisp `#FDF2F1` soft coral background, `#C9433A` left indicator/icon, bold readable `112` button (`min-h-[36px]`, `#C9433A` fill / `#A8322A` hover, high contrast `4.83:1+`), short mobile copy: **`Emergency? Call 112 first`** + subtle `Simulated Demo Data` pill.

### B. Emergency Intake & Matching Screen (`/emergency`)
1. **Top Action & Safety Header (above the fold):**
   - Domain badge (`PULSE EMERGENCY`, `#C9433A`) + `Simulated Data` badge.
   - Calm, bold headline: *"Find a Clinically Suitable Hospital"*.
   - **High-visibility SOS strip:** *"Do not delay care completing forms. For chest pain, collapse, stroke, heavy bleeding, or breathing arrest:"* + large **`Call 112 Now`** button (`tel:112`, min `44px` height).
   - **Non-blocking sign-in note** (only if logged out): *"You can compare suitable hospitals right now. Sign in when ready to send a request."* + compact Sign In link. *(Never blocks `112` or hospital matching!)*
   - **Mobile Jump Bar (`lg:hidden`):** Sticky compact row showing `1. Details` | `2. Matches (8) ↓` | `Map` so phone users jump between form and matches in one tap.

2. **Streamlined Two-Step Form (Essential First, Optional Expandable):**
   - **Step 1 — What & Where (Essential):**
     - **Emergency Category Grid** (`2×4` touch-friendly tiles, min `56px` height) with crisp Lucide icons (`HeartPulse`, `Car`, `Wind`, `Brain`, `Baby`, `Flame`, `AlertCircle`) and `aria-pressed={active}`. Active tile highlighted in `domain-emergency` (`#C9433A` border + `#FDF2F1` soft tint + `#A8322A` text + check icon — accessible!).
     - **Optional Self-Reported Urgency** (3 pill buttons: *Life-Threatening — Call 112*, *Urgent*, *Assessment Needed* — explicitly labelled *"Self-reported note; not a diagnosis"*; choosing *Life-Threatening* emphasizes the `112` dial button inline without blocking the user!).
     - **Pickup Location:** Hyderabad area `<select>` + large **`Use GPS`** button + explicit location source label (`Demo Preset` vs `Browser GPS`).
     - **Patient Name, Age, Contact Number** (with inline field-level error hints & `aria-invalid` / `aria-describedby`).
   - **Step 2 — Transport & Optional Handover Details (Collapsible `<details>` / clean toggle):**
     - **Transport Preference:** `Ambulance (Simulated)` in **`domain-route` amber** vs `Own Transport` in **`domain-hospital` teal**, with `aria-pressed`.
     - **Expandable Optional Details:** Situation summary, required speciality, medical history, known allergies, family emergency contact *(clearly labelled optional — never delays submission!)*.
   - **Explicit Non-Delaying Note:** *"Insurance, Aarogyasri, and payment details are never required to request emergency help."*
   - **Submit Button:** Clear action label naming exact target hospital + **`PENDING HOSPITAL CONFIRMATION`** micro-notice underneath. Disabled cleanly if invalid `?hospitalId=` is unresolved.

3. **Right Column — Map + Explainable Ranked Matches:**
   - **Compact Responsive Map:** `260px` height on mobile, `340px` on desktop; amber marker for ambulance (`#C77717`), teal marker for selected demo hospital (`#147D72`), navy for others, medical blue for patient; legend & `OSRM Estimate (No Live Traffic)` / `Simulated Corridor` clearly shown.
   - **Why Ranked Banner:** Highlights clinical suitability over distance (e.g., why `CityCare Stabilization Clinic (Demo)` is bypassed for Cardiac/Stroke/Trauma).
   - **Cleaner Ranked Hospital Cards (`<article>`):**
     - Top row: Rank badge (`#1` teal, mismatch slate), `TierBadge`, `Nearest` chip, Bookmark button, Match Score (`/100` — labelled *"Match Fit"*).
     - Identity: Hospital name, district, tier, `distance km · ~ETA min (estimate)`.
     - **Domain-coloured 4-metric Capacity Row:** General Beds (**violet `#5E3887`**), ICU (**violet `#5E3887`**), ER Bays (**violet `#5E3887`**), Doctors (**indigo `#274B87`**).
     - **Top 2 Match Reasons + Top 1–2 Warnings** always visible; **6-factor score breakdown bars** tucked into an accessible **expandable disclosure (`Score breakdown`)** to cut mobile clutter!
     - Footer: `AcceptanceBadge` (`Pending Confirmation`), `FreshnessBadge` (`Simulated · ...`), `View Details`, and `Send Request`.

4. **Inline Post-Submit Confirmation Card (Before Redirect or at Top of `/ambulance` & `/patient`):**
   - Clearly differentiates 4 distinct states using icon + colour + text:
     1. **`SUBMITTED`** (neutral sky) — Request ID recorded.
     2. **`PENDING HOSPITAL CONFIRMATION`** (amber) — *Not yet accepted; waiting on hospital staff.*
     3. **`ACCEPTED / CONFIRMED`** (teal/green) — *Explicitly accepted in Hospital Portal only.*
     4. **`REJECTED / UNABLE TO ACCEPT`** (coral/red) — *Shows mandatory hospital reason + prompt to pick #2 match or call `112`.*
   - Includes a persistent *"What to do right now"* box reminding users to keep `112` handy and never wait passively during life-threatening symptoms.

### C. Ambulance Coordination Screen (`/ambulance`)
- Adopt **`domain-route` amber/orange (`#C77717` / `#9A5A0F` / `#FEF7EC`)** consistently for:
  - Ambulance map marker (`AMB`) and ambulance-to-pickup route line.
  - ETA box (`Sim ETA — Estimate Only`, amber tint, NOT emergency red!).
  - Active timeline stage indicator.
- Show explicit **unconfirmed vs dispatched honesty**:
  - Label stage 1–2 clearly as **`REQUEST SUBMITTED (NOT DISPATCHED)`** and **`AWAITING CONFIRMATION (NOT DISPATCHED)`**.
  - Add prominent demo simulation badge on every clickable timeline button (`Demo Only — Not Real Dispatch`).
- Add upfront **Sign-In Required banner** when logged out (with `112` dial button still prominent) so users don't hit silent `401` errors clicking timeline stages.

---

## 4. Mobile & Desktop Layout Recommendations

| Breakpoint | Layout Recommendations |
|------------|------------------------|
| **Smartphone (`360px–639px`)** | Keep `Emergency? Call 112` always visible in top bar (`min-h-[36px]`). Show compact sticky jump tabs (`Details` / `Matches` / `Map`). Category tiles `2×4` (`min-h-[56px]`). Optional handover details collapsed by default. Map height `260px`. Score breakdown bars collapsed by default (`<details>`). Stack card footer buttons cleanly (`w-full sm:w-auto`). Zero horizontal overflow. |
| **Tablet (`640px–1023px`)** | 2-column category grid (`sm:grid-cols-4`), comfortable spacing, map `320px`, 2-column capacity row. |
| **Desktop (`1024px–1440px`)** | Side-by-side `5/7` grid (`lg:col-span-5` form sticky/scrollable, `lg:col-span-7` map + ranked cards). Clean breathing room (`gap-6`), collapsed breakdown toggle keeps ≥2 ranked hospitals visible above the fold on `1440×900`. |

---

## 5. Accessibility Requirements (Phase 1.3B Implementation Checklist)

- Use **verified AA `-text` companions** from Phase 1.1 (`#A8322A`, `#9A5A0F`, `#10635A`, `#5E3887`, `#274B87`) for all small text (`<= 16px`) and white-text filled buttons.
- Add `aria-pressed` on category, urgency, and transport toggle buttons; wrap category buttons in `<fieldset>` + `<legend>`.
- Wire inline field validation with `aria-invalid`, `aria-describedby`, and `role="alert"` error summaries (and scroll/focus first invalid field on submit!).
- Wrap collapsible score breakdown and optional details in semantic `<details>/<summary>` or `<button aria-expanded aria-controls>` (100% keyboard operable with Enter/Space).
- Add `aria-live="polite"` announcement when ranked matches finish recalculating after switching emergency category/location.
- Minimum `44×44px` touch targets on mobile category tiles, `112` CTA, `Use GPS`, jump links, and submit buttons.
- Preserve `@media (prefers-reduced-motion: reduce)` and `escapeHtml()` inside all Leaflet popups!
- Never communicate state by colour alone — always pair icon + plain text (`SIMULATED`, `UNCONFIRMED`, `NOT DISPATCHED`, `STALE`, `ESTIMATE ONLY`).

---

## 6. Exact Files Likely to Change (Phase 1.3B)

| File | Scope of Change |
|------|-----------------|
| `frontend/src/components/EmergencyDisclaimerBar.jsx` | Mobile-first `112` pill (`min-h-[36px]`), `domain-emergency` styling, crisp mobile copy. |
| `frontend/src/components/LeafletMap.jsx` | Amber/orange `#C77717` ambulance pin + route legend (`OSRM Estimate — No Live Traffic` / `Simulated Corridor`). Keep `escapeHtml()` untouched. |
| `frontend/src/pages/LandingPage.jsx` | Subtle coral/red `domain-emergency` accent on hero SOS CTA + clearer `112` secondary emergency reference. |
| `frontend/src/pages/EmergencyMatchPage.jsx` | Domain colours, icon category tiles (`fieldset`/`legend`, `aria-pressed`), optional self-reported urgency pill, collapsible optional details, inline field errors + `catch` handler with `/login` link, mobile jump bar, collapsible score breakdown, `aria-live` match count update, clear non-delaying insurance note, and confirmation state handoff. |
| `frontend/src/pages/AmbulancePage.jsx` | `domain-route` amber/orange visual identity, explicit `NOT DISPATCHED` honesty wording on stages 1–2, upfront auth notice when signed out, `Sim ETA — Estimate Only` amber box. |
| `frontend/src/components/RequestStatusBanner.jsx` *(optional new small component)* | Reusable `SUBMITTED` / `PENDING` / `ACCEPTED` / `REJECTED` persistent status card displayed after submitting emergency requests. |

**Unchanged files:** Zero backend files, zero auth/security files, zero `matching.py` / `matching.js` logic changes, zero `store.json` edits, zero database design docs, zero package installs.

---

## 7. Regression Testing Plan (For Phase 1.3B)

1. **Backend security suite:** `pytest -v backend/tests/test_security.py` must remain **`12 passed, 0 failed`**.
2. **Matching score parity:** Python vs JS (`7 categories × 8 Hyderabad facilities = 56 pairs`) must remain **`0 diffs`** with `is_confirmed: false`.
3. **Frontend production build:** `npm run build --prefix frontend` must pass cleanly.
4. **Static security & A11y scans:**
   - `0` unlabelled form controls, `0` clickable `<div>`s, `0` `9px–10px` micro-text.
   - `0` `dangerouslySetInnerHTML`, `0` `loginAsRole`, `0` `localStorage.setItem`.
   - `escapeHtml()` intact inside `LeafletMap.jsx`.
   - `0` occurrences claiming `"dispatched"` for unconfirmed simulated ambulances or `"live traffic"` for OSRM.
5. **Contrast verification:** Check all newly applied `domain-emergency`, `domain-route`, `domain-hospital`, `domain-capacity`, and `domain-doctor` combinations stay ≥ **4.5:1**.
6. **Manual/logic workflow checks:**
   - `112` visible & tappable across mobile and desktop.
   - Logged-out submit shows clear inline error + Sign In link (no unhandled rejection!).
   - Valid/invalid `?hospitalId=` behavior preserved from Stage 0.4.
   - Freshness badges preserved from Stage 0.4.
   - `?tab=` sync preserved from Stage 0.4.
   - `AccessibleTabs` and `AccessibleDialog` keyboard patterns preserved from Phase 1.2.
   - All 4 demo accounts still sign in, isolate data, and revoke sessions cleanly.

---

**Phase 1.3A design plan complete — stopped and awaiting your review before modifying any source files in Phase 1.3B.**
