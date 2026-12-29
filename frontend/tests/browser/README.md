# PULSEROUTE — Browser Verification Scripts (Dev-Only, Zero Repo Dependencies)

These reusable scripts verify Phase 1.3C layouts, navigation, domain themes, auth toast placement, accessibility attributes, console/network errors, and multi-viewport screenshots (`1440×900`, `768×1024`, `390×844`) **without** adding Playwright to `frontend/package.json` or `backend/requirements.txt`.

## Files
- `serve-dist.mjs` — lightweight Node static server for `frontend/dist` with `/api/*` proxy to `http://127.0.0.1:8000`.
- `verify-all.mjs` — sequential headless Chromium verification suite (logged-in Patient flow, all primary routes/tabs, Desktop/Tablet/Mobile checks, JSON report).
- `run-all.sh` — runs FastAPI against an **isolated temporary copy** of `backend/data/store.json`, starts `serve-dist.mjs`, executes `verify-all.mjs`, and tears both child servers down cleanly on exit.

## How to Run (Optional Temporary Install)
Install Playwright temporarily **outside** the repository (e.g., `/tmp/pr-playwright`, ~316 MB including Chromium headless shell):

```bash
npm --prefix /tmp/pr-playwright install --no-save playwright
PLAYWRIGHT_BROWSERS_PATH=/tmp/pr-playwright/browsers /tmp/pr-playwright/node_modules/.bin/playwright install chromium --only-shell
```

Build the frontend (if not already built) and run with the Patient demo password supplied via environment variable (never hardcoded):

```bash
npm --prefix frontend run build
PR_PATIENT_PASSWORD='<your-local-demo-password>' bash frontend/tests/browser/run-all.sh
```

Screenshots and `final-verification-report.json` are written to `PR_SCREENSHOT_DIR` (defaults to `/tmp/pr-verification-output`).

When finished, you can safely delete `/tmp/pr-playwright` to reclaim disk space.
