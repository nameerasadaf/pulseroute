<div align="center">
  <img src="frontend/public/icon.svg" alt="PULSEROUTE Logo" width="76" height="76" />
  <h1>PULSEROUTE</h1>
  <p><strong>Right Care. Right Hospital. Right Route. Right Time.</strong></p>
  <p>
    An emergency healthcare coordination &amp; connected patient care platform built with
    <strong>React, Vite, FastAPI, PostgreSQL 17, PostGIS &amp; Row Level Security</strong>.
  </p>

  <p>
    <a href="https://pulseroute-ashy.vercel.app"><strong>Live Demo (Vercel)</strong></a> ·
    <a href="https://github.com/nameerasadaf/pulseroute"><strong>GitHub Repository</strong></a> ·
    <a href="docs/README.md"><strong>Documentation</strong></a> ·
    <a href="#safe-demo-guide"><strong>Demo Access Guide</strong></a>
  </p>

  <p>
    <img alt="React" src="https://img.shields.io/badge/React-18-20232A?style=flat-square&logo=react&logoColor=61DAFB" />
    <img alt="Vite" src="https://img.shields.io/badge/Vite-6-646CFF?style=flat-square&logo=vite&logoColor=white" />
    <img alt="Tailwind CSS" src="https://img.shields.io/badge/Tailwind_CSS-3-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" />
    <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white" />
    <img alt="Python" src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" />
    <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-17_+_PostGIS-4169E1?style=flat-square&logo=postgresql&logoColor=white" />
    <img alt="SQLAlchemy" src="https://img.shields.io/badge/SQLAlchemy-2.x-D71F00?style=flat-square" />
    <img alt="Alembic" src="https://img.shields.io/badge/Alembic-17_Migrations-5E5E5E?style=flat-square" />
    <img alt="PWA" src="https://img.shields.io/badge/PWA-Offline_Emergency_Mode-B91C1C?style=flat-square" />
  </p>
</div>

> **Emergency & Simulation Notice:** PULSEROUTE is a demonstration and engineering showcase using **synthetic data**. Hospital bed capacity, ambulance tracking, routing ETAs, and hospital-published demo reports are **simulated** and clearly labeled. It does **not** replace official emergency services — in India, always call **112** for life-threatening emergencies.

---

## Problem Statement

During medical emergencies, sending patients blindly to the *nearest* hospital often delays definitive care — the closest facility may lack a cath lab, ICU bed, ventilator, or specialist on duty. Meanwhile, families are left without transparent updates, responders arrive without essential allergy/contact context, and medical apps frequently stop working in low-connectivity situations.

## Solution

**PULSEROUTE** unifies urgent emergency coordination and everyday care around clinical suitability, explicit consent, and honest system status:

1. **Matches patients by clinical suitability** (speciality, equipment, ICU/ER readiness, doctors on duty, and travel estimate) — never distance alone.
2. **Coordinates 4 distinct roles in sync** — Patient, Hospital Admin, Ambulance Operator, and Consented Family — with strict RBAC and honest simulated dispatch labeling.
3. **Protects privacy by design** — expiring hashed QR emergency passes, opt-in offline emergency cards, zero-PHI WhatsApp alerts, and `ENABLE + FORCE RLS` across PostgreSQL.

---

## Unique Features

| Feature | Why It Stands Out |
|---|---|
| **Explainable Clinical Matching** | Ranks facilities on speciality, equipment, ICU/ER readiness, and travel estimate with transparent score breakdowns — never auto-accepting unconfirmed beds. |
| **4-Role Synchronized Emergency Journey** | Patient, Hospital Admin (accept / mandatory-reason reject), Ambulance Operator (fleet assignment, state machine, explicit simulated moving GPS + stale-location `OLD` indicators), and Consented Family (live map hidden instantly when permission is revoked). |
| **Scannable Emergency Health QR Pass** | Zero-dependency **ISO/IEC 18004** SVG & downloadable PNG QR encoder. Encodes only a revocable link (`/emergency-pass/<token>`) — **zero PHI inside the QR**. Public scan works without login, backed by SHA-256 hashing, rate limiting (`20/min`), log redaction, and PostgreSQL `SECURITY DEFINER` RPC (`0017`). |
| **Offline-First PWA Emergency Mode** | Shell-only service worker caches `/emergency-offline` and `/emergency` — **never** `/api/*`, `/emergency-pass/*`, or medical records. Includes direct `112` calling, EN/HI/TE emergency steps, an opt-in local Emergency Card, and honest **`OFFLINE · UNSENT`** drafts. |
| **Everyday Care & Zero-PHI Messaging** | Appointments, private vs. hospital-published reports, prescriptions, diet & hydration plans, recovery check-ins, `PULSE BRIDGE` SBAR handovers, `wa.me` manual generic WhatsApp sharing, and optional **Meta WhatsApp Cloud API** client with fail-closed `X-Hub-Signature-256` webhooks. |
| **Accessible Multi-Domain UI** | Nine cohesive domain visual themes with **Light / Dark / System** mode, English / Hindi / Telugu localization, font scaling, high contrast, and reduced motion. |

---

## Screenshots

*Captured from the verified **Phase 1.3C** browser milestone using synthetic Hyderabad demo data (later batches added dark mode, Emergency QR Pass, Offline Emergency Mode, Ambulance Operator role, and Meta WhatsApp Cloud API readiness).*

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/desktop-landing.png" alt="PULSEROUTE Landing Page" />
      <br /><sub><strong>Landing Page</strong> — Suitability-over-distance preview &amp; 112 notice</sub>
    </td>
    <td width="50%">
      <img src="docs/screenshots/desktop-emergency.png" alt="Emergency Match Finder" />
      <br /><sub><strong>Emergency Match Finder</strong> — Clinical ranking &amp; corridor map</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/desktop-ambulance-loggedin.png" alt="Ambulance Coordination" />
      <br /><sub><strong>Ambulance Coordination</strong> — Stage tracker &amp; simulated ETA/map</sub>
    </td>
    <td width="50%">
      <img src="docs/screenshots/desktop-patient-overview.png" alt="Patient Hub" />
      <br /><sub><strong>Patient Hub</strong> — Request timeline, critical summary &amp; alerts</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/desktop-doctors-records.png" alt="Medical Records" />
      <br /><sub><strong>Doctors &amp; Records</strong> — Medical summary &amp; private documents</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/mobile-emergency-matches-view.png" alt="Mobile Emergency Matches" width="220" />
      <br /><sub><strong>Mobile (390×844)</strong> — Ranked hospital cards &amp; honest statuses</sub>
    </td>
  </tr>
</table>

---

## Connected Healthcare Workflow

```mermaid
flowchart LR
  P["Patient / Bystander"] -->|Emergency details| M["Clinical Match Finder"]
  M -->|Pending request| H["Hospital Admin Portal"]
  H -->|Reject + mandatory reason| M
  H -->|Accept & confirm bay| O["Ambulance Operator"]
  O -->|Assign unit + Sim GPS| T["Synchronized Tracking"]
  T --> P
  T -->|Only if tracking consent active| F["Consented Family Circle"]
  P -->|Time-limited hashed QR| Q["Public Emergency Pass (No Login)"]
  P -->|No internet| W["Offline PWA: 112 + Unsent Draft"]
  H -->|Admission / Discharge| C["Care Hub: Reports, Rx, Diet & Follow-Up"]
```

---

## System Architecture

```mermaid
flowchart TB
  subgraph Client["Frontend (React 18 + Vite + Tailwind + Leaflet + PWA)"]
    UI["9 Domain Themes · Light/Dark/System · EN/HI/TE"]
    QR["Pure-JS ISO/IEC 18004 QR Encoder (SVG/PNG)"]
    SW["Shell-Only Service Worker (blocks /api & /emergency-pass)"]
  end

  subgraph API["Backend (Python 3.11 + FastAPI)"]
    SEC["Argon2id · HttpOnly JWT · CSRF Origin · slowapi · QR Log Redaction"]
    ROUTES["Core · Plan & Book · Coordination · Family/Care · Services · Support"]
    CRYPTO["AES-256-GCM Field Encryption & HMAC Blind Indexing"]
  end

  subgraph Data["Dual Storage (No Silent Fallback)"]
    JSON["Isolated JSON Showcase (Demo Mode)"]
    PG["Supabase PostgreSQL 17 + PostGIS\nPrivate pulseroute schema · Alembic 0001–0017\nENABLE + FORCE RLS · pr_migrator / pr_app_rw / pr_readonly"]
  end

  subgraph Ext["Optional External Integrations (Off by Default)"]
    WA["Meta WhatsApp Cloud API\nZero-PHI + HMAC-SHA256 Webhooks"]
    OSRM["OSRM Route Estimates (Fallback: Sim Corridor)"]
  end

  Client -->|Credentials / Same-Origin Proxy| SEC --> ROUTES
  ROUTES --> CRYPTO
  ROUTES --> JSON
  ROUTES --> PG
  ROUTES -. Opt-in only .-> WA
  UI -. Optional .-> OSRM
```

---

## Privacy & Security Design

- **Authentication & Sessions:** Argon2id password hashing (`argon2-cffi`), RFC 7519 JWT inside `HttpOnly` cookies, CSRF `Origin` checks, and `slowapi` rate limiting.
- **Database Isolation:** Private `pulseroute` schema (Data API off), strict TLS (`sslmode=verify-full`), least-privilege roles (`pr_migrator`, `pr_app_rw`, `pr_readonly`), and `ENABLE + FORCE RLS` on all tables.
- **Append-Only Governance:** `audit_logs` forbids `DELETE` via database trigger; consent grants and withdrawals are recorded as immutable events.
- **Public QR Pass Safety:** Stores only SHA-256 token hashes; exposes only patient-selected fields + authorized emergency contacts; PostgreSQL RPC (`0017`) returns a uniform `"invalid or no longer active"` response to prevent token-state oracle leaks; `QrTokenLogRedactionFilter` redacts raw tokens from server logs; sets `Cache-Control: no-store, private` and `Referrer-Policy: no-referrer`.
- **Encryption & Messaging:** AES-256-GCM field encryption (`*_enc`) with AAD binding and HMAC-SHA256 blind indexes (`*_bidx`); zero PHI in QR images or WhatsApp messages; webhook status updates fail closed unless `X-Hub-Signature-256` verifies.
- **Offline Privacy:** Service worker refuses to cache `/api/*`, `/emergency-pass/*`, `?token=`, or `Authorization` requests; the local Emergency Card is strictly opt-in.

---

## Installation Instructions

### Prerequisites
- Python **3.11+**
- Node.js **18+** (verified on Node 24)

### 1. Clone & Install Backend
```bash
git clone https://github.com/nameerasadaf/pulseroute.git
cd pulseroute/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Install Frontend
```bash
cd ../frontend
npm install
```

### 3. Configure Local Environment *(Optional)*
Copy `backend/.env.example` to `backend/.env` only if connecting PostgreSQL or a Meta WhatsApp test number. **Never commit `.env` files or paste secrets into issues/chat.**

---

## Safe Demo Guide

### Public Read-Only Showcase (`https://pulseroute-ashy.vercel.app`)
1. Open **[`https://pulseroute-ashy.vercel.app`](https://pulseroute-ashy.vercel.app)** and click **Explore Demo** in the hero (routes to `/login#demo-roles`).
2. On `/login`, the app calls `GET /api/health` and confirms `status: "ok"`, `public_demo_mode: true`, `read_only: true`, `demo_mode: true`, and `storage_backend: "json"`.
3. Only after that backend confirmation do the **six compact role-selection cards** autofill the synthetic `@showcase.demo` email and password. Clicking a card **never** bypasses authentication or auto-submits — press **Sign In Securely** to run normal Argon2id verification, CSRF origin checks, rate limiting, and `HttpOnly` JWT cookie issuance.
4. **Public read-only rules:** Browsing, role sign-in, hospital matching, ambulance estimates, and stateless assistant previews work. Writes, edits, file uploads, self-registration, live dispatch, and external SMS/WhatsApp/video are disabled (`403` guard). Do **not** enter real personal or medical details.

> **Important:** The **Explore Demo** button and six-card autofill experience live in this branch and require redeploying to Vercel to appear on `https://pulseroute-ashy.vercel.app`. Automated live browser verification of the deployed URL is currently pending Chrome remote-debugging availability.

### Full Interactive Local Showcase (No PostgreSQL or External Keys)
Run the full connected synthetic showcase locally when you want interactive writes (accept/reject requests, simulated moving GPS, consent toggles, and QR generation):

```bash
# 1. Generate isolated showcase dataset (writes only inside backend/data/demo_showcase/)
cd backend
.venv/bin/python scripts/build_demo_showcase.py

# 2. Launch FastAPI against the isolated showcase
STORAGE_BACKEND=json DEMO_MODE=true \
  STORE_PATH="$PWD/data/demo_showcase/store.json" \
  SESSIONS_PATH="$PWD/data/demo_showcase/sessions.json" \
  AUDIT_LOG_PATH="$PWD/data/demo_showcase/audit.jsonl" \
  .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000

# 3. In a second terminal, launch Vite
cd frontend && npm run dev
```

Open **`http://localhost:5173`** *(API docs: `http://localhost:8000/docs`)*. In local writable JSON dev mode (`public_demo_mode: false`), the login role cards prefill **email only** and require entering the password manually. In PostgreSQL mode (`storage_backend: "postgres"`), all demo role cards are hidden.

### Synthetic Showcase Accounts (`@showcase.demo`)
| Role | Persona | Email | Password | Portal |
|---|---|---|---|---|
| Patient | Meera Nair | `meera@showcase.demo` | `MeeraDemo!2026` | `/patient` |
| Consented Family | Arjun Nair | `arjun@showcase.demo` | `ArjunDemo!2026` | `/family` |
| Hospital Admin | Apollo Jubilee Hills | `hospital@showcase.demo` | `HospDemo!2026` | `/hospital-portal` |
| Ambulance Operator | Demo EMS Fleet | `operator@showcase.demo` | `OpDemo!2026` | `/ambulance` |
| Doctor | Dr. Kavya Reddy | `doctor@showcase.demo` | `DocDemo!2026` | `/doctors` |
| Platform Admin | System Overview | `admin@showcase.demo` | `AdminDemo!2026` | `/admin` |

### Quick 4-Step Walkthrough *(Use separate incognito windows for parallel roles)*
1. **Hospital Accept/Reject:** Sign in as `hospital@showcase.demo` → `/hospital-portal`. Confirm empty reject reason is blocked, then accept `REQ-DEMO-LIVE-02`.
2. **Ambulance Operator & Stale GPS:** Sign in as `operator@showcase.demo` → `/ambulance`. Assign `TS-09-EM-1081 (Simulated)` to `REQ-DEMO-LIVE-02` and click **Start Moving Sim GPS**. Watch the marker turn pulsing amber **`SIM`**; pause >2 min to see it switch to **`OLD` / `Stale sim location`**.
3. **Consent Gate:** Sign in as `meera@showcase.demo` → `/family` and toggle **Ambulance Tracking** ON for Arjun. Watch `arjun@showcase.demo`'s `/family` view show the moving simulated map — toggle OFF and watch it disappear immediately.
4. **QR Pass & Offline Mode:** As Meera, open `/care?tab=pass` → **Generate Scannable QR Pass** → download PNG or open `/emergency-pass/<token>` logged out. Then visit `/emergency-offline` and switch DevTools Network to **Offline** to verify `112`, EN/HI/TE steps, opt-in card, and **`OFFLINE · UNSENT`** drafts.

---

## Verified Testing Results

| Area | Verification Performed | Result |
|---|---|---|
| **ISO/IEC 18004 QR Encoder** | Node.js BCH format/version, finder/timing, RS syndrome (`= 0`) & UTF-8 round-trip (V1–V10, 12B–212B) | **PASS** |
| **Public QR Pass (JSON Showcase)** | No-login `200`, `no-store`/`no-referrer`, consented scopes, SHA-256-only storage, `404`/`410`, `429` rate limit | **PASS** |
| **QR Token Log Redaction** | `QrTokenLogRedactionFilter` unit test including `uvicorn.access` tuple args | **PASS** |
| **Offline PWA Emergency Mode** | `sw.js` syntax, manifest shortcut, opt-in card, EN/HI/TE steps, draft sanitization & honest `dispatched: false` | **PASS** |
| **4-Role Emergency Journey** | Isolated end-to-end RBAC, reject reason (`400`), operator least-privilege, simulated GPS, consent ON/OFF/revoked, unit release | **PASS** |
| **Stale-Location Freshness** | Node.js unit checks (`fresh` / `aging` / `stale` / `missing`) | **PASS** |
| **Meta WhatsApp Cloud API** | Mocked HTTP + HMAC-SHA256 webhook test: consent gate, zero-PHI check, `wamid` confirmation, `sent → delivered → read`, fail-closed `503`/`403` | **PASS** |
| **Database Foundation** | Alembic single head `0017`, `py_compile`, rolled-back live test ready (`tests/test_public_qr_rpc_live.py`); prior live suite passed `23/23` at rev `0013` | **PASS (local)** |
| **Frontend Polish & Integrity** | `0` broken routes, `0` duplicate `(Simulated)` labels, `themes.css` braces `135/135`, `19/19` core files compiled via `esbuild` (`0` warnings) | **PASS** |
| **Launch Prep Checks (this branch)** | `node frontend/tests/requestStatus.test.mjs` (`25/25`), `node --check frontend/public/sw.js`, `python3 -m py_compile` (`api/index.py`, `backend/main.py`, `backend/security.py`, `build_demo_showcase.py`), `vercel.json` valid JSON, 6-card credential/route/gate parity script | **PASS** |
| **Security & Git History Audit** | 216 tracked files + modified working-tree files secret scan (excluding `.env.local` and `.vercel`) | **PASS (0 real secrets)** |

---

## Honest Limitations

- **Synthetic data only:** Not cleared for real patient PHI until clinical, legal, DPDP compliance, and external security audits are completed.
- **Unconnected live providers:** Hospital HMIS/HL7 feeds, live ambulance AVL/GPS hardware, live video consultation rooms (`not_connected`), automated SMS, and unconfigured Meta WhatsApp accounts are **not** connected.
- **PostgreSQL QR RPC (`0017`):** Implemented locally with a rolled-back live test ([test_public_qr_rpc_live.py](backend/tests/test_public_qr_rpc_live.py)); run against your own Supabase project before switching `STORAGE_BACKEND=postgres`.
- **Single-worker dev defaults:** In-memory rate limiting and JSON session/audit files are for local development; production requires shared rate limiting and PostgreSQL mode.

## Roadmap

- [ ] Apply & verify Alembic migration `0017` and complete full PostgreSQL cutover (`STORAGE_BACKEND=postgres`)
- [ ] Configure Redis-backed rate limiting & persistent session revocation for multi-worker/serverless deployment
- [ ] Connect verified Meta WhatsApp Business System User token, approved templates, and HTTPS webhook
- [ ] Integrate real-time video consultation SDK, official HMIS/ABDM adapters, and verified provider onboarding
- [ ] Complete automated CI pipeline (pytest, esbuild/vite build, secret scanning, and Playwright E2E)

---

## Deploying the Read-Only Public Showcase on Vercel (Hobby Plan)

PULSEROUTE ships configured for a **single same-origin Vercel deployment** (`vercel.json` + `api/index.py` + lean root `requirements.txt` + Vite static output in `frontend/dist`) — zero cross-origin cookie issues, zero paid services, zero database required.

**Actual `vercel.json` configuration used:**
- `framework`: `null` and `installCommand`: `""` (skips root auto-install)
- `buildCommand`: `cd frontend && npm ci --no-audit --no-fund && VITE_API_URL="" npm run build`
- `outputDirectory`: `frontend/dist`
- `functions["api/index.py"]`: `maxDuration: 30`, excludes `{frontend/**,docs/**,backend/tests/**,backend/alembic/**,backend/db/**,backend/data/**,.backups/**}`
- `headers`: `/sw.js` → `Cache-Control: no-cache`; `/emergency-pass/(.*)` → `Cache-Control: no-store, private`, `Referrer-Policy: no-referrer`
- `rewrites`: `/api/(.*)` → `/api`; SPA fallback `/((?!api(?:/|$)|assets/|sw\.js|manifest\.webmanifest|icon\.svg).*)` → `/index.html`

**Deployment steps:**
1. Push your reviewed commit to **[`https://github.com/nameerasadaf/pulseroute`](https://github.com/nameerasadaf/pulseroute)** (`main` branch). Do **not** commit `.env.local` or `.vercel`.
2. In Vercel Dashboard → **Add New → Project** → import `nameerasadaf/pulseroute` with **Root Directory** set to `.` (repository root). Leave Framework/Install/Build/Output overrides empty so `vercel.json` controls the build.
3. Add required Environment Variable in Vercel Project Settings (Production & Preview):
   - `JWT_SECRET_KEY` — strong random string (≥ 32 chars): `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`
   - Optional: `VITE_PUBLIC_APP_URL` = `https://pulseroute-ashy.vercel.app` (no trailing slash) for phone-scannable QR codes.
   - Do **not** add `DATABASE_URL` or `WHATSAPP_ACCESS_TOKEN` (`api/index.py` hard-locks `PUBLIC_DEMO_MODE=true`, `STORAGE_BACKEND=json`, `DEMO_MODE=true`, `ALLOW_DEMO_RESET=false`, and `WHATSAPP_ENABLED=false`, and explicitly pops PostgreSQL/WhatsApp secrets before importing `main`).
4. Deploy (or push to `main` to trigger auto-redeploy), then verify:
   - `GET https://pulseroute-ashy.vercel.app/api/health` → `"status": "ok", "public_demo_mode": true, "read_only": true, "demo_mode": true, "storage_backend": "json", "whatsapp_enabled": false`
   - Homepage shows **Explore Demo** CTA and synthetic-data-only read-only warning.
   - `/login#demo-roles` displays all 6 compact role cards, autofills synthetic showcase credentials only after `/api/health` confirms public read-only mode, and signs in normally into each populated dashboard (`/patient`, `/family`, `/hospital-portal`, `/ambulance`, `/doctors`, `/admin`).
   - Deep links (`/emergency`, `/emergency-offline`, `/emergency-pass/<token>`, `/care`, `/family`) load without `404`.
   - `/sw.js` returns `Cache-Control: no-cache`, `/manifest.webmanifest` and `/icon.svg` return `200`.
   - Mobile viewport (`390×844`) navigation drawer works cleanly without horizontal overflow.

> **Serverless Session Note:** On Vercel serverless functions (without Redis/Upstash/PostgreSQL), `HttpOnly` JWT tokens verify across all instances via the shared `JWT_SECRET_KEY`, and logout immediately clears the browser cookie. Server-side `jti` revocation in `/tmp` is per-instance (mitigated by strict read-only mode and 30-minute token expiry). For production multi-user interactive mode, deploy with PostgreSQL + shared session/rate-limit storage.

---

## Documentation

Full specifications, database schemas, migration plans, and historical phase reports are indexed in **[`docs/README.md`](docs/README.md)**.

<p align="center"><sub>Built with care for calm, transparent, privacy-first healthcare coordination.</sub></p>
