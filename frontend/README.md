# WorkConnect frontend

React 19 + TypeScript + Vite single-page app for the WorkConnect marketplace.
It talks **only** to the FastAPI backend (`/api/v1`); it never calls the internal
AI service on port 8002.

Current scope: Phases 3.1–3.14. That covers the foundation, auth, onboarding,
profile and skills, discovery (smart search, voice search, near me,
recommendations, save, not interested), job details and applying, posting a job
with an AI category suggestion, My Work for workers and employers, applicants,
notifications, activity history, the admin dashboard, and basic PWA support.

## Run it

```powershell
cd frontend
npm ci                 # first time, or after package-lock.json changes
npm run dev            # http://127.0.0.1:5173
```

The backend must be running (`phase28.ps1 backend`), and the AI service too for
smart search and recommendations (`phase28.ps1 ai`). Its default CORS settings
already allow `http://127.0.0.1:5173`. To point at another backend, copy
`.env.example` to `.env.local` and change `VITE_API_BASE_URL`.

## Scripts

| Command | What it does |
|---|---|
| `npm run verify` | Type check, lint, unit/component tests and production build |
| `npm run test` | Vitest unit and component tests (no backend needed) |
| `npm run test:e2e` | Playwright integration tests against your **real** running stack |
| `npm run check:contracts` | Compares the live backend OpenAPI with `../backend_openapi.json` |

The first time you run the integration tests, install the browser with
`npx playwright install chromium`. Alternatively, set `$env:PW_CHANNEL = "chrome"`
to use installed Google Chrome.

The full hiring flow test (admin approves, employer publishes, worker applies,
employer shortlists) needs an administrator account. Set `E2E_ADMIN_EMAIL` and
`E2E_ADMIN_PASSWORD` in the same PowerShell window to run it. Without them,
that one test is skipped and the test job is cancelled at the end.

## Structure

```
src/
  app/            App providers, router (code-split routes), query client
  components/
    ui/           Button, fields, alerts, skeletons, confirm dialog
    layout/       App shell: top bar, desktop sidebar, mobile bottom nav, preferences
  features/
    auth/         Session provider, login/register pages, zod schemas
    onboarding/   First-run setup: language, skills, location
    account/      Profile, edit form, skills editor, settings, language sync
    home/         Home feed (recommendations, categories, latest jobs)
    search/       Smart search + browse with URL-driven filters and "near me"
    voice/        Voice search (MediaRecorder, raw audio upload, transcript fix)
    jobs/         Job card, save / not-interested actions, job details
    engagement/   Saved jobs, interaction signals, activity queries
    applications/ Apply panel, my applications, status badges
    employer/     Post/edit job wizard, my postings, applicants, publishing
    notifications/ Notification list, unread badge polling
    activity/     Activity and search history
    admin/        Moderation with rule score, skills catalogue, AI health
    common/       Not-found page
  routes/         Session gate and route guards
  services/api/   Axios client (tokens, refresh), typed endpoints, error mapping
  i18n/ locales/  i18next setup and en / te / hi translations
  lib/            Theme, formatting, geolocation, service worker registration
  types/          contracts.ts generated from backend_openapi.json (unchanged)
  test/           Test setup and helpers
e2e/integration/  Playwright specs for the real backend
```

## Key decisions

- **Sessions.** The access token is kept in memory only. The refresh token is
  kept in `sessionStorage`, so a reload in the same tab stays signed in and
  closing the tab ends it. This is not XSS-proof; an HttpOnly refresh cookie
  would be stronger, but it needs a backend change. Refreshes are single-flight,
  so simultaneous 401s never trip the backend's refresh-token reuse detection.
  Duplicating a tab copies `sessionStorage`. If both tabs then refresh, the
  backend treats it as token reuse and signs both out (safe, just inconvenient).
- **Categories.** The 15 skill-catalogue categories from `GET /skills/categories`
  are the official job categories for browsing and filters. The job form
  (Phase 3.10) will use the same list.
- **Errors.** Every failure is normalized to an `ApiError` kind (network, 401,
  403, 404, 409, 413, 422, 429, 503 …) and shown as a translated message. 429s
  show the `Retry-After` wait. Only transient read failures are retried, once.
  AI requests are never retried automatically.
- **AI calls** run only on explicit submit and are cached for the session,
  which respects the 30/min search limit. The backend's 1,000-job ranking limit
  (503 "Catalog exceeds…") gets its own message asking the user to narrow
  filters. Scores are never shown as percentages.
- **Wages.** Minimum pay and pay sorting are only enabled once a pay period is
  chosen, matching the backend rule that daily and monthly wages can't be
  compared.
- **Route guards** are for usability. The backend is the security boundary.
- **Translations.** Telugu and Hindi strings were written for this batch and
  should be reviewed by a native speaker. Job posts are shown in their original
  language, and nothing is auto-translated.

- **Interaction signals.** The app sends only the event types the backend
  accepts from clients: view (with time on page), click, search (keyword
  browsing only; smart and voice search record their own) and dismiss. Save,
  apply and withdraw are recorded by the backend itself. Nothing is sent for
  your own jobs or when signed out.
- **Voice search.** Audio is recorded with MediaRecorder (Opus/WebM where
  supported), stops automatically before 30 seconds, is checked against the
  10 MiB limit, and is sent as raw bytes to `POST /ai/voice-search` with the
  chosen language (`en`, `te` or `hi`). The transcript can be corrected and
  re-run as a normal smart search.
- **States.** State fields (profile, onboarding, job form, search filter) are a
  list of the 28 states and 8 union territories, so spellings match in filters.
  Old typed values are shown with their official name when recognisable
  ("andhrapradesh" becomes "Andhra Pradesh") and the fix is saved the next time
  the form is saved; unrecognised values stay selectable as "(as saved)".
- **Location.** Coordinates are only requested after the user taps "Use my
  location", and are rounded to about 100 m before they are sent.
- **Applicants.** The employer who owns a job sees each applicant's name, number
  and message, never their email. Workers never see a "places left" count.
- **Phone numbers.** Once an application is accepted, that worker and that
  employer see each other's phone number; the backend sends `null` in every other
  status. Both are told before they apply or accept, and can add a missing
  number on the spot.
- **Email codes.** New accounts confirm their email with an 8-digit code before
  they can apply or post, but only while the backend can send email
  (`python -m app.scripts.setup_email`). Accounts from before that are never
  blocked. A forgotten password uses the same kind of code; an admin can also
  hand one over from Admin > Forgotten passwords.
- **Risk screening** is shown as a rule score out of 13 with the matched rules.
  It is never shown as a percentage or a fraud probability.
- **Language.** Telugu and Hindi texts are loaded on demand. When signed in,
  the interface language is saved to the profile's `preferred_language`.
- **PWA.** `public/sw.js` caches only the app shell and hashed build files, never
  API responses. It is registered in production builds only.
