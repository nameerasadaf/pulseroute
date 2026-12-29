# PULSEROUTE — Phase 1.3C: Platform-Wide Visual Identity & UI Redesign Plan

**Status:** Audit & Design Plan Only (No source files modified)  
**Baseline:** `main` at `pre-phase-1-3b-checkpoint` (`1b692e8`), with uncommitted Phase 1.3B emergency UI work pending review  
**Scope:** Visual identity, layout differentiation, domain colour adoption, shared UI primitives, data visualization, and empty/logged-out state polish across all frontend pages and components.  
**Hard Constraints:** No backend API/DB changes, no auth/security changes, no matching-algorithm changes, no business-logic changes, no new npm packages, no deployment, no commits.

---

## 1. Executive Summary

Although Phase 1.1 created a complete, WCAG AA-checked 9-domain colour system in [tokens.css](file:///home/sadaf/pulseroute/frontend/src/styles/tokens.css) and [tailwind.config.js](file:///home/sadaf/pulseroute/frontend/tailwind.config.js), **most of the application does not use it yet**. Today, 7 of 9 pages rely on the same pale `#F6F9FC` canvas, bare white `.card` containers, navy headings, and teal/medical-blue accents. As a result, distinct clinical workflows — especially the **Patient Hub** and **Hospital Directory** — feel visually interchangeable.

This plan transforms PULSEROUTE into a cohesive yet unmistakably multi-domain healthcare technology platform using **existing tokens, existing Lucide icons, and zero new dependencies** (CSS/inline SVG charts only), while strictly preserving every Phase 1.1–1.3B accessibility, security, and simulated-data honesty rule.

---

## 2. Quantitative Audit of Current UI Homogenization

Static audit of all files under `frontend/src/` (counts of Tailwind/token references):

| File | LOC | `domain-*` | `teal` | `medical`/`blue`/`indigo` | `navy-*` | `.card` | `bg-white` | Ad-hoc (`red`/`amber`/`emerald`/`sky`/etc.) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `pages/EmergencyMatchPage.jsx` | 891 | **73** | 0 | 0 | 18 | 3 | 5 | 0 |
| `pages/AmbulancePage.jsx` | 336 | **33** | 0 | 1 | 7 | 4 | 2 | 0 |
| `components/RequestStatusBanner.jsx` | 79 | **14** | 0 | 0 | 0 | 0 | 0 | 0 |
| `components/EmergencyDisclaimerBar.jsx` | 36 | **7** | 0 | 0 | 1 | 0 | 0 | 0 |
| `pages/LandingPage.jsx` | 454 | **3** | 6 | 8 | 14 | 7 | 10 | 2 |
| `components/LeafletMap.jsx` | 309 | **1** | 0 | 3 | 5 | 1 | 5 | 2 |
| `components/Navbar.jsx` | 270 | **1** | 1 | 7 | 7 | 0 | 4 | 2 |
| `index.css` | 163 | **4** | 0 | 4 | 2 | 5 | 3 | 0 |
| **`pages/PatientDashboard.jsx`** | 557 | **0** | 3 | 7 | 21 | **14** | 2 | **23** |
| **`pages/HospitalsPage.jsx`** | 194 | **0** | 0 | 4 | 5 | 3 | 0 | 0 |
| **`pages/HospitalDetailPage.jsx`** | 179 | **0** | 0 | 9 | 9 | 4 | 1 | 4 |
| **`pages/HospitalPortalPage.jsx`** | 342 | **0** | 1 | 7 | 9 | 5 | 0 | 8 |
| **`pages/DoctorsRecordsPage.jsx`** | 368 | **0** | 2 | 8 | 12 | **10** | 0 | **18** |
| **`pages/AdminDashboardPage.jsx`** | 141 | **0** | 0 | 1 | 9 | 4 | 0 | 6 |
| **`pages/LoginPage.jsx`** | 327 | **0** | 2 | 7 | 4 | 2 | 0 | 13 |
| **`components/AccessibleTabs.jsx`** | 108 | **0** | 0 | 0 | 4 | 0 | 2 | 0 |
| **`components/AssistantDrawer.jsx`** | 205 | **0** | 1 | 2 | 4 | 0 | 4 | 4 |
| **`components/Footer.jsx`** | 78 | **0** | 4 | 0 | 1 | 0 | 1 | 4 |
| **`components/StatusBadge.jsx`** | 75 | **0** | 2 | 2 | 0 | 0 | 0 | **16** |
| **`components/Toast.jsx`** | 36 | **0** | 0 | 1 | 1 | 1 | 4 | 6 |
| **`lib/freshness.js`** | 92 | **0** | 0 | 0 | 0 | 0 | 0 | **12** |

### Domain Token Coverage Gap
- **Used:** `emergency`, `route`, `hospital`, `capacity` (4 refs), `doctor` (3 refs), `records` (9 refs) — almost exclusively inside `EmergencyMatchPage` and `AmbulancePage`.
- **Completely unused (`0` occurrences app-wide):** `domain-pharmacy` (`#47833B`), `domain-afford` (`#997016`), `domain-family` (`#B04C88`).

### Seven Root Causes Why Pages Look Visually Identical
1. **Bare, identical page headers on `#F6F9FC`:** Every app route opens with `mx-auto max-w-7xl px-4 py-8` → small pill → `h1` (`text-3xl font-bold text-navy-800`) → muted grey subtitle. No tinted hero band, no left accent rail, no domain icon tile, no contextual KPI summary strip.
2. **Same `Navbar` active pill everywhere:** Line 105 of [Navbar.jsx](file:///home/sadaf/pulseroute/frontend/src/components/Navbar.jsx#L105) highlights every active route with `bg-medical-soft text-medical`. Switching from Match Finder → Ambulance → Hospitals → Patient Hub → Doctors gives zero chromatic feedback.
3. **One-colour `AccessibleTabs`:** [AccessibleTabs.jsx](file:///home/sadaf/pulseroute/frontend/src/components/AccessibleTabs.jsx#L94-L98) hardcodes `bg-navy-800 text-white` for every active pill tab and `bg-white text-navy-800` for every segmented control, flattening multi-domain hubs (`PatientDashboard`, `DoctorsRecordsPage`, `AmbulancePage`).
4. **White `.card` monotony (`53+` identical boxes):** Every container uses `bg-white border-slate-200/80 rounded-2xl shadow-card` with no tinted headers, no subtle top/left domain accent borders, no layered tonal surfaces, and no data hierarchy between primary actions and secondary metadata.
5. **Minimal data visualization:** Only `HospitalDetailPage` renders 3 simple linear bars. `PatientDashboard`, `HospitalPortalPage`, `AdminDashboardPage`, and `HospitalsPage` show raw numbers inside text boxes — no radial occupancy rings, segmented capacity bars, visual ambulance progress rails, or comparative score meters.
6. **Ad-hoc Tailwind palette drift:** `StatusBadge.jsx`, `freshness.js`, `PatientDashboard.jsx`, `DoctorsRecordsPage.jsx`, and `LoginPage.jsx` use raw `sky`/`emerald`/`amber`/`red`/`indigo`/`teal` classes instead of the unified `domain-*` tokens, muddying colour meaning.
7. **Unfinished empty, loading, invalid-ID, and logged-out states:** Raw single-sentence empty messages with no icon or action button, generic centered white lock cards for auth gates, and plain text for invalid hospital IDs.

### Side-by-Side: Why Patient Hub & Hospital Directory Feel Identical Today
| Visual Element | Current Patient Hub (`PatientDashboard.jsx`) | Current Hospital Directory (`HospitalsPage.jsx`) |
| :--- | :--- | :--- |
| Page background | `#F6F9FC` flat pale canvas | `#F6F9FC` flat pale canvas |
| Header band | None — floating badge + `Welcome, Name` | None — floating badge + `Hospital Network Directory` |
| Header accent | `tealcare-soft` badge | `sky-50` `SimulatedBadge` |
| Main cards | 14 identical white `.card` boxes | White filter bar + white `.card` grid |
| Metric boxes | `bg-tealcare-soft` score pill + `bg-slate-50` rows | `bg-slate-50` 3-column bed/ICU/doctor row |
| Links & icons | `text-medical` / `text-tealcare` | `text-medical` / `text-tealcare` |
| Primary CTA | `btn-emergency` / `btn-primary` | `btn-primary` |
| Active nav pill | `bg-medical-soft text-medical` | `bg-medical-soft text-medical` |

---

## 3. Master 9-Domain Colour System & Mapping

All colours already exist in [tokens.css](file:///home/sadaf/pulseroute/frontend/src/styles/tokens.css) and [tailwind.config.js](file:///home/sadaf/pulseroute/frontend/tailwind.config.js). **Strict WCAG contrast rule:** always use `-text` variants for body/badge text (≤16px) on white, `#F6F9FC`, or `-soft` surfaces; reserve `DEFAULT` (base) for icons, borders, accents, progress fills, and map markers.

| Domain | Base (Icons/Fills) | Text (AA-Safe) | Soft Surface | Border | Assigned Pages & UI Modules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Emergency** | `#C9433A` | `#A8322A` | `#FDF2F1` | `#F5CCC9` | `EmergencyDisclaimerBar`, `SOS` / `Call 112`, `EmergencyMatchPage` hero & urgent banner, allergy alerts, rejected/critical indicators, `PatientDashboard` Emergency Action card |
| **Ambulance & Routes** | `#C77717` | `#9A5A0F` | `#FEF7EC` | `#F2D6B3` | `AmbulancePage` hero/timeline/ETA/map pins, `PatientDashboard` Ambulance card, route estimation panels, pending/awaiting confirmation badges |
| **Hospitals** | `#147D72` | `#10635A` | `#EAF7F5` | `#B9E2DC` | `HospitalsPage` hero/directory/map pins, `HospitalDetailPage` identity & facilities, `HospitalPortalPage` hero & accept actions, `PatientDashboard` Saved Hospitals |
| **Beds & Capacity** | `#7547A8` | `#5E3887` | `#F3EEF9` | `#D8C9EB` | Open beds, ICU, ER bays, ventilators, occupancy rings/bars across `HospitalsPage`, `HospitalDetailPage`, `HospitalPortalPage` capacity form & KPIs, `AdminDashboardPage` capacity registry |
| **Doctors & Staff** | `#315EA8` | `#274B87` | `#EEF3FA` | `#C7D6EE` | `DoctorsRecordsPage` Doctor Directory tab & consultation booking modal, doctor-on-duty KPIs, specialist badges, `HospitalDetailPage` roster, `AssistantDrawer` accent |
| **Pharmacy** | `#47833B` | `#3A6E30` | `#EFF6ED` | `#C5DEC0` | `DoctorsRecordsPage` E-Prescription (Demo) tab & medication table, current medications section in `PatientDashboard` Medical Profile, verified/completed positive accents |
| **Affordability** | `#997016` | `#856010` | `#FAF4E6` | `#E8D5A8` | Consultation fee chips on Doctor cards, zero-cost-barrier notice on Emergency, `PULSE AFFORD` roadmap card on Landing/Patient Hub *(clearly labelled Planned / Informational — never fake coverage)*, Demo/Sample metadata accents |
| **Medical Records** | `#327FAD` | `#26668C` | `#EDF5FA` | `#C1DCF0` | `DoctorsRecordsPage` Medical Records & Docs tab, document upload cards, `PatientDashboard` Medical Profile tab & snapshot (non-allergy conditions), session privacy info boxes |
| **Family** | `#B04C88` | `#8E3B6D` | `#F8EEF4` | `#E5C3D8` | `PatientDashboard` Family Contacts tab, SMS/WhatsApp demo alert previews, family-coordination highlights on Landing Page, `PatientDashboard` greeting/hero warmth & quick-circle widget |

### Brand Anchor Rule
Deep Navy (`#0B1F3A` / `#071528`) + crisp white + `PulseRouteLogo` stay consistent across the **sticky Navbar, Footer, typography, border radius (`1rem` cards / `0.75rem` controls), and elevation shadows**. This guarantees that every screen immediately reads as **PULSEROUTE**, while each module radiates its own functional identity.

---

## 4. Shared Design System Improvements (Zero New Packages)

### 4.1 Add Subtle CSS Helpers in `tokens.css` & `index.css`
Define reusable domain utility patterns (avoiding random inline colours or heavy neon gradients):
- **Domain hero gradient backgrounds** (very soft 2-stop vertical/diagonal tint fading cleanly to white/surface): e.g., `bg-gradient-to-br from-domain-{d}-soft via-white to-white` with a `border-b border-domain-{d}-border` (or left `border-l-4 border-l-domain-{d}`).
- **Domain button classes** matching `btn-emergency` and `btn-teal`: `.btn-route`, `.btn-capacity`, `.btn-doctor`, `.btn-pharmacy`, `.btn-afford`, `.btn-records`, `.btn-family`, plus soft outline variants (`.btn-soft-{d}`) using `-soft` / `-border` / `-text`.
- **Tinted surface cards (`.card-domain-{d}`):** white/nearly-white surface with a crisp `border-t-[3px]` or subtle `bg-gradient-to-b from-domain-{d}-soft/60 to-white` header strip so multi-domain hubs never dissolve into 14 identical plain white rectangles.
- **Refined subtle shadows:** Tint hover glow lightly or retain `--pr-shadow-card` / `--pr-shadow-hover` with domain border transition on hover (`hover:border-domain-{d}-border`).
- **Typographic hierarchy:**
  - Keep `Plus Jakarta Sans` (`font-display`) for hero titles, KPI numerals (`tabular-nums`), and section headers.
  - Use `tabular-nums` on every bed count, ICU count, ETA, score, and ID metric so columns align crisply.
  - Maintain the Phase 1.1 `11px` hard floor for badges and metadata tags.

### 4.2 Five Proposed Reusable UI Primitives (in `frontend/src/components/ui/`)
1. **`PageHeroBanner.jsx`** — Replaces bare floating `<h1>` headers across all app pages.
   - Props: `domain`, `eyebrow`, `title`, `subtitle`, `icon`, `badges`, `actions`, `stats` (optional right-aligned quick-metrics row or compact summary strip).
   - Visual: Soft domain-tinted rounded banner (`rounded-3xl border border-domain-{d}-border bg-gradient-to-br from-domain-{d}-soft via-white to-white`) with an icon tile (`h-12 w-12 rounded-2xl bg-domain-{d} text-white shadow-sm`), subtle geometric dot-grid texture (`opacity-[0.18]`), and optional integrated KPI strip.
2. **`MetricCard.jsx`** — Domain-themed KPI tile.
   - Props: `domain`, `label`, `value`, `sub`, `icon`, `meter` (optional `{ current, max }` bar or ring).
   - Visual: Replaces flat white KPI boxes with a crisp tinted icon badge, top/left domain accent rule, `font-display tabular-nums text-3xl`, and optional visual occupancy bar.
3. **`CapacityVisuals.jsx`** — Pure CSS / lightweight inline SVG visualizations (zero chart libraries!).
   - `OccupancyRing`: `56px–72px` circular SVG progress ring (with `role="img"` and descriptive `aria-label`, e.g., `"ICU occupancy: 8 of 20 beds open, simulated"`).
   - `CapacityBar`: Smooth rounded bar with percentage label and domain colour (`bg-domain-capacity` for general/ICU/ER/vents).
   - `SegmentedBedStrip`: Compact 3-segment visual summary (`Beds` / `ICU` / `ER`) in violet/hospital/doctor tones for `HospitalsPage` cards — makes directory cards immediately scannable at a glance.
   - `ScoreBar`: Thin horizontal factor breakdown bars (`Speciality`, `Equipment`, `Facilities`, `Capacity`, `Doctors`, `Travel`) for `EmergencyMatchPage`.
4. **`EmptyState.jsx`** — Replaces single-sentence grey placeholders.
   - Props: `domain`, `icon`, `title`, `description`, `action` (link/button), `secondaryAction`.
   - Visual: Soft dashed `border-domain-{d}-border bg-domain-{d}-soft/40` card, circular icon badge, clear headline, helpful next step, and primary CTA.
5. **`AuthGateCard.jsx`** — Replaces bare generic lock boxes on protected pages/tabs.
   - Props: `domain`, `icon`, `title`, `description`, `features` (3 concise bullet previews of what is unlocked after sign-in), `ctaLabel`, `showEmergencyCta`.
   - Visual: Domain-tinted 2-column split card on desktop (left: domain icon, value preview bullets, privacy note; right: Sign In / Register + `Call 112` button when relevant), single clean stack on mobile.

### 4.3 Domain-Aware Existing Shared Components
- **`AccessibleTabs.jsx`:** Add optional per-tab `domain` prop (and container `activeDomain` fallback). When a tab is selected, style it with its **own domain solid/soft colour** (e.g., `bg-domain-family text-white` or `bg-domain-pharmacy-soft text-domain-pharmacy-text border-domain-pharmacy-border`), preserving exact WAI-ARIA `tablist`/`tab`/`tabpanel`, roving `tabIndex`, and ArrowLeft/Right/Home/End keyboard behavior.
- **`Navbar.jsx`:** Map each nav route to its own domain dot/icon + active tinted pill:
  - `Patient Hub` (`/patient`) → `Family` (`#B04C88`)
  - `Hospitals` (`/hospitals`) → `Hospitals` (`#147D72`)
  - `Match Finder` (`/emergency`) → `Emergency` (`#C9433A`)
  - `Ambulance` (`/ambulance`) → `Ambulance & Routes` (`#C77717`)
  - `Doctors & Records` (`/doctors`) → `Doctors` (`#315EA8`)
  - `Hospital Portal` (`/hospital-portal`) → `Capacity` (`#7547A8`)
  - `Admin` (`/admin`) → `Navy` / `Afford` (`#0B1F3A` / `#997016`)
  - Role badge colours in `ROLE_META` updated to use `domain-*` tokens (`patient` → `domain-family`, `hospital_admin` → `domain-hospital`, `doctor` → `domain-doctor`, `platform_admin` → `navy`/`domain-afford`).
  - Also highlight the current route cleanly inside the **mobile drawer** (currently mobile drawer items show NO active state at all!).
- **`StatusBadge.jsx` & `lib/freshness.js`:** Standardize badge tones onto `domain-*` tokens (`SimulatedBadge` → `domain-records` or neutral slate with flask icon so it doesn't clash with real medical records; `Accepted`/`Confirmed` → `domain-hospital`; `Pending` → `domain-route`; `Rejected` → `domain-emergency`; `Stale` → `domain-route`; `Verified` → `domain-pharmacy` or `domain-hospital`). Keep every safety label crystal clear (`Simulated`, `Stale`, `Unverified`, `Update Time Unavailable`).
- **`AssistantDrawer.jsx`:** Give the Smart Assistant a cohesive `Doctors` (`#315EA8`) + `Hospitals` (`#147D72`) subtle header identity, domain-coloured quick-prompt chips, and a clean `domain-route` informational disclaimer strip.
- **`Toast.jsx`:** Replace bare white border box with soft left accent stripe (`border-l-4`) using `domain-pharmacy` (success), `domain-route` (warning), `domain-emergency` (error), and `domain-records` (info).
- **`Footer.jsx`:** Apply subtle `domain-emergency` styling to the `112` pill and colour-coded tiny hover/bullet dots for each module link. *(Note: update legacy `+91 80 4000 0112` Bengaluru `080` STD code to simulated Hyderabad `040` in the copy cleanup step.)*

---

## 5. Page-by-Page Visual Redesign Plan

### 5.1 Landing Page (`LandingPage.jsx`) — Multi-Domain Brand Showcase
- **Identity:** Deep Navy brand anchor + **full 9-domain visual preview** so first-time visitors immediately grasp the breadth of PULSEROUTE.
- **Hero:**
  - Keep crisp headline `"Every Second Matters. Every Decision Counts."` and Phase 1.3B `Call 112` button.
  - Add subtle radial tint behind the right-side Clinical Innovation Preview (`from-domain-hospital-soft/60 via-white to-domain-records-soft/50`) and replace plain stacked dot list with a clean capability bar.
  - Add domain-coded category switcher inside the Innovation Preview (`Cardiac` → `Emergency` red, `Stroke` → `Doctors` indigo, `Maternity` → `Family` rose).
- **Platform Stats Band (Dark Navy):** Replace uniform `teal-200` labels with subtle domain-tinted accent bars above each figure (`Hospitals` teal, `Sample Beds` violet, `Pathways` amber, `Helpline 112` coral red).
- **New "Connected Care Ecosystem" Visual Strip (replacing uniform teal feature cards):** Give each of the 6 feature cards in `#services` + 3 domain roadmap pills its own domain colour icon tile, soft tinted corner/border hover, and concise module tag (`EMERGENCY`, `PULSE PATH`, `HOSPITALS`, `CAPACITY`, `PULSE CARE`, `FAMILY CIRCLE`, plus clearly marked `Planned` chips for `PHARMACY` green & `PULSE AFFORD` gold — **never claiming live integration**).
- **How It Works (Steps 01–04):** Colour-code each step sequentially: `01` Emergency (`#C9433A`), `02` Capacity/Hospitals (`#7547A8`), `03` Hospitals (`#147D72`), `04` Ambulance & Family (`#C77717`). Connect steps visually on desktop with a subtle horizontal timeline rule.
- **Patients vs. Hospitals Split:** Give *"For Patients & Families"* a soft `Family` (`#B04C88`) tinted banner/accent + rose bullets, and *"For Hospitals & ER Teams"* a soft `Hospitals` (`#147D72`) / `Capacity` (`#7547A8`) tinted accent — ending the identical dual white card look.

### 5.2 Patient & Bystander Hub (`PatientDashboard.jsx`) — Primary Visual Overhaul
- **Problem Today:** Looks nearly identical to `HospitalsPage` (14 bare white `.card` blocks, teal badge, navy headings, zero `domain-*` tokens, bare text empty states).
- **Target Identity:** **Warm Personal Care Command Center** anchored in **Family Rose (`#B04C88`)**, where each widget visually mirrors the exact domain it belongs to!
- **Hero Banner (`PageHeroBanner`, `domain="family"`):**
  - Avatar monogram circle (`bg-domain-family text-white`) beside `Welcome, {name}`.
  - Integrated right-side compact personal quick-summary chips (only derived from `currentUser` / `store`): `Requests`, `Saved`, `Contacts`, `Unread Alerts` — each tinted in its domain hue (`Emergency`, `Hospitals`, `Family`, `Route`).
  - Keep `Call 112` + `New Emergency Request` (`btn-emergency`) prominently placed.
- **Domain-Coloured Tabs (`AccessibleTabs`):**
  - `Overview` → `Family` (`#B04C88`)
  - `Request History` → `Emergency` (`#C9433A`)
  - `Medical Profile` → `Records` (`#327FAD`)
  - `Saved Hospitals` → `Hospitals` (`#147D72`)
  - `Family Contacts` → `Family` (`#B04C88`)
  - `Notifications` → `Route` (`#C77717`)
- **Overview Tab Redesign (Breaking the 14-white-box wall):**
  - **Left Column (8 cols):**
    1. **Latest Emergency Request** → `Emergency` (`#C9433A`) left accent strip + clean status banner styling + hospital match score pill in `Hospitals` teal.
    2. **Ambulance Coordination** → `Route` (`#C77717`) soft tinted card with mini visual step-dots showing actual stage out of 6 + prominent amber `Sim ETA` box + explicit `NOT DISPATCHED` pill when in stages 1–2.
    3. **Saved Hospitals** → `Hospitals` (`#147D72`) grid with violet `Beds`/`ICU` micro-bars (`CapacityVisuals`).
  - **Right Column (4 cols):**
    1. **Critical Medical Snapshot** → `Records` (`#327FAD`) soft tinted card with high-contrast `Blood Group` tile (`Emergency` coral), allergy chips (`Emergency`), condition chips (`Records`), and medication chips (`Pharmacy` green — derived from `currentUser.medications`!).
    2. **Recent Alerts & Family Status** → `Family` (`#B04C88`) header accent with channel-coloured alert icons (`in_app`, `SMS Demo`, `WhatsApp Demo`).
- **Tab-Specific Upgrades:**
  - `Request History`: Styled table header tinted in `Emergency` soft, clickable hospital link, concise empty state with CTA to `/emergency`.
  - `Medical Profile`: 2-column visual layout — Identity & Blood Group (`Records` sky) + Allergies (`Emergency` coral) + Existing Conditions (`Records` sky) + Current Medications (`Pharmacy` green) so the form feels organized instead of one flat stack.
  - `Saved Hospitals`: Horizontal `Hospitals` top-accent cards with compact `OccupancyRing` or `CapacityBar` for beds/ICU (`Capacity` violet).
  - `Family Contacts`: Contact cards with rose avatar initials, `Family` tint, clear `SMS Demo` / `WhatsApp Demo` badges, and soft tinted `Add Contact` panel.
  - `Notifications`: Timeline-style list with domain-coloured circular icons per alert type, unread indicator dot, and rich `EmptyState` when empty.
- **Logged-Out State:** Upgrade to `AuthGateCard` (`domain="family"`) previewing the 3 benefits (track hospital confirmation, manage critical allergies/medications, add family contacts) + Sign In / Register + `Call 112`.

### 5.3 Hospital Directory (`HospitalsPage.jsx`) — Distinctive Clinical Network View
- **Problem Today:** Uses the same pale background, floating title, and generic white card style as `PatientDashboard`.
- **Target Identity:** **Crisp Clinical Network Atlas** anchored in **Hospitals Teal (`#147D72`)** paired with **Beds & Capacity Violet (`#7547A8`)** and **Doctors Indigo (`#315EA8`)**.
- **Hero Banner (`PageHeroBanner`, `domain="hospital"`):**
  - Icon tile (`Building2`), Hyderabad coverage pills (optional subtle corridor summary derived from `store.hospitals`), and **3 live-computed network summary chips** inside the banner: `Facilities` (teal), `Total Open Beds / ICU` (violet), `Doctors On Duty` (indigo) — always labelled `Simulated`.
- **Filter Toolbar Redesign:** Distinct elevated teal-bordered search bar (`border-domain-hospital-border bg-white`), styled ICU toggle pill that turns `bg-domain-capacity-soft border-domain-capacity text-domain-capacity-text` when active, and active-filter chip row with a one-click **`Clear Filters`** button.
- **Map Frame:** Clean rounded frame with subtle `domain-hospital-border` ring and header strip (`Interactive Hyderabad Map — Simulated Markers`).
- **Directory Cards (Completely different visual silhouette from Patient Hub):**
  - **Distinctive `border-t-4 border-t-domain-hospital`** header strip with `district` pill (`domain-hospital-soft`), hospital tier subtitle, and prominent save bookmark button.
  - **Integrated `Capacity` Visualization Block (`bg-domain-capacity-soft/60`):** Replaces flat grey `bg-slate-50` 3-col numbers with mini `CapacityBar` indicators for **Beds** and **ICU** (violet) + **Doctors On Duty** pill (indigo).
  - Speciality chips in subtle `domain-doctor-soft` / `domain-hospital-soft`, `FreshnessBadge`, and strong teal `View Details →` footer button.
- **Empty Filter State:** `EmptyState` (`domain="hospital"`) with `SearchX` icon and working **`Reset Filters`** button.

### 5.4 Hospital Detail Page (`HospitalDetailPage.jsx`)
- **Identity:** **Hospitals Teal (`#147D72`)** architectural header + **Beds & Capacity Violet (`#7547A8`)** visual dashboard strip + **Doctors Indigo (`#315EA8`)** roster panel.
- **Header:** Full `PageHeroBanner` with back link, freshness/accreditation/acceptance badges, address/phone pills, Save button, and `Request Emergency Slot` (`btn-emergency`).
- **Capacity Visualization Row:** Upgrade 3 plain linear bars to **3 `OccupancyRing` cards** inside a cohesive `bg-domain-capacity-soft/45` band (`General Beds`, `ICU Beds`, `ER Bays`) + ventilator stat pill (`tabular-nums`, explicitly labelled `(simulated)`).
- **Content Cards:**
  - `Medical Specialities` → `Hospitals` soft accent.
  - `Facilities & Critical Equipment` → 2-column tinted split (`Facilities` teal, `Equipment` violet/doctor).
  - `Doctor Availability` → `Doctors` (`#315EA8`) header, doctor initials avatars, status pills, and link to Doctors directory.
- **Invalid ID State:** Upgrade plain centered text into a polished `EmptyState` (`domain="route"`, showing invalid ID badge + `Back to Hospital Directory` + `Open Match Finder` — still showing **no substitute hospital**).

### 5.5 Emergency Match Finder (`EmergencyMatchPage.jsx`) — Polish on Top of Phase 1.3B
- **Identity:** Already uses `Emergency` (`#C9433A`), `Route` (`#C77717`), `Hospitals` (`#147D72`), `Capacity` (`#7547A8`), `Doctors` (`#315EA8`), and `Records` (`#327FAD`)!
- **Targeted Polish Only (preserving all Phase 1.3B safety behavior verbatim):**
  - Upgrade the top floating heading into a compact `PageHeroBanner` (`domain="emergency"`) with subtle coral tint so it visually anchors the emergency experience immediately on load.
  - Add a compact **`Zero Cost Barrier`** chip in subtle **Affordability Gold** (`#997016`) reinforcing that payment/insurance/Aarogyasri are never required for emergency help.
  - Add crisp visual **`ScoreBar`** mini horizontal bars inside the collapsible 6-factor score breakdown (`Speciality`, `Equipment`, `Facilities`, `Capacity`, `Doctors`, `Travel`) colour-coded by their matching domains.
  - Slight surface separation between Step 1 (`bg-white border-t-[3px] border-t-domain-emergency`) and Step 2 ranked cards (`border-l-4 border-l-domain-hospital` for #1 suitable match vs subtle neutral border for lower-ranked clinics).

### 5.6 Ambulance & Route Coordination (`AmbulancePage.jsx`) — Polish on Top of Phase 1.3B
- **Identity:** **Ambulance & Routes Amber (`#C77717`)** primary identity.
- **Targeted Polish Only (preserving all Phase 1.3B `NOT DISPATCHED` labels verbatim):**
  - Upgrade floating title into a `PageHeroBanner` (`domain="route"`) with compact unit status / `Own Transportation` segmented switch tinted in `domain-route` when active (and `domain-hospital` when `Own Transportation` is active).
  - Add subtle connected vertical timeline line behind the 6 stage buttons so progression reads immediately as a route journey rather than 6 stacked rectangles.
  - Tint the `New Simulated Request` card subtly (`border-t-[3px] border-t-domain-route`) and upgrade its submit button from generic `btn-primary` (medical blue) to `.btn-route` (accessible amber text `#9A5A0F` / solid amber-dark hover).
  - Add crisp `Pickup` (`domain-records`) → `Destination` (`domain-hospital`) visual route connector strip under the map.

### 5.7 Doctors, Records & E-Prescriptions (`DoctorsRecordsPage.jsx`) — Unpacking 3 Domains
- **Problem Today:** Bundles **Doctors**, **Medical Records**, **E-Prescriptions (Pharmacy)**, and **Appointments** into one flat page with identical `bg-navy-800` tabs and 10 uniform white `.card` blocks.
- **Target Identity:** **Dynamic Per-Tab Domain Theming!** Switching tabs literally transforms the banner tint, tab pill colour, icon badge, and card accents:
  - `Doctor Directory` → **Doctors Indigo (`#315EA8`)** + **Affordability Gold (`#997016`)** consultation fee chip (`d.consultation_fee`)!
  - `Medical Records & Docs` → **Medical Records Sky (`#327FAD`)** + allergy callout in `Emergency` coral + session-upload dashed dropzone (`border-dashed border-domain-records-border bg-domain-records-soft/50`).
  - `E-Prescription (Demo)` → **Pharmacy Green (`#47833B`)** header strip, green-tinted medication table header, crisp `Demo E-Rx — Not Valid Prescription` warning in `Route` amber. *(First real home for `--pr-pharmacy-*`!)*
  - `Follow-Up Appointments` → **Doctors Indigo (`#315EA8`)** cards with status pills (`domain-hospital` / `domain-route`).
- **Doctor Cards:** Add circular doctor-initials avatar tile (`bg-domain-doctor-soft text-domain-doctor-text`), gold star & fee pill (`bg-domain-afford-soft text-domain-afford-text`), hospital affiliation link, and `.btn-doctor` primary button.
- **Auth Gates (`records`, `prescriptions`, `appointments`):** Replace duplicate generic lock boxes with domain-matched `AuthGateCard` instances (sky for Records, green for E-Rx, indigo for Appointments).
- **Empty States:** Rich `EmptyState` for zero documents, zero prescriptions, zero appointments (with CTA to switch to Doctor Directory).

### 5.8 Hospital Staff Portal (`HospitalPortalPage.jsx`)
- **Identity:** **Beds & Capacity Violet (`#7547A8`)** operations header paired with **Hospitals Teal (`#147D72`)** acceptance workflow.
- **Hero Banner (`PageHeroBanner`, `domain="capacity"`):** Shows hospital name, address, simulated badge, and admin facility switcher styled cleanly.
- **KPI Strip (`MetricCard`):** 4 distinct domain-coded cards with `CapacityBar` meters:
  - `Incoming Pending` → `Emergency` coral (when > 0) / slate (when 0)
  - `Open General Beds` → `Capacity` violet + occupancy bar
  - `Open ICU Beds` → `Hospitals` teal + occupancy bar + ventilator subtitle
  - `ER Bays Open` → `Doctors` indigo + doctors-on-duty subtitle
- **Incoming Requests Panel:** Visual card tint when `Pending` (`border-l-4 border-l-domain-route bg-domain-route-soft/20`), `Accepted` (`border-l-4 border-l-domain-hospital`), `Rejected` (`border-l-4 border-l-domain-emergency`). Highlight allergies in `domain-emergency-soft`.
- **Capacity Update Form:** Group inputs cleanly with subtle violet header strip (`bg-domain-capacity-soft/70`), live visual preview bar next to each open count vs total, and `.btn-capacity` save button.
- **Logged-Out / Unauthorized Gate:** Domain-matched `AuthGateCard` (`domain="capacity"`) explaining staff-only access and showing the 3 operational controls unlocked after staff sign-in.

### 5.9 Platform Admin Dashboard (`AdminDashboardPage.jsx`)
- **Identity:** Executive **Deep Navy (`#0B1F3A`)** banner with **Affordability Gold (`#997016`)** accent & crisp **Capacity Violet (`#7547A8`)** data visuals — clearly communicating elevated governance permissions.
- **KPI Strip (`MetricCard`):** 4 colour-coded tiles (`Simulated Facilities` teal, `Open/Total Beds` violet + occupancy bar, `Emergency Requests` coral + pending/accepted breakdown, `Ambulance / Doctors` amber/indigo split).
- **Hospital Capacity Registry Table:** Add compact inline **`CapacityBar`** mini-bars inside the `Beds`, `ICU`, and `ER` columns so bottlenecks stand out instantly (no more wall of plain fractions!).
- **All Emergency Requests Audit Table:** Subtle tinted `thead`, coloured category tags, and `AcceptanceBadge` using unified domain tokens.
- **Unauthorized Gate:** Dark-navy/gold `AuthGateCard` clearly explaining least-privilege protection.

### 5.10 Authentication (`LoginPage.jsx`)
- **Identity:** Split **Executive Brand Welcome** + **Clean Auth Card**.
- **Visual Upgrade:**
  - Replace bare floating title with a subtle dual-tone background canvas (`bg-gradient-to-br from-navy-50 via-surface to-domain-hospital-soft/40`).
  - Domain-colour the 4 Sandbox Account cards cleanly using exact tokens:
    - Patient → `Family` (`#B04C88`)
    - Hospital Admin → `Capacity` (`#7547A8`)
    - Doctor → `Doctors` (`#315EA8`)
    - Platform Admin → `Navy` / `Afford` (`#997016`)
  - Highlight the currently prefilled role card with a crisp active border ring so the user gets immediate visual feedback!
  - Restyle `Session Privacy` notice box using `domain-records` tokens.

---

## 6. Empty, Loading, Invalid-ID & Logged-Out State Inventory

| Screen / Tab | Current State | Redesigned State |
| :--- | :--- | :--- |
| `PatientDashboard` (logged out) | Bare white card + `Lock` | `AuthGateCard` (`domain="family"`) with 3 feature bullets + Sign In + `Call 112` |
| `PatientDashboard` (loading) | Plain centered text | Soft pulsing skeleton shimmer mirroring hero banner + 2-column grid (reduced-motion safe!) |
| `PatientDashboard` empty tabs (`history`, `saved`, `contacts`, `notifications`) | Single-line muted text | Domain-matched `EmptyState` with icon, 1-line explanation & clear CTA (`Find Suitable Hospital`, `Explore Hospitals`, etc.) |
| `HospitalsPage` (no filter matches) | Plain grey text | `EmptyState` (`domain="hospital"`) + **`Clear All Filters`** button |
| `HospitalDetailPage` (invalid ID) | Bare text + back link | `EmptyState` (`domain="route"`) keeping exact invalid ID notice + Directory & Match Finder buttons (no substitute hospital) |
| `DoctorsRecordsPage` (3 auth gates) | Identical plain lock card | Domain-specific `AuthGateCard` (`records` sky, `pharmacy` green, `doctor` indigo) |
| `DoctorsRecordsPage` (empty docs/Rx/appts) | Plain grey text | Domain-matched `EmptyState` with actionable links |
| `HospitalPortalPage` (logged out / wrong role) | Bare white lock card | `AuthGateCard` (`domain="capacity"`) explaining hospital-scoped access |
| `HospitalPortalPage` (0 incoming requests) | Plain grey text | `EmptyState` (`domain="hospital"`) showing facility readiness status |
| `AdminDashboardPage` (logged out / wrong role) | Bare white lock card | Executive navy/gold `AuthGateCard` explaining platform admin scope |

---

## 7. Responsive Redesign Plan (Mobile, Tablet, Desktop)

| Breakpoint | Layout & Interaction Improvements |
| :--- | :--- |
| **Mobile (`< 640px`, e.g. `390×844`)** | Compact `PageHeroBanner` padding (`p-4 sm:p-6`), single-column stacked cards with crisp spacing (`gap-4`), horizontal scrollable `AccessibleTabs` with subtle right-edge fade hint so users notice off-screen tabs, `min-h-[44px]` touch targets on every button/chip/tab, active route indicator inside mobile drawer, compact 2×2 KPI grids (never squeezed 4-column metrics), and card-friendly horizontal scroll hints on data tables (`overflow-x-auto` + compact card summary on `history`/admin if needed). |
| **Tablet (`640px–1023px`)** | 2-column directory/doctor/KPI grids, balanced `PageHeroBanner` actions wrapping gracefully beside title, map heights scaled (`300px–340px`). |
| **Desktop (`≥ 1024px`, e.g. `1280×800`)** | Full `max-w-7xl` generous breathing room, `PageHeroBanner` with integrated right-hand KPI chips, asymmetric 8/4 or 7/5 operational splits (`PatientDashboard`, `HospitalPortalPage`, `EmergencyMatchPage`, `AmbulancePage`), subtle hover elevation (`card-hover`), clean domain-coded top nav pills with active visual indicator. |

**Reduced Motion:** Every subtle hover lift, ring fill transition, and loading skeleton strictly honors the existing `@media (prefers-reduced-motion: reduce)` rule in [index.css](file:///home/sadaf/pulseroute/frontend/src/index.css#L139-L162).

---

## 8. Incremental Implementation Sequence & Affected Files

Splitting Phase 1.3C into **6 small, independently verifiable sub-phases** avoids big-bang breakage and lets you review each visual milestone cleanly:

| Sub-Phase | Focus | Files Created / Modified | Verification Gate |
| :--- | :--- | :--- | :--- |
| **1.3C-1** | **Design System & Primitives** | `styles/tokens.css`, `index.css`, *new:* `components/ui/PageHeroBanner.jsx`, `MetricCard.jsx`, `CapacityVisuals.jsx`, `EmptyState.jsx`, `AuthGateCard.jsx` | `npm run build`, contrast check for any new utility class, zero micro-text (`<11px`) |
| **1.3C-2** | **Global Shell & Shared Badges** | `components/Navbar.jsx`, `AccessibleTabs.jsx`, `StatusBadge.jsx`, `lib/freshness.js`, `components/Toast.jsx`, `AssistantDrawer.jsx`, `Footer.jsx` *(also fix legacy `+91 80` phone copy)* | Active route colours distinct on desktop & mobile, WAI-ARIA tab keyboard check, build + security tests |
| **1.3C-3** | **Patient Hub & Login Overhaul** | `pages/PatientDashboard.jsx`, `pages/LoginPage.jsx` | Immediate visual contrast vs Hospital Directory; all 6 tabs, forms, auth gates, and empty states verified |
| **1.3C-4** | **Hospital Directory, Detail & Doctors/Records** | `pages/HospitalsPage.jsx`, `pages/HospitalDetailPage.jsx`, `pages/DoctorsRecordsPage.jsx` | Teal/Violet directory silhouette, SVG occupancy rings, per-tab domain shift (`Doctor`/`Records`/`Pharmacy`), gold fee chip |
| **1.3C-5** | **Emergency & Ambulance Visual Polish** | `pages/EmergencyMatchPage.jsx`, `pages/AmbulancePage.jsx` | Preserve 100% of Phase 1.3B safety, `NOT DISPATCHED`, `requiresAuthError`, matching parity (56/56, 0 diffs) |
| **1.3C-6** | **Landing, Hospital Portal & Admin Polish** | `pages/LandingPage.jsx`, `pages/HospitalPortalPage.jsx`, `pages/AdminDashboardPage.jsx` | All 9 domains visible cohesively on Landing; inline capacity bars in Admin; full build + 12/12 security tests + manual screenshot review |

---

## 9. Safety, Honesty & Non-Regression Guarantees

- **Zero backend / API / DB / auth / matching changes:** Every edit is strictly presentational JSX/CSS.
- **No fake live metrics or unverified features:** Every occupancy ring, bed bar, fee chip, and roadmap badge (`PHARMACY`, `PULSE AFFORD`) remains honestly labelled `Simulated`, `Demo`, or `Planned` — never live, verified, or covered by insurance.
- **Phase 1.1–1.3B invariants preserved:** Skip link, `:focus-visible`, `11px` floor, `44px` mobile touch targets, labelled form controls, WAI-ARIA tabs & dialogs, `escapeHtml()` in Leaflet popups, zero `localStorage` PHI, `tel:112` prominence, `NOT DISPATCHED` ambulance wording, and backend-derived `RequestStatusBanner`.
- **Zero new dependencies:** All rings, bars, timelines, and subtle hero patterns use pure CSS + tiny inline SVG.
- **Recommended regression check after each sub-phase:** `pytest -v backend/tests/test_security.py` (12/12), `npm run build`, static a11y/security regex scan, Python/JS matching parity (on 1.3C-5), and visual review at `1280×800` and `390×844`.
- **Minor copy issue spotted during audit (logged for 1.3C-2, not modified yet):** [Footer.jsx](file:///home/sadaf/pulseroute/frontend/src/components/Footer.jsx#L55) displays `+91 80 4000 0112` (legacy `080` Bengaluru STD code); update to a simulated Hyderabad `040` placeholder during 1.3C-2.

---

**Ready for approval.** No source code was modified, no packages were installed, and nothing was committed or tagged. Please review this plan and confirm whether you approve starting with **Phase 1.3C-1 (Design System & Primitives)** or want any adjustments to the visual direction or page assignments.
