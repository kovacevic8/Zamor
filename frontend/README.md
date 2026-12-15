# Frontend (built in Phase 1 by `frontend-engineer`)

## Getting started

```bash
cd frontend
npm install                     # once (also done by `make setup` at the repo root)
npx playwright install chromium # once, for the e2e tests
npm run dev                     # http://localhost:3000 (signed in, the app opens on /today)
```

The app needs the backend on `http://localhost:8000`. For local development without Postgres
or an LLM key, run it with SQLite and the deterministic stub parser (from `backend/`):

```bash
DATABASE_URL=sqlite+pysqlite:///./e2e.db DB_AUTO_CREATE=true LLM_PROVIDER=stub COOKIE_SECURE=false \
  uv run uvicorn app.main:app --port 8000
```

`COOKIE_SECURE=false` is required on plain http or the browser drops the auth cookie. With a
real key use `make dev` at the repo root instead (Postgres via `make db-up`, `LLM_PROVIDER=anthropic`).

Checks (the root `make check` runs the first four):

```bash
npm run lint        # eslint .
npm run typecheck   # tsc --noEmit
npm run test        # vitest run (unit tests, jsdom)
npm run build       # next build
npm run test:e2e    # playwright test, 375x812 mobile Chromium (see below)
npm run gen:api     # regenerate src/lib/api/schema.d.ts from the running backend's /openapi.json
```

End-to-end tests: `npm run test:e2e` (or `make e2e`) starts **both** servers itself
(`playwright.config.ts` `webServer`): the backend exactly as above, after `rm -f e2e.db` so
every run begins with an empty database, and `npm run dev`. If a server is already listening on
its port it is reused (`reuseExistingServer`, off in CI), so you can keep your own dev servers
running. To run next to other servers, set `E2E_API_PORT` / `E2E_WEB_PORT` (defaults 8000 / 3000;
a non-default backend port uses its own `e2e-<port>.db`). To run against an already running stack instead,
set `E2E_BASE_URL` (no servers are started; see "e2e/csp.spec.ts" below). Specs: `e2e/smoke.spec.ts` (shell, floating nav with the + button, 44px targets, Trends/Body
default week, the Simple / Detailed memory, the `/week` -> `/trends` redirect),
`e2e/auth.spec.ts` (gating, wrong password, log out), `e2e/log-flow.spec.ts` (AC1.10: log ->
review -> correct -> save -> history -> correct again -> corrections list; clarification
re-parse), `e2e/parse-errors.spec.ts` (`POST /sessions/parse` mocked with `page.route`: 503
`parser_unavailable` and a `failure` body; the text stays, the raw model output never renders),
`e2e/load-flow.spec.ts` (AC2.4/2.6: log -> set session RPE -> the detail's "Estimated session
load" with confidence and source -> "How was this calculated?" -> session-level RPE correction
-> Trends total (Simple) and day strip, averages, sessions list (Detailed) -> Body unmapped list
-> "Help us understand this drill" -> region numbers, stat cards, the region detail at
`/body?region=`, explanation -> Today's stat cards; axe on Trends, Body and Today) and
`e2e/body-detailed.spec.ts` (Body in Detailed: headless Chromium is a software renderer, so
the drawn figure stands in for the 3D muscles; region zoom, muscle rows, the detail card, the
steps back and the full list of 114) and
`e2e/body-a11y.spec.ts` (AC2.5: 17 labelled values, accessible names with "AU", the level
legend, keyboard activation opening the region detail, the Detailed list, axe on Body, Trends
and Today). Phase 3 (T5b, against the stub backend): `e2e/checkin.spec.ts` (save a check-in,
the collapsed card, "Log a few more days to compare with your usual"), `e2e/soreness.spec.ts`
(Body log mode: pain 8 shows the API's guidance verbatim as a status with "Shown because of
severe pain."; soreness 9 elsewhere shows none; the entries on Body and `/you`; delete; a
back-filled day that completes 3 consecutive days of pain shows the persistent guidance in the
save notice from `guidance_today`),
`e2e/vocabulary.spec.ts` (map an unmatched drill with "Remember this" on, `/you` lists it, the
exact phrase then parses on the `vocabulary` path, its quantity answer stays on that path,
"Same as last time" replays on the `repeat` path) and `e2e/narrative.spec.ts` (the stub
narrative with its label and a citation chip to the session; `page.route` mocks a `fallback`
report and a 429 `regenerate_limit`), `e2e/sharing.spec.ts` (Phase 5: an adult shares load with a
second account in the coach role; the coach sees the athlete and the load view under the
"views are recorded" banner; the athlete sees the view in "Who viewed what"; "Stop sharing" gives
the coach the not-found state) and `e2e/guardian.spec.ts` (a 15-year-old makes a guardian code,
an adult redeems it on `/guardian`, the minor accepts and both see "Active from ..."; the minor's
coach grant reads "Waiting for guardian approval" and the coach sees nothing),
`e2e/planning.spec.ts` (Phase 5 T4b: an adult shares training and load with a coach through the
API; the coach builds a group proposal on `/coach` with the Decode review; the athlete accepts it
from Plans after changing the duration; the session detail shows planned vs logged; the coach
sees "Accepted", the same comparison and the weekly overview) and
`e2e/guardian-proposals.spec.ts` (the guardian page before a link is active shows no proposals
and the API answers 404; a minor's Plans screen says "Your guardian can see proposals sent to
you."), `e2e/multi-sport.spec.ts` (Phase 7, AC7.2: a swimmer signs up through the form with a
required main sport and other-sport chips, then sees no tennis navigation, prompts or examples on
Today, Decode, the session detail, History, Trends, Body, /you, Sharing, Plans and Your data; a
tennis athlete still sees the matches editor, the Tournaments tab, the serves card, the dominant
hand and equipment sections and the surface picker, and switching sports on /you turns them off
and on; the API's `sports_conflict` message). The sharing and planning specs open extra accounts with `browser.newContext()`. Axe (serious/critical = 0, `expectNoSeriousAxeViolations`)
runs on Today, Body in log mode, You and Trends with the narrative. Phase 3 signups pass
`timezone: RUNNER_TIMEZONE` to `signUpViaApi` so the browser's "today" (check-in and soreness
dates) is never in the athlete's future. History and the auth screens are checked for horizontal overflow at 375px and for
banned wording (AC1.11 / safety: no "AU", "load", "risk", "injur"); the load screens (Today,
Decode session, Trends, Body, session detail) use `checkLoadScreen` (fits 375px, no
risk/injury/danger/diagnosis wording). The one exemption, in `expectNoAlarmWording` and in the
unit scan of `copy.test.tsx`: the backend's exact `SAFE_FALLBACK` string (its safety-approved
"pain or injury questions" pointer; docs/PROGRESS.md Decisions 2026-10-10), held in
`src/test/wording.ts` with `BANNED_WORDING` and removed verbatim before matching;
`src/test/wording.test.ts` reads `backend/app/safety/language.py` so a backend edit fails it. Today shows the week's estimates and the Decode screen's
primary button is "Add to my body load" from the Zamor design on (`docs/DESIGN.md`), which is
why those two screens moved from `checkScreen` to `checkLoadScreen`. The Playwright
project pins `locale: "en-GB"` because the UI formats for the device locale. The backend is
started with `LOGIN_RATE_LIMIT_ATTEMPTS=1000` and `SIGNUP_IP_RATE_LIMIT_ATTEMPTS=1000` (parallel
specs share one login and one signup bucket per IP) and `INTEGRATIONS_FAKE=1` with `PUBLIC_BASE_URL=http://localhost:<E2E_WEB_PORT>` (the in-process fake WHOOP
and its consent page, `e2e/integrations.spec.ts`: connect through `#allow`, the success message, the
imported workouts "From WHOOP" in review, RMSSD on Recovery, Sync now, disconnect with data
deletion, and the `#deny` path; a reused backend without these settings fails that spec) and
`TRUSTED_PROXY_IPS=127.0.0.1,::1` (a local convenience only: Next.js passes
a client-supplied `X-Forwarded-For` through unchanged, so this makes the header spoofable in
dev; in production list the Next.js address only behind an appending reverse proxy, see
`docs/API.md` "Trusted proxies").

Account emails in e2e (launch final L5): every signup sends the current `GET /legal` versions
(`signUpViaApi`, or `agreeAndCreateAccount` for the form). New accounts are unconfirmed; specs that
share, link a guardian or connect an app sign up with `verified: true`. The e2e backend logs
account emails without their links, so `issueAuthToken(email, purpose, newEmail?)` stands in for
the inbox: `e2e/scripts/issue_auth_token.py` issues a token with the backend's own `issue_token`
straight into the e2e SQLite file (`backend/e2e.db` or `e2e-<port>.db`) and the spec opens
`/verify-email#token=...`, `/reset-password#token=...` or `/confirm-email-change#token=...`
(`e2e/account-email.spec.ts`; skipped with `E2E_BASE_URL`).

Backend connection: the browser only ever calls this origin. `next.config.ts` rewrites
`/api/:path*` to `${API_URL}/api/:path*` (default `http://localhost:8000`), so the httpOnly
auth cookie set by FastAPI is first-party. `API_URL` is read on the Next.js server only
(`src/lib/server/backend.ts`, shared with the upload route below); it is never exposed to the
client. The rewrite keeps Next's default proxy limits (10 MB body, 30 s). The rewrite's
destination is resolved at **build** time (`next build` writes it into
`.next/routes-manifest.json` and the standalone `server.js`; verified on Next 16.3), so a
production build must be made with the right `API_URL`; the upload route reads `API_URL` per
request at runtime.

Production image: `frontend/Dockerfile` (multi-stage, `node:24.13.0-alpine3.23`; `npm ci`,
`next build` with `output: "standalone"`; the runtime stage holds only `.next/standalone`,
`.next/static` and `public/`, runs as the non-root `node` user on `HOSTNAME=0.0.0.0`, `PORT=3000`,
with a `wget` healthcheck on `/`). Build it with the backend origin as a build argument, e.g.
`docker build -t zamor-frontend --build-arg API_URL=http://backend:8000 frontend` (default
`http://backend:8000`); the same value becomes the runtime `API_URL`, so do not override it with
`docker run -e` (that would move the upload route only). `frontend/.dockerignore` keeps `.env*`,
`node_modules`, `.next` and test artefacts out of the build context; the image holds no secrets.

Large upload: `POST /api/v1/imports/apple-health` (Apple Health exports, often hundreds of MB)
has its own route handler, `src/app/api/v1/imports/apple-health/route.ts`. Filesystem routes
take precedence over the `/api/:path*` rewrite (rewrites returned as an array run after the
filesystem; verified on Next 16.3 with the dev server: the handler answered, the backend log
showed only the forwarded requests, and other `/api` paths still hit the 10 MB cap). The
handler (`src/lib/server/uploadProxy.ts`) streams `request.body` to the backend with
`duplex: "half"` and never buffers it; answers `413 import_too_large` when the declared
`Content-Length` is above 512 MB + 64 KB (the backend's `IMPORT_MAX_UPLOAD_BYTES` default caps
the file part at 512 MB; the 64 KB covers the multipart boundaries and part headers) before
forwarding anything, and aborts with 413 once the streamed bytes pass that cap; forwards
content type and length, the cookie and the headers the rewrite would pass; times out (this
route only, 504) after 60 s without a body chunk while sending (reset on every chunk, so a slow
but steady upload of any length is fine) and after 2 minutes waiting for the backend's answer
once the body is fully sent (502 when the backend is unreachable); and passes the
backend's status, body and every `Set-Cookie` through. Since launch final L4 that answer is
`202 {job_id, status: "processing"}` (the parse runs in the background); the Connect data page
polls `GET /api/v1/imports/jobs/{id}` every 2 s through the normal rewrite
(`src/lib/integrations/importJob.ts`), stops on unmount, and gives up after 15 minutes with
"Still working — check back later." The job id lives only in the page's state: a finished
import shows up in Review workouts. Authentication stays with the backend
(it answers 401 before reading the body). `src/proxy.ts` does not match `/api`, so nothing
buffers the body before the handler.

Auth gating: `src/proxy.ts` (Next 16 request proxy) redirects `/today`, `/body`, `/trends`,
`/week`, `/history`, `/sessions/*`, `/tournaments/*`, `/you` to `/login?next=<path>` when the `athleteos_access` cookie is
absent, and `/login` / `/signup` **and the landing root `/`** to `/today` when it is present
(the emailed-link pages `/verify-email`, `/reset-password`, `/confirm-email-change` and
`/forgot-password` are public and work signed in or out; they read the token from
`location.hash` once, clear it with `history.replaceState`, and keep it in memory only)
(without the cookie `/` passes through untouched: it is the public landing page). This is a
presence check only; the backend validates the token, and any 401 from the API clears the
cookie (`POST /auth/logout`) and redirects to `/login`.

Brand: the UI, metadata, manifest and icons say **Zamor** (`src/lib/brand.ts`, `docs/DESIGN.md`);
the package, cookie name and API paths keep `athleteos`. Design tokens live in
`src/app/globals.css` (`--load-rest` .. `--load-very-high` are the ordinal load scale, `--accent`
the lime; dark theme keeps the same roles; Phase 7b: the signed-in app overrides them in
`src/app/app.css`), with `rounded-card` / `rounded-button` /
`rounded-chip` / `shadow-card` utilities from the `@theme` block.

Landing page (`/`, `src/app/page.tsx`, `src/components/landing/`, `src/lib/demo/` for the
deterministic "Example week" dataset with `by_day` per region, `src/lib/waitlist/` for the
early-access form): the example deltas go through the app's `formatDeltaVsLastWeek` (nearest 5%,
so the shoulder's +38% reads "+40% vs last week"); the form posts the generated `WaitlistRequest`
with `source` "landing", or "instagram" when the page was opened with `?src=instagram`
(case-insensitive, anything else falls back to "landing"; `waitlistSourceFromSearch`); the small
print says what is stored and that it is deleted once the beta opens, and adds "To be removed
sooner, email <address>." only when `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL` is set (see "Public
contact settings"). The footer links `/privacy` and `/terms`, and "Instagram @<handle>" only when
`NEXT_PUBLIC_INSTAGRAM_HANDLE` is set.

Public contact settings (launch final L2, `src/lib/publicConfig.ts`): two optional **build-time**
variables, inlined into the client bundle by `next build` (so they are public, must never hold a
secret, and a change needs a rebuild):

| Variable | Example | Shown |
|---|---|---|
| `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL` | `privacy@zamor.app` | landing small print: "To be removed sooner, email <address>." (a `mailto:` link) |
| `NEXT_PUBLIC_INSTAGRAM_HANDLE` | `zamor.app` (a leading `@` is dropped) | landing footer: "Instagram @zamor.app", linking to `https://www.instagram.com/<handle>/` |

Unset, empty or malformed values (not an email; not 1-30 letters, digits, dots or underscores)
hide the line instead of showing a placeholder. Locally put them in `frontend/.env.local`
(git-ignored); for the image pass `--build-arg NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL=...
--build-arg NEXT_PUBLIC_INSTAGRAM_HANDLE=...` (the Dockerfile declares both).

Legal pages (launch final L2): `/privacy` and `/terms` (`src/app/(legal)/`, public, outside the
auth gate, also open when signed in) fetch `GET /api/v1/legal/{privacy|terms}` (`{version,
content_markdown, is_template}`; the type in `src/lib/api/types.ts` is a temporary mirror of the
backend's `LegalDocumentOut` until `schema.d.ts` is regenerated) and render the Markdown with the
small allowlisted renderer in `src/lib/legal/markdown.ts` + `src/components/legal/Markdown.tsx`:
headings, paragraphs, lists, quotes, rules, code, bold, italic and links to `https:`, `http:`,
`mailto:`, `/...` or `#...` only; no `dangerouslySetInnerHTML`, raw HTML stays literal text, no
dependency and nothing that needs a CSP change. A leading `# Title` becomes the page's `<h1>`.
While `is_template` is true the page shows "This is a draft and will be replaced before launch."
The signup form links both pages (new tab); the required acceptance checkbox and the accepted
versions arrive in L5 (hook comment in `SignupForm.tsx`).

Validation errors (`src/lib/api/validation.ts`): a FastAPI 422 list never reaches the screen as
Pydantic wording. `toApiError` maps each `{loc, type}` to a plain sentence for its field
("Password needs at least 8 characters.", "Duration must be more than 0."), exposed as
`ApiError.fieldErrors`; `ApiError.message` is that sentence when exactly one field has a known
problem, else "Something in this form isn't right. Check the highlighted fields." Only a number
(a length or bound) is ever read out of `msg`. The signup form highlights fields from
`fieldErrors`.

Phase 4 (tennis depth, T5a on fixtures; `src/components/tennis/`, `src/lib/tennis/`):
Decode session gains a Matches card (tennis sessions, or when the parser proposed matches;
score with the API's format hint (optional since Phase 5 T0: empty is sent as `null` and shown
as "no score"), result chips, "Who retired" chips (I retired / Opponent retired, only when the
result is Retired or the score ends in "ret"), opponent level, the athlete's 1-10 rating,
surface defaulting to the session's) and a folded "Conditions" section (temperature band,
humidity band, indoor/outdoor), sent as `SessionCreateRequest.extras` only when something was
said. The session detail edits matches through `/sessions/{id}/matches` and `/matches/{id}`
and conditions through `PATCH /sessions/{id}`. History has Sessions / Tournaments tabs
(`?tab=tournaments`); `/tournaments/[id]` shows dates, the deterministic brief as plain facts
("Last 7 days: 4 sessions, estimated 1,240 AU, 2 matches", with confidence and source), the
matches and the sessions, with edit and delete. `/you` adds the dominant hand
(`PATCH /auth/profile`) and equipment by kind ("Restrung 12 hours of tennis ago", whole hours
from `usage_minutes_since_last_event`; add, add a date, retire, delete). Trends has a Serves
card (a reported count, "Reported", confidence, source, day strip, "vs last week" and "vs your
average of the last 4 weeks"); the shoulder, elbow and forearm details show "About N% of this
estimated tennis load was on your dominant (right) side" (N rounded to 5) or a link to set the
dominant hand; regions that dropped to zero read "0 AU" with "down from last week, no logged
load this week"; the explain sheet lists the surface factor and the dominant-side share, each
flagged "expert estimate, not yet reviewed". The banned-wording scan (`src/test/wording.ts`)
adds imbalance, overload, overuse and wear(s)/wearing/worn out, and the copy scan covers the
new directories. Fixtures: `src/test/tennisFixtures.ts`, served statefully by
`fixtureEndpoints.ts` (`setFixtureHandedness`, `FIXTURE_DROPPED_WEEK_START`,
`FIXTURE_SURFACE_WEEK_START`). Phase 4 review fixes (engine 0.3.1): a region total (Body row,
not under a load-type filter, and detail) or the week (Trends, under the heatmap) with
`surface_adjusted` shows "Includes a surface adjustment (expert estimate, not yet reviewed)";
the session load card lists `SessionLoadExplanation.side_split` per upper-limb region (same
descriptor, confidence, badge and unsplit line as the region detail; the /you link when the
dominant hand is unset and the session has a stroke with a share). `src/lib/tennis/scoreCases.test.ts`
runs the backend's shared `backend/tests/fixtures/score_cases.json` through `normalizeScore`.

API types: `npm run gen:api` (backend must be up) regenerates `src/lib/api/schema.d.ts` from
the OpenAPI schema. The file **is committed** so `tsc` works without a running backend;
regenerate it whenever the backend schemas change. See `src/lib/api/README.md`.

PWA icons: `public/icons/icon-{192,512}.png` (manifest) and `src/app/apple-icon.png` (Apple
touch icon, file convention) are generated by `npm run make:icons` (`scripts/make-icons.mjs`, a
dependency-free PNG writer that draws the lime "Z" of `icon.svg` on the brand blue). `src/app/icon.svg` is the favicon and `src/app/manifest.ts` the web
manifest. Do not set `metadata.icons` in `layout.tsx`: a config value makes Next ignore the
file-based icons.

`AGENTS.md` is written by `next dev` (it points AI agents at the bundled Next.js docs); keep it
so `next dev` does not also create a `CLAUDE.md` here.

Phase 7b (teams, the shared record, supporter home, quieter estimates, VITAL app look;
docs/DESIGN.md sections 1.1 and 16):
- **Look.** `(app)/layout.tsx` wraps the signed-in app in `[data-theme="app"]` with the Geist
  fonts (`SITE_FONT_CLASS`) and `src/app/app.css` (dark glass tokens under the same names as
  `globals.css`, the ambient photo `AppAmbient`, glass header and tab bar, enter motion, all off
  under reduced motion). `--surface-solid` (new token) is the opaque surface for sheets and menus.
  The website (`[data-theme="site"]`) is unchanged.
- **Quieter estimates (AC7b.13).** No load number prints "Estimated" (`loadLabel` returns the
  label as is, `describeEstimate` drops the word). `LoadInfo` (`src/components/load/LoadInfo.tsx`,
  method texts in `src/lib/load/method.ts`) is the info control: a 44px button named "About
  <name>: how it is worked out, confidence and source" opening a panel with the method, the
  confidence, the source and the estimate note; Escape closes it. `LoadStat` always has one;
  `CompactLoadValue` takes `info` or the parent puts a `LoadInfo` beside the link or button it
  sits in; charts and grids have one at their heading. Markup contract: `data-load-number`,
  `data-load-info-scope`, `data-load-info` (`e2e/helpers.ts` `expectQuietLoadNumbers`,
  `expectInfoControlWorksByKeyboard`). The `ai_estimated` source label reads "Filled in by AI".
- **Signup and homes (AC7b.12).** `SignupForm` asks "How will you use Zamor?" (`primary_use`,
  athlete by default; `403 adults_only` shows `PRIMARY_USE_ADULTS_ONLY`). `src/lib/home/landing.ts`
  picks the landing page after signup and login (`?next=` wins): `/today` for athletes, `/home`
  (`SupporterHome`) for staff and guardians. `BottomNav` shows Home · Today · + · Teams · History
  to supporters; `PrimaryUseSetting` on `/you` changes it (adults only). The proxy still sends a
  signed-in visitor of `/`, `/login`, `/signup` to `/today` (it cannot see `primary_use`).
- **Teams.** `/teams` (`TeamsScreen`), `/teams/[id]` (`TeamScreen`),
  `/teams/transitions/[membershipId]` (`TransitionReportScreen`), the header `TeamSwitcher`
  (adults with a team; `notifyTeamsChanged()` refreshes it). Hooks and role hints in
  `src/lib/teams/hooks.ts` (the API decides; a hidden team is `404` -> "nothing to show"), copy in
  `src/lib/teams/copy.ts`. Every team endpoint is adults only, so nothing is fetched for a minor.
- **Records.** `/records` (`MyRecordScreen`, the athlete's own record), `/records/[id]`
  (`RecordDetailScreen`: actions and versions), `RecordEditor`, `ShareDialog` (the share preview
  before approving a restriction summary, listing `fields_shown` from the API), `RecordRows`.
  Rules in `src/lib/records/forms.ts` (`writableTypes`: clinical and psych notes only while
  `GET /records/capabilities` allows them, AC7b.8; capabilities fail closed), copy in
  `src/lib/records/copy.ts`. `/shared/[athleteId]` has the tabs Overview / Timeline / Health &
  Recovery / Team & Access (`?tab=`); a tab exists only when it has something to show and never
  carries a count. The grant form adds the Phase 7b roles (adults), the staff-note categories
  (restriction summaries, clinical notes, nutrition notes; filtered by `ROLES_FOR_CATEGORY`) and
  "Through a team" (`team_id`).
- **Tests.** Fixtures in `src/test/teamsEndpoints.ts` (re-exported by `fixtureEndpoints.ts`:
  `TEAM_IDS`, `RECORD_IDS`, `setFixtureTeamRole`, `setFixtureClinicalNotesEnabled`,
  `TRANSITION_REPORT_FIXTURE`; `setFixturePrimaryUse` in `fixtureEndpoints.ts`). Unit:
  `components/teams/Teams.test.tsx`, `components/records/Records.test.tsx`,
  `components/home/SupporterHome.test.tsx`, `components/auth/PrimaryUse.test.tsx`,
  `components/load/LoadStat.test.tsx`; the copy scan covers the new directories. Playwright:
  `e2e/teams.spec.ts` (AC7b.6, AC7b.8, the share dialog), `e2e/supporter-home.spec.ts`
  (AC7b.12), `e2e/quiet-estimates.spec.ts` (AC7b.13). `signUpViaApi` takes `primary_use`.

## Stack
Next.js 16 (App Router, Turbopack) · TypeScript strict · Tailwind CSS 4 · Vitest + Testing
Library (unit) · Playwright (e2e) · `openapi-typescript` for API types · installable PWA
(manifest + icons).

## Scaffold (Phase 1, first task)
`create-next-app` refuses non-empty directories, so scaffold beside this folder and move in:
```bash
npx create-next-app@latest frontend-tmp --typescript --tailwind --eslint --app --src-dir \
  --import-alias "@/*" --use-npm --yes
mv frontend-tmp/* frontend-tmp/.[!.]* frontend/ 2>/dev/null; rmdir frontend-tmp
```
Keep this README (merge, don't overwrite). Then add dev deps: `vitest`, `@vitejs/plugin-react`,
`jsdom`, `@testing-library/react`, `@testing-library/jest-dom`, `@testing-library/user-event`,
`@playwright/test`, `openapi-typescript`.

## Required `package.json` scripts (the root `make check` calls the first four)
| script | command |
|---|---|
| `lint` | `eslint .` |
| `typecheck` | `tsc --noEmit` |
| `test` | `vitest run` |
| `build` | `next build` |
| `test:e2e` | `playwright test` (run by `make e2e`, needs backend running) |
| `gen:api` | `openapi-typescript http://localhost:8000/openapi.json -o src/lib/api/schema.d.ts` |

## Structure
```
src/app/(auth)/login, signup      src/app/(app)/today        src/app/(app)/sessions/[id]
src/app/(app)/body, trends        src/app/(app)/history      src/components/
src/app/(app)/week (redirect)     src/app/page.tsx (landing) src/lib/load/ (Phase 2 DTOs, fixtures, hooks)
src/app/(app)/you (profile)       src/lib/phase3/ (Phase 3 types, hooks, copy)
src/app/(app)/tournaments/[id]    src/lib/tennis/ (Phase 4 forms, descriptors, copy, hooks)
src/lib/api/ (typed client + schema.d.ts)                    src/proxy.ts (auth gating)
```
Route groups do not affect URLs: `/login`, `/signup`, `/today`, `/body` (and `/body?region=<id>`
for the region detail), `/trends`, `/history` (`?tab=tournaments`), `/sessions/:id`,
`/tournaments/:id`, `/you`. `/week` is a server redirect to
`/trends` that keeps a valid `?start=` (`src/lib/load/weekRedirect.ts`). `(app)/layout.tsx` is
the signed-in shell (header with the **Zamor** wordmark, the athlete's name (a link to `/you`) and "Log out", 16px
gutters, safe-area padding, the floating pill bottom navigation Today / Body / **+** / Trends /
History; the + is a 56px primary circle labelled "Log a session" that links to `/today#log` and
focuses the composer) wrapped in `AthleteProvider` (`GET /auth/me` once); `(auth)/layout.tsx` is
the minimal shell without navigation. `/` is the public landing page; with the auth cookie the
proxy sends it to `/today`.

- `src/components/ui/` — shared primitives: `Button`, `Input`, `TextArea`, `Select`, `Label`,
  `FieldError`, `Chip`, `ConfidenceBadge`, `ConfidenceDots` (the compact one-to-three-dot
  indicator with the level word for assistive tech), `SourceBadge`, `Card`, `Spinner`,
  `ErrorMessage`, `EmptyState`, `PageTitle` (heavy italic display heading with an optional
  eyebrow and right-aligned aside), `SegmentedControl` (a generic `role="tablist"` track with a
  sliding thumb, 44px, arrow keys) and `ViewToggle` on top of it (Simple / Detailed; the mode
  itself comes from `useViewMode(screen)` in `src/lib/load/`, remembered in `localStorage` under
  `zamor.view.<screen>` inside try/catch).
- `src/components/auth/` — `SignupForm`, `LoginForm` (validation + `onSubmit(values)` +
  `submitError`), `LoginScreen`/`SignupScreen` (own the request and the `?next=` redirect).
  `validateSignup` pre-checks the age against the device date: under 13 -> the `signup_under_13`
  copy is shown and nothing is sent (the server's check stays authoritative).
- `src/components/layout/` — `AppHeader`, `BottomNav` (`navHref` keeps `?start=` between Trends
  and Body), `AthleteProvider`.
- `src/components/today/` — `TodayScreen` ("Your body this week" + compose <-> Decode session on
  one route; focuses the composer when opened at `#log`), `BodyThisWeek` (the week's
  `OverallLoadCard`, body map, `RegionStatCards`, and in Detailed the `RegionList`; fetches the
  current and the previous week), `CheckinCard` (Phase 3, see below), `LogComposer` (the
  `ComposerChips` quick-log row, textarea, date, Parse), `MicButton` +
  `useSpeechRecognition` (Web Speech API), `RecentSessions`.
- `src/components/session/` — `SessionReview` ("Decode session": the text in a bubble, one card
  per activity with its quantities, `KbChips` from one `useKbActivities()` for the screen
  (movement chips in grey; body-part chips in two tiers by the entry's weight, **primary** from
  0.7 and **secondary** below, `src/lib/load/kb.ts`, never the load-level words, whole body left
  out, with the note "Body parts come from the knowledge-base entry; the load estimate is
  computed after you save."; an unmatched activity reads "Not recognised yet" with the
  `ActivityPicker`, whose pick sets `canonical_id`; one reserved row while the list loads),
  assumptions as "Tap to change" buttons that open the fields and focus the field they are
  about, fields folded for confident matched activities and open for anything the parser
  flagged, primary button "Add to my body load"; a repeated save of the same draft, `409
  parse_run_already_used`, shows the API's "This session has already been saved." as a status
  note and, via `onAlreadySaved` / `src/lib/session/alreadySaved.ts`, opens the stored session
  found by its `parse_run_id` (else `/history`), never saving twice), `SessionFields`
  (`fields="all"` on review, `"patchable"` on the detail edit), `ActivityCard` (eyebrow
  "Activity N" as the accessible name, title + `summary`, lime assumptions banner),
  `ActivityFields` (shared by review and detail edit), `ActivitySummary`, `ClarificationCard`,
  `CorrectionsList` (activity-level and session-level rows), `SessionDetailScreen`,
  `SessionLoadCard` (Phase 2), `SessionListItem`, `RememberPhraseToggle` (Phase 3, see below).
- `src/components/history/` — `HistoryScreen`.
- `src/components/load/` (Phase 2, Zamor restyle) — `TrendsScreen`, `BodyScreen` (list view and
  the region detail at `?region=`), `WeekSelector`, `WeekStrip`, `WeekSummary` (`showTotal`),
  `WeekSessionsList`, `CompletenessIndicator`, `LoadStat` (+ `CompactLoadValue` for rows and
  cards), `OverallLoadCard` (lime change pill, weekly total, completeness), `BodyMap` (coloured
  by level), `LevelPill` / `LevelLegend`, `RegionList` (all 16 regions, bars,
  deltas), `RegionStatCards` (Most loaded / Next highest / Least loaded, each with its own level
  word), `RegionDetail` (level pill, total, delta, `RegionHistoryCard` "Last 28 days", "Type of
  load", "What built it" with a primary-opacity ramp), `Heatmap` (regions x days or weeks, cell
  level relative to the largest cell, every cell printed and named "<region>, <column>,
  estimated N AU", sticky region column in a horizontal scroller), `BiggestChanges`,
  `ExplainPanel`, `UnmappedList`, `Body3D` (the Simple body: the region silhouette,
  `lib/body3d/avatar3d.js`, `public/models/human-*.bin`), `AnatomyBody` + `Anatomy3D` (the
  Detailed body on /body, docs/DESIGN.md 16.13: 114 muscles and tendons, each coloured by its
  own estimate from `WeeklySummary.structures` over `structure_reference`; region and structure
  zoom-ins, rows, the detail card, the full list; `lib/body3d/anatomy3d.js`,
  `public/models/anatomy.bin` built from BodyParts3D, CC BY 4.0, credited where shown;
  `lib/load/structureEstimates.ts` for values and wording, `lib/load/structures.ts` generated),
  `ActivityPicker`, `StaleNotice`, `Sheet` (accessible bottom sheet shared by the panel, the
  picker and the soreness sheet), `NarrativeCard` (Phase 3, "Your week in words").
- `src/components/soreness/` (Phase 3; pain log of 2026-12-04) — `SorenessLogControl` (the "Log
  soreness or pain" button, the confirmation and the guidance box after a save), `SorenessSheet`
  (area, side, kind, severity 0-10, training answer, ticks, date, note, "Log it"; options from
  `GET /soreness/areas`), `GuidanceBox` / `GuidanceList` (the API's `guidance.message` and its
  `reason_details[].text` verbatim, per area and side), `SafetyNote` (a `GET /safety-info` note,
  verbatim), `SorenessList` (recent entries with delete).
- `src/components/you/` (Phase 3) — `YouScreen` (`/you`), `VocabularyList`, `WellnessTable`.
- `src/lib/phase3/` (Phase 3) — `types.ts` (named aliases into the generated schema for the
  Phase 3 endpoints: `VocabularyItem` = `VocabularyEntryOut`, `WellnessCheckin` = `WellnessOut`,
  `SorenessEntry` = `SorenessOut`, `SorenessCreateResponse`, `SorenessGuidance` = `Guidance`, `WeeklyReport` =
  `WeeklyReportResponse`, `ParsePath`, ...; nothing hand-written), `hooks.ts`
  (`useVocabulary`, `useWellness(range)`, `useSoreness(range)`, `useWeeklyReport(start)` on
  `useLoadRequest`, plus `useMutation` and the named mutations `useSaveCheckin`,
  `useLogSoreness`, `useDeleteSoreness`, `useRememberPhrase`, `useForgetPhrase`,
  `useRegenerateReport` (429 -> "You can regenerate again tomorrow."), `rememberPhrases`,
  `lastDaysRange`; a 401 redirects to /login), `copy.ts` (the four metrics, scale anchors,
  "vs your usual" and guidance-reason wording).
- `src/lib/load/` (Phase 2) — `levels.ts` (Low / Moderate / High / Very high relative to the
  largest region in the period, docs/DESIGN.md 1.4, with the `--load-*` tokens),
  `regionValues.ts` (`rankRegions` = the 16 regions with value, level, the engine's delta vs
  last week and vs the average of the last 4 weeks (totals only; a load-type filter has no
  deltas); `hasPreviousWeek`, `pickHighlights`, `biggestChanges`), `useViewMode.ts`,
  `weekLabel.ts` (`weekAsideLabel`, `regionHref`), `weekRedirect.ts`, `kb.ts` (`weightTier`
  primary / secondary for knowledge-base region weights, chip classes, the chips note),
  `hooks.ts` (`useWeeklyLoad(start)`, `useRegionHistory(start, { current })` = the four weekly
  summaries ending with the shown week, fetching the three older ones only while `start` is
  non-null, with `failed` and `retry()`,
  `useSessionLoad(id)`,
  `useKbActivities()`, `useRecompute()` on the typed endpoints `getWeeklyLoad`,
  `getSessionLoad`, `listKbActivities`, `recomputeLoad`; all return `{ data, loading, error,
  reload }` and a 401 redirects to /login; `BodyScreen` saves a picker choice with
  `patchActivity(id, position, { canonical_id })`), `format.ts` (`formatAu`, `formatFactor`,
  `describeChange`, `formatDeltaVsLastWeek` / `describeOverallChange` / `formatSignedPct`
  (nearest 5%, "about the same" under 5%, typographic minus, neutral colour),
  `describeUnmappedReason(reason_code, reason?)`, ...), `explain.ts` (builds "How was this
  calculated?" content: week stat with the week's sessions, region, session with the engine's
  formula), `week.ts` (Monday-of-week, `?start=` handling, day labels), `useWeekStart.ts`,
  `regions.ts` (the 17 body-region ids and load types). The DTOs are the generated schema
  (`src/lib/api/types.ts`: `WeeklySummary`, `SessionLoadExplanation`, ...), nothing is
  hand-written.
- `src/lib/api/` — `client.ts` (`apiFetch`, `ApiError`), `endpoints.ts` (one typed function per
  endpoint), `types.ts` (named aliases into the generated `schema.d.ts`).
- `src/lib/locale.ts` — every formatter (dates, weekdays, numbers) uses the **device locale**
  (`Intl` with `undefined`; docs/PROGRESS.md decision 2026-10-09). `setLocaleOverride` is the
  test seam: `vitest.setup.ts` pins `en-GB`, and Playwright pins the browser locale. Locale
  output that would be server-rendered is deferred until hydration (`src/lib/useHydrated.ts`,
  used by `useWeekStart`) so the server's markup never disagrees with the browser's.
- `src/lib/session/activityForm.ts` — the editable form model for a draft and the friendly
  version of the backend's cross-field rules (sets/reps together, weight needs sets+reps,
  count needs a unit, strength needs sets+reps or a duration) plus `activityDiff` for PATCHes.
- `src/lib/labels.ts` — enum labels keyed by the generated enum types; `src/lib/format.ts` —
  dates, durations, activity counts.
- `e2e/` — Playwright tests (all need the backend; the config starts it).

## Screen specs (Phase 1, restyled by the Zamor design)

> **2026-12-04:** on Today, Body and Trends the Simple / Detailed toggle is the first control
> under the title (`ScreenHead`, docs/DESIGN.md 16.18), above the week selector and the body.
> The medical-biomechanics review removed several displays described below: Biggest changes,
> the numbers in heat-map cells (each cell prints a level code instead), region percentage
> changes, the "Whole body (systemic)" stat, the dominant-side split, the Type of load card and
> the 28-day region chart (docs/DESIGN.md 16.19). Where the specs below disagree, DESIGN.md wins.
**Today** — h1 "Your body this week" with the date as an eyebrow, the Simple / Detailed toggle,
`BodyThisWeek` (see the Phase 2 specs below), then the h2 "What did you do today?" section
(`id="log"`), large textarea (label hidden, 16px text, 5 rows), mic
button (Web Speech API when available; hidden otherwise; interim results appended live) with a
one-line privacy hint whenever the mic is shown (the browser may send audio to its speech
provider; only the text in the box reaches AthleteOS, and only on Parse), date (defaults to
today, sent as `session_date`), "Parse" button, recent sessions below.
Keyboard-friendly. A successful parse switches the same route to Session Review; "Back to text"
returns with the text intact. `parser_unavailable` shows the server's message; a `failure`
parse shows "we couldn't structure that" and keeps the text. A `429 rate_limited` (the parse
limit, docs/API.md "Rate limits") shows the server's message as a neutral `role="status"` note
(not a red alert), keeps the text editable, and disables Parse and "Same as last time" until
`Retry-After` has passed (a timer turns them back on and removes the note; without the header
Parse stays on); the disabled button is described by "Your text is kept here. Parse turns back
on by itself...". A limit hit while answering a clarification shows the message on the review
and the draft stays saveable. There is no parse-free manual log path yet. Only
`parser_unavailable`, `rate_limited` and `validation_error` messages are shown verbatim; every
other error (including runtime errors) becomes the generic retry copy.
**Decode session** (the review) — h1 "Decode session", the athlete's text in a primary speech
bubble, a decorative "Activity -> Movements -> Body parts -> Load" breadcrumb (`aria-hidden`),
then the clarification question (if any) as tappable options: tapping one
appends `Clarification - <question> <answer>` to the text and re-parses (the new draft replaces
the old; the choice stays selected meanwhile); "Skip for now" hides it; the draft is saveable
without answering. Session header fields (sport, date, total duration, session RPE, surface,
notes). One card per activity: "Activity N" eyebrow, the name as the title with the quantities
on the right ("120 min · RPE 8 · 80 serves", "4 × 5 · 100 kg", `summarizeActivityForm`),
confidence badge (High ≥ 0.8, Medium ≥ 0.5, Low) + source badge, the assumptions in a lime
banner as "Tap to change" buttons (`fieldForAssumption` picks the field from the wording), and
an "Edit details" disclosure with every field: name_raw, mapped activity ("Matched to Tennis
side to side drill" with "Not this? Remove match", or "Not recognized"), type, duration, RPE,
intensity chips ("Very easy / Easy / Moderate / Hard / All out"), a "More" disclosure for sets,
reps, weight, count, side. The disclosure starts open when the parser flagged anything (an
assumption, confidence < 0.8, no match) and folded otherwise; a validation error opens it.
"Remove activity" (never below one; cards are keyed by a client-side id so the remaining cards
keep their own state); overall confidence + source badge ("Reported by you") at the top. A
clarification answer that would push the text past 4000 characters is not appended: a short
message says so and the draft stays saveable. "Add to my body load" posts
`SessionCreateRequest` (edited draft + the exact text that was parsed + `parse_run_id`) and
opens the session. Movement and body-part chips from the knowledge base arrive in step 2.
**History** — reverse-chronological list with date, sport, duration ("45 min" / "duration not
set"), activity count; "Show more" pages by offset until `total`. Empty state links to /today.
**Session detail** — read-only header, the **Estimated load** card (Phase 2, below), the
Session card with an "Edit session" toggle (session RPE 0-10 in 0.5 steps, total duration,
surface, notes; sport and date are not patchable) whose "Save session" sends one
`PATCH /sessions/{id}` with only the changed fields (explicit null when cleared), re-fetches the
session and its estimate and reports "Session saved. N corrections recorded."; "What you wrote"
disclosure; activity cards with an "Edit" toggle revealing the same fields as review; "Save
changes" sends one `PATCH /sessions/{id}/activities/{position}` per edited activity with only
the changed fields (explicit null when cleared), then re-fetches; "Corrections" lists scope
("Activity N" or "Session"), field (human label from `ACTIVITY_FIELD_LABELS` /
`SESSION_FIELD_LABELS` in `src/lib/labels.ts`, e.g. "Duration (min)" vs "Total duration (min)";
the API name is in `data-field`), before -> after, time; "Delete session" asks for
confirmation, then `DELETE` and back to History. 404 -> not-found state with a link to History.

No load numbers, units ("AU") or load/risk wording in History or the auth screens (AC1.11);
the e2e suite asserts this on each of them. Today, Decode session and the session detail show
estimates from Phase 2 / the Zamor design on and are checked with the Phase 2 wording rules
instead. The button that pages History is "Show more" for that reason.

## Screen specs (Phase 2, load intelligence; Zamor design, `docs/DESIGN.md` sections 3 to 6)
Trends and Body keep the shown week in `?start=YYYY-MM-DD` (previous / next week links, "Back to
this week"); the title row says "This week" or the shown range. Every screen has the Simple /
Detailed toggle (`ViewToggle` + `useViewMode`). Levels (Low / Moderate / High / Very high) are
relative to the athlete's other regions in the shown week (`src/lib/load/levels.ts`) and always
come with the word or the number, never colour alone; the legend says so. Comparisons are "vs
last week" (plus, from Phase 3, "your average of the last 4 weeks"), in the neutral text
colour ("+40% vs last week", "about the same as last week", "−5% vs last week"; nearest 5%),
from the engine's `RegionSummary.change_vs_previous_week_pct` (engine 0.2.4; no second weekly
request). Region rows, shapes and stat
cards open the region detail at `/body?start=<week>&region=<id>`. Without the parameter the URL is replaced with Monday of the current week **in the
device timezone** (`src/lib/load/useWeekStart.ts`, client-side only, so the page needs the
`Suspense` boundary that `useSearchParams` requires). Every load number is a `LoadStat`:
"Estimated <label>", the value with its unit (AU), a confidence badge (or "Confidence not
available"), and "How was this calculated?" which opens the `ExplainPanel` (AC2.4): what the
number means, the rule in plain words, the activities with the engine's factors, assumptions,
what was not included, knowledge-base and engine versions. Comparisons are relative descriptors
only ("About 40% above your previous week", nearest 5%, "about the same" under 5%); monotony is
the one unitless value (a ratio) and is blank when the daily spread is zero.

**Today, "Your body this week"** (`BodyThisWeek`, current week in the device timezone) —
`OverallLoadCard` (the lime pill "Above last week · +10%" / "About the same as last week" /
"Below last week · −10%" or "No previous week to compare with yet", the weekly total as a
`LoadStat` with confidence, source and "How was this calculated?", the completeness
indicator), the `BodyMap` coloured by level, `RegionStatCards` (**Most loaded**, **Next highest** = the
second region, **Least loaded** = the lowest non-zero region or "Rest"; each a link to the region
detail with "Estimated N AU", confidence dots and the region's own level word, so no card label
stands in for a level). Detailed adds the full `RegionList`. The
composer never waits for this data.

**Trends** (`/trends`, `/week` redirects here) — the Simple / Detailed toggle and a **Week / 4
weeks** `SegmentedControl` ("Period"), `OverallLoadCard`, the `Heatmap` ("Estimated exposure by
region": Week = the 16 regions sorted by weekly total x Mon–Sun from `RegionSummary.by_day`
(engine 0.2.3); 4 weeks = the same regions x the four weeks ending with the shown one from
`useRegionHistory`, a week that did not load shown as "–" / "not available" with a one-line
notice and "Try again"; cell levels relative to the largest cell in the grid, legend Rest / Low /
Mod / High / V. high + "Levels are relative to the largest cell in the grid."), `BiggestChanges`
("Biggest changes vs last week": up to three regions by absolute change, neutral "+N%" / "−N%",
each linking to the region detail), `StaleNotice` with "Recompute" when `stale_estimates > 0`.
Detailed adds the former Week screen: `WeekStrip` (seven columns, bar height plus the number as
text, "–" and "not logged" for empty days; tapping a day shows its detail or a "Log a session"
link), `WeekSessionsList` (each session with its AU estimate, confidence dots and source badge,
linking to the detail), `WeekSummary` without the total (comparisons, monotony and strain,
recent / 4-week rolling averages, by-sport list with AU and %).

**Body** (`/body`, title "Body load"; **superseded 2026-12-04, see "Engine 0.8.0 screens" below: the load-type filter is removed and the body paints the muscle view only**) — formerly `LoadTypeFilter` (All + the nine load types as 44px
chips; a chip shows `by_load_type[type]` on the map and in the list, with levels relative to
the filtered maximum), `BodyMap`: inline SVG, front and back silhouettes, 16 regions as rounded
shapes (symmetric regions are one id drawn twice), each a focusable `role="button"` with the
value, level word and confidence in its accessible name and the number drawn on the shape; the
fill is the region's level with a legend (AC2.5). "Whole body (systemic)" is a `LoadStat` under
the map, never a shape. Simple shows the `RegionStatCards`; Detailed shows "All 16 regions"
(`RegionList`: every mapped region largest first, 56px rows, a bar relative to the largest,
"Estimated N AU" with confidence dots, the delta vs last week or "no estimate last week").
Below both: `UnmappedList` (AC2.6: each unmatched activity with the reason in plain words, "Open
session", and "Help us understand this drill" which opens the searchable `ActivityPicker`, which
lists the athlete's primary sport first and hands back the knowledge-base item; `BodyScreen`
saves it through `PATCH /sessions/{id}/activities/{position}` with `{canonical_id}` and names
the activity as it appeared in the picker) and the stale notice.

**Region detail** (`/body?start=<week>&region=<id>`, a full screen in place of the list; the
URL is the source of truth so deep links and the back button work) — "Back to all regions",
"Detailed · <week range>", the region name as the h1, the `LevelPill` with "relative to your
other regions this week", the total as a `LoadStat` (confidence, the week's source, "How was
this calculated?" -> `ExplainPanel`), the delta vs last week, the **"Last 28 days"** card
(`RegionHistoryCard`: one bar per day over the four weeks ending with the shown one from
`RegionSummary.by_day`, the shown week in solid primary and earlier weeks lighter, a dashed line
at the mean of the days shown, caption "daily estimate (AU)", every bar named "<day>, estimated
N AU", the mean printed with the region's confidence; skeleton bars while a week loads, and if
a week fails the bars that loaded plus "N of the 4 weeks couldn't be fetched." with "Try
again"), the "Type of load" card (bars per load type with AU and %), the "What built it" card
(stacked bar in a primary-opacity ramp, since a share is not a level, + legend of
`top_contributors` with AU, % and session count). No AI tip.

The screens are wired to `GET /api/v1/load/weekly?start=` through `useWeeklyLoad` (one request
per shown week; the deltas are fields of the summary); the bottom navigation keeps `?start=` when switching between
Trends and Body (`navHref` in `BottomNav`). The weekly "How was this calculated?" also lists the week's sessions
(`sessions[]`: date, sport, load, confidence, "older rule set", "N not matched") with a link to
each `/sessions/{id}`. `StaleNotice` posts `/load/recompute` and reloads the week. The
unmapped list switches its plain-words reason on `reason_code` (`no_match`, `unknown_id`,
`missing_quantity`; the engine's text stays in the `title`).

**Session detail, "Estimated load" card** (`SessionLoadCard`, `GET /api/v1/load/sessions/{id}`
through `useSessionLoad`) — a `LoadStat` "Estimated session load" (duration x session RPE, AU,
confidence badge or "Confidence not available", `SourceBadge` from `estimate.source`), "How was
this calculated?" (every activity with the engine's factors or its unmapped reason, the rule in
plain words plus the engine's own `formula` text, assumptions, what was not included, KB and
engine versions), "Estimated exposure by region" for that session (top 5 regions with AU and a
value-weighted confidence, "Show all N regions"), a stale notice with Recompute, and a link to
the body map for that week. The detail screen re-fetches the estimate after every activity or
session PATCH. When the session has no duration or RPE the value reads "Not available" with a
hint to add them.

Tests: one seam only: `src/test/fixtureEndpoints.ts` mocks `@/lib/api/endpoints` with `vi.fn`s
that answer from `src/test/loadFixtures.ts` (a tennis week with `sessions[]` and `source`, a
stale variant, an empty week, a session explanation, the stored session behind it, the 26
knowledge-base activities; `redateWeek` moves the week to any start) and remember a picker
choice so the mapped activity leaves the unmapped list, as the real API does; a test queues a
failure with `vi.mocked(getWeeklyLoad).mockRejectedValueOnce(...)`. `src/lib/load/*.test.ts`
(formatting incl. explicit locales and `formatFactor`, week maths, explanation builders, hooks
against the fixture endpoints), `src/test/loadFixtures.test.ts` (fixture consistency incl.
contributor percentages summing to 100, `sessions[]` and sources), `src/components/load/*.test.tsx`
(every component; `TrendsScreen`/`BodyScreen` rendered on the mocked endpoints and checked
with axe-core via `vitest-axe`, `src/test/axe.ts`), `src/components/session/SessionDetailScreen.test.tsx`
(load card, explanation, session-level edit -> one PATCH with only the changed fields, errors,
401, axe), `src/components/layout/BottomNav.test.tsx` (five slots, `?start=` preservation,
axe), `src/components/today/BodyThisWeek.test.tsx` and `TodayScreen.test.tsx` (title, toggle,
`#log` focus), `src/components/ui/ViewToggle.test.tsx` / `ConfidenceDots.test.tsx`,
`src/lib/load/levels.test.ts` / `regionValues.test.ts` / `useViewMode.test.tsx` /
`weekLabel.test.ts` / `weekExtra.test.ts`, `src/components/load/RegionHistoryCard.test.tsx`
(28 bars, skeletons, a failed week), `Heatmap.test.tsx`, `src/components/session/KbChips.test.tsx`
(tiers, unmatched + picker, loading row), `src/components/ui/SegmentedControl.test.tsx`,
`src/proxy.test.ts` (incl. `/trends` and the landing root) and
`copy.test.tsx` (scans every Phase 2 source file, including `components/session`,
`lib/session`, `components/today`, `components/ui` and `components/layout`, and the rendered
Trends, Body (incl. a region detail), Today and session-detail screens for banned wording). E2E:
see "End-to-end tests" above (`load-flow.spec.ts`, `body-a11y.spec.ts`).

## Screen specs (Phase 3, athlete memory and self-report; docs/PROGRESS.md "Phase 3 — plan")

Built in T5a on fixtures, wired to the live API in T5b: `npm run gen:api` regenerated
`src/lib/api/schema.d.ts`, `src/lib/phase3/types.ts` is aliases into `components["schemas"]`,
`parseSession` returns the generated `ParseResponse` (with `path`), and the fixtures in
`src/test/phase3Fixtures.ts` type-check against the real contract (vocabulary sorted by phrase,
reports with `label`, a fallback citing the week's sessions, `unavailable` with `model: null`,
429 `regenerate_limit`). The endpoints in `src/lib/api/endpoints.ts` use the documented paths
(`/vocabulary`, `/wellness/{date}`, `/wellness?start&end`, `/soreness`, `/soreness?start&end`,
`/reports/weekly?start`, `/reports/weekly/regenerate?start`).

**Today, "How are you feeling today?"** (`CheckinCard`, above the composer) — four rows (Sleep
quality, Fatigue, Stress, Soreness), each a `RatingGroup` of 1-7 chips with the same plain
anchors ("1 = very low · 7 = very high"), an optional note (<= 500), "Save check-in"
(`PUT /wellness/{date}` for today in the device timezone). After saving the card collapses to
"Today's check-in: 5 · 3 · 2 · 4" with "Edit", and a status line "Saved. Sleep: about your usual
· Fatigue: above your usual · ..." built only from the API's `vs_usual` descriptors; when none
exists yet it says "Log a few more days to compare with your usual". A day already logged
starts collapsed (from `GET /wellness?start=today&end=today`). No good/bad words, no advice.

**Composer chips** (`ComposerChips`, above the textarea) — "Same as last time" sets the text to
`same as last time` and parses straight away (the backend replays the last saved session), then
the three most recent saved phrases (`GET /vocabulary`), each appending its words to the text.
On the Decode screen a line says how the draft was produced when `ParseResponse.path` is
`vocabulary` ("Matched from your saved phrases, no AI needed") or `repeat` ("Copied from your
last session"); nothing for `llm`.

**Decode session and session detail, "Remember this"** (`RememberPhraseToggle`) — when the
athlete maps an activity through the picker (or changes its match), a checkbox "Remember
“<name_raw>” as <activity name>" appears, on by default. The phrases are saved with
`POST /vocabulary` **after** the session is saved (Decode) or after the activity PATCHes
(detail); a failure never undoes the save: Decode stays on the screen with "Session saved, but
the phrase … couldn't be saved for next time." and an "Open session" button (so the session is
never saved twice), the detail appends the same sentence to its saved notice. The detail's
activity cards now show the knowledge-base chips too, and the picker on an unmatched activity
opens its edit form with the pick applied. `SessionReview.onSave` resolves to the saved
session; `onSaved(id)` navigates. The Body screen's unmapped picker offers the same option
before the choice ("Remember “<name_raw>” as the activity I pick", on by default): the phrase is
saved after the `canonical_id` PATCH, and the notice says "Saved to your phrases, so next time
it's matched straight away." or "The phrase couldn't be saved for next time." (the match stays).

**Body, log mode** (**superseded 2026-12-04, see "Engine 0.8.0 screens" below: the button opens the sheet directly, with an area list**) (`SorenessLogControl` + `SorenessSheet` under the map) — "Log soreness or
pain" switches the map into log mode (a hint says to tap a region; "Cancel" leaves it); a tap
opens the sheet for that region: kind (Soreness / Pain), severity 0-10 chips ("0 = none · 10 =
very intense"), date (today, never later), optional note, "Log it" (`POST /soreness`). After
saving, "Logged pain 8 of 10 for Quadriceps." and, when the response's `guidance_today.show`
is true (`SorenessCreateResponse`: the region as of today, so a back-filled entry that makes the
guidance apply now shows it at once; `guidance`, as of the entry's date, is the fallback),
the `GuidanceBox`: the API's `guidance.message` **verbatim** (never written in the UI), in a
primary-soft box with `role="status"` (never red), plus "Shown because of severe pain" / "pain
on 3 or more consecutive days" from `guidance.reasons`. Regions with active guidance
(`guidance_by_region` of the last 14 days ending today) carry a small "!" marker on the map
(`role="img"`, "guidance available", also appended to the region's accessible name). The
"Soreness and pain" list (last 14 days: date · region · kind · severity · note) with per-entry
delete sits below the unmatched activities.

**You** (`/you`, `YouScreen`; the header's athlete name links here) — "Saved phrases" (phrase ->
activity name, delete; empty state "When you correct how a drill is matched, you can save the
phrase here."), "Wellness" (the last 14 days as a compact table of the four values, newest
first, with the 28-day means as the last row and per-day delete), "Soreness and pain" (the last
14 days with delete), "Log out". A privacy line says the entries are the athlete's own. No
weight or body-composition fields.

**Trends (Detailed), "Your week in words"** (`NarrativeCard`, above "Day by day") — the label
(the response's `label`, "Written by AI from your logged sessions and check-ins"), the API's paragraphs, and per paragraph citation
chips "Mon 5 Oct · Tennis" linking to `/sessions/{id}` (names resolved against the week's
`sessions[]`; an unknown id reads "Session"). `status: fallback` renders the API's text (the
backend's `SAFE_FALLBACK`) in a muted box with "The numbers above are still yours.";
`unavailable` renders "Not available right now."; "Regenerate" posts
`/reports/weekly/regenerate` and a 429 reads "You can regenerate again tomorrow." (button
disabled). "Written <date, time>" shows `generated_at`. `stale: true` (the stored narrative,
served once the day's automatic rewrites are spent) adds a muted line "This summary is from
earlier today and may not include your latest changes." (no alarm; the numbers above are current).

**"vs your average of the last 4 weeks"** (engine 0.2.4; one baseline wording everywhere,
docs/PROGRESS.md Decisions 2026-10-10) — region rows, the region detail and the Overall load
card add a neutral line from `change_vs_4_week_average_pct` through the shared nearest-5
formatter (`formatDeltaVs4WeekAverage`: "about 20% above your average of the last 4 weeks",
"about the same as your average of the last 4 weeks"); null leaves the line out, and a
load-type filter never shows it. The "vs last week" delta is the API's per-region
`change_vs_previous_week_pct`; "no estimate last week" appears when the previous week was
logged (`hasPreviousWeek`: the week-level change or any region's change is set) but the region
had none. The only previous-week request left is the "Last 28 days" / 4-weeks history.

Phase 3 tests (same single seam): `src/test/phase3Fixtures.ts` (three saved phrases, ten
check-ins in the 14 days before `FIXTURE_TODAY` = 2026-10-10 with the 28-day means computed by
the same rule as the backend, soreness entries including severe shoulder pain and three
consecutive knee-pain days, an ok narrative citing the fixture week's sessions, a fallback report
carrying the backend's `SAFE_FALLBACK`, an unavailable report) served by `fixtureEndpoints.ts`
with real state: upserts and deletes show up in later GETs, `POST /soreness` computes the
guidance with the backend's 7-day rule, regeneration is limited to three a day (429), and
`resetFixtureState()` reseeds everything. Tests that depend on "today" pin the clock with
`vi.useFakeTimers({ toFake: ["Date"] })` + `vi.setSystemTime`. Specs:
`src/test/phase3Fixtures.test.ts`, `src/lib/phase3/{hooks,copy}.test.ts(x)`,
`src/components/today/{CheckinCard,ComposerChips}.test.tsx` (+ `TodayScreen.test.tsx`),
`src/components/load/BodyScreen.soreness.test.tsx` (log mode, verbatim guidance as a status,
markers, delete, axe), `src/components/soreness/GuidanceBox.test.tsx`,
`src/components/session/{SessionReview,SessionDetailScreen}.remember.test.tsx`,
`src/components/load/NarrativeCard.test.tsx` (+ `TrendsScreen.test.tsx`),
`src/components/you/YouScreen.test.tsx`, `src/components/layout/AppHeader.test.tsx`, the 4-week
cases in `format.test.ts` / `regionValues.test.ts` / `RegionViews.test.tsx` /
`OverallLoadCard.test.tsx`, `proxy.test.ts` (`/you`), and `copy.test.tsx`, whose banned-wording
scan now also covers `components/soreness`, `components/you`, `lib/phase3` and the rendered
check-in, log mode with the guidance, the profile and the narrative (ok and fallback, the latter
with only the exact `SAFE_FALLBACK` string exempted), with `lose weight` and `calorie` added to
the pattern. The Body picker's "Remember this" is covered in `BodyScreen.test.tsx`.

## Screen specs (Phase 5, sharing; docs/DESIGN.md section 12)

Routes (all behind the auth proxy): `/you/sharing` (`SharingScreen`: grants with edit, review and
stop; "Share with someone"; for a minor the guardian link), `/you/sharing/history`
(`AccessHistoryScreen`), `/guardian` (`GuardianScreen`), `/shared` (`SharedAthletesScreen`) and
`/shared/[athleteId]` (`SharedAthleteScreen`, one granted category at a time, read-only). Copy
lives in `src/lib/sharing/copy.ts`, form rules in `src/lib/sharing/grantForm.ts`, hooks in
`src/lib/sharing/hooks.ts` (a shared read's 404 becomes `{ notShared: true }`).
`SharingSummaryProvider` (in the app layout) loads `GET /sharing/summary` and re-reads it on
navigation; `SharedWithIndicator` shows "Shared with N people" in the header and on You when N > 0.
Unit tests: `src/components/sharing/*.test.tsx`, `src/lib/sharing/*.test.ts`,
`src/lib/api/sharingEndpoints.test.ts`; the fixture API (`src/test/fixtureEndpoints.ts` with
`src/test/sharingFixtures.ts`, `setFixtureMinor`) is stateful for all of them. The banned-wording
pattern adds "must share", "required to share", "have/need to share", and the copy scan covers
`components/sharing`, `lib/sharing` and the new routes.

## Screen specs (Phase 5 T4b, planning; docs/DESIGN.md section 13)

Routes (behind the auth proxy): `/plans` (`PlansScreen`: proposals to the athlete with Accept
(review first), Accept as planned and Decline; own plans and answered proposals; "Plan a
session"; linked from Today by `PlansLink`), `/coach` (`CoachScreen`: group proposals with
per-athlete answers, withdraw, planned vs logged where the athlete shares Load) and
`/coach/digest?start=` (`DigestScreen`, the weekly overview). Session detail adds
`SessionPlanComparison` (planned vs logged for a session accepted from a plan; found through
`GET /planning/plans` within 45 days of the session date). `/guardian` adds
`GuardianProposals` per actively linked minor. Plans are built and adjusted with the Decode
review in its `variant` mode (`SessionReview`: `plan` hides date and notes, `accept` keeps them;
both hide clarification, "Remember this", matches and conditions). Copy:
`src/lib/planning/copy.ts`; summaries: `src/lib/planning/summary.ts`; hooks:
`src/lib/planning/hooks.ts`. Unit tests: `src/components/planning/*.test.tsx`,
`src/lib/planning/copy.test.ts`, `src/components/sharing/SharingPhase5b.test.tsx` (family role,
weekly overview option, redeem 429/limit, ended at 18, guardian proposals); fixtures in
`src/test/planningFixtures.ts`, served statefully by `src/test/fixtureEndpoints.ts`.

## Screen specs (Phase 6, wearables, recovery, patterns, Ask Zamor; docs/PROGRESS.md "Phase 6 — plan")

Routes (behind the auth proxy): `/you/connections` (`ConnectDataScreen`: Apple Health how-to,
the two privacy lines, file picker, XHR upload with progress and cancel (`apiUpload` in
`src/lib/api/client.ts`), result counts in plain words, 413/415/422/429 errors, the Health
Connect note, deleting imported heart rate and sleep values), `/you/connections/workouts`
(`WorkoutsReviewScreen` + `WorkoutCard`: tabs To review / Linked / Added / Ignored; Link to the
engine's suggested session with "Use the watch's duration" off by default, or to a session the
athlete picks (`SessionPicker`: their sessions from the day before to the day after the
workout's local date, already-linked ones left out, `src/lib/integrations/candidates.ts` asks
`GET /sessions?from=<day-1>&to=<day+1>&limit=100` once and drops `wearable_linked` sessions), Add as session with a
required 0-10 RPE, Ignore, Unlink, Move back to review, Delete), `/recovery` (`RecoveryScreen`:
neutral cards with the 7-day average ("7-day average · from 6 nights", or "Not enough nights
this week"), the latest value, the engine's sentence verbatim, "The range most of your last 28
days fell in" or "Not enough data yet", Measured + source app + "From N nights" + "Less precise;
trend only" when the API says so (docs/DESIGN.md 16.20), an `aria-hidden` sparkline with a text list of values),
`/insights` (`InsightsScreen`: the four associations with sentence, n, caveat, source and
confidence, or "Not enough data yet (n of min_n ...)") and `/ask` (`AskScreen`: opt-in with the
disclosure and the under-18 line, `role="switch"`; question box with a 300-character counter and
autocomplete off; answers with source chips linking to `/sessions/<ref>` or
`/trends?start=<week>`; redirects and fallbacks verbatim, the crisis and wellbeing texts in a calm prominent
card without chips, helpline numbers in redirect texts as tel:/sms: links (`HelplineText`, the
text itself unchanged); 409/429/503; questions live only in component state). Entry points: Today
(`WorkoutsToReviewLink` while workouts wait, `AskZamorLink`), Trends (`MoreFromYourData`), You
("Connected data"). Copy: `src/lib/{integrations,recovery,insights,ask}/copy.ts`; hooks:
`src/lib/integrations/hooks.ts`. The upload goes through its own streaming route handler (see
"Large upload" above), not the rewrite. Unit tests:
`src/components/{integrations,recovery,insights,ask}/*.test.tsx`,
`src/lib/integrations/copy.test.ts`, `src/lib/api/phase6Endpoints.test.ts`,
`src/test/phase6Fixtures.test.ts` (fixture texts equal the backend's fixed texts); stateful
fixtures in `src/test/phase6Endpoints.ts` (re-exported by `fixtureEndpoints.ts`). The wording
guards exempt exactly one more API string, the health redirect (`HEALTH_REDIRECT_TEXT`,
`withoutApprovedApiText`). E2E: `e2e/phase6.spec.ts` (imports `e2e/fixtures/apple_health/export.xml`,
a copy of the backend fixture).

## Engine 0.8.0 screens (2026-12-04; docs/DESIGN.md 16.20)

Supersedes the parts of the Phase 2 and Phase 3 specs above that mention the load-type filter,
log mode on the map, per-structure values and "the reasons in plain words".

- **Muscle view** (`lib/load/muscleView.ts`): `muscleWeek(week)` presents
  `WeeklySummary.muscle_view` (muscular estimate only, own reference) in the shape the figure,
  lists and heat map already read. Body, Today (`BodyThisWeek`), the Trends heat map, the shared
  load view and `SessionLoadCard` (`sessionMuscles`) use it; none reads the all-types `regions`
  for drawing or ranking. `LoadTypeFilter` is deleted.
- **Detailed 3D body** (`AnatomyBody`, `lib/load/structureEstimates.ts`): muscles are shaded by
  their group (`rankStructures(groups, source)`); tendons, fascia and ligaments are never shaded;
  no number per structure.
- **Sites** (`lib/load/sites.ts`, `components/load/SitesList.tsx`): "Joints, tendons and bone",
  count facts with basis and last week, no level or colour. Detailed on Body.
- **Week in counts** (`lib/load/weekBreakdown.ts`, `components/load/WeekBreakdown.tsx`): hard
  days, rest days, by session type, strength per lift. Detailed on Today and Trends.
- **Sides** (`lib/tennis/sides.ts`): the left/right sentence from playing hand and backhand.
- **Under 18:** Body Detailed keeps the drawn figure (no `AnatomyBody`).
- **Pain log** (`components/soreness/`): see the folder entry above. `SorenessIn` carries
  `area`, `side`, `participation`, `flags`; guidance is `guidance_by_area`.
- **Check-in:** "Hours slept" in `CheckinCard`; the API's `comparison` labels and `sleep`
  summary; `WellnessTable` "Slept" column.
- **Illness notes** (`components/recovery/IllnessNotes.tsx`, `IllnessSheet.tsx`,
  `IllnessGuidance.tsx`, `lib/recovery/illnessCopy.ts`, `illnessHooks.ts`) with marks on the
  Recovery timelines (`Sparkline` `marks`).
- **Records** (`components/records/HealthProblemsSection.tsx`, `MeasurementsSection.tsx`,
  `lib/records/healthCopy.ts`, `healthForms.ts`, `healthHooks.ts`): for every athlete, minors
  included.
- **Session, match, profile fields** (migration 0030): `lib/session/context.ts` (copy and
  helpers), `components/session/SessionContext.tsx` (heat tag, hours since the previous session,
  heart rate as % of the entered maximum), `DifferentialEffort.tsx` (three own ratings), start
  time and distance in `SessionFields` / `ActivityFields`; match format, games played and
  singles or doubles in `MatchFields`; `components/tennis/BackhandSetting.tsx` and
  `components/you/MaxHeartRateSetting.tsx` on You.
- **Science page:** sections `#joints-tendons-bone` and `#pain-log` added; `#muscles-tendons`
  rewritten for group shading.
- **Fixtures:** `src/test/loadFixtures.ts` (`muscleViewOf`, `BY_SESSION_TYPE_FIXTURE`,
  `STRENGTH_FIXTURE`, `SITES_FIXTURE`), `phase3Fixtures.ts` (the backend's pain-log and
  comparison rules mirrored), `illnessFixtures.ts` / `illnessEndpoints.ts`,
  `healthRecordsEndpoints.ts`.

## Multi-sport (Phase 7; docs/ROADMAP.md Phase 7, docs/API.md "Sport capabilities")

Signup (`SignupForm`) and `/you` (`SportsSetting`) share `SportPicker`
(`src/components/sport/`): the main sport is a required native `<select>` with no default, the
other sports are native checkboxes styled as chips (up to 5, the main sport's chip disabled,
`validateSports` in `src/lib/sport/sportsForm.ts` mirrors the API rules). A `422 sports_conflict`
is rendered as the plain sentence on the other-sports list (`SPORTS_CONFLICT_MESSAGE`), never
twice. Saving on `/you` sends `PATCH /auth/profile` and refreshes `GET /auth/me`.

Gating: `AthleteProvider` exposes `useAthleteCapabilities()` (the API's
`athlete.capabilities`; `NO_CAPABILITIES` while the profile loads so nothing tennis flashes in,
`ALL_CAPABILITIES` outside the provider so component tests keep the pre-Phase 7 behaviour) and
`useAthleteSports()`. Nothing in the frontend reads `primary_sport === "tennis"`. The gates:
`tournaments` -> the History tab (`HistoryScreen`); `matches` -> the matches editor and card for
tennis sessions (`SessionReview`, `SessionDetailScreen`) and the "Matches" opt-in when sharing
(`SharingParts.everydayCategoriesFor`); `equipment` -> `EquipmentSection` on /you; `asymmetry`
-> `HandednessSetting` on /you and the "set your dominant hand" prompts (`RegionDetail`,
`SessionLoadCard`; a split the API did send always shows); `surface` -> the surface picker and
row (`SessionFields`, `SessionDetailScreen`; a stored surface always shows); `serve_counts` ->
the serves card on Trends, the "serves" hints (`ActivityPicker`, `ActivityFields`) and the Plans
title example (`planTitleHint`, `invalidPlanMessage`); `matches`/`tournaments`/`equipment` ->
whether the Your data export and deletion lists name them (`loggedDataLine`). Saved tennis data
(a match, a surface, a side split) is always shown as data whatever the flags, because the API
keeps it (docs/API.md). Today's composer placeholder and the "couldn't read that" example come from
`src/lib/sport/examples.ts` (two or three lines per sport, main sport first, round robin;
`strength` fallback without a profile). Landing copy (`src/components/landing/copy.ts`) says
"every sport, tennis first" with a sports line under the hero. Tests:
`src/components/layout/capabilities.test.tsx` (every gate for a swimmer, a runner who also plays
tennis, and a tennis player), `src/components/sport/SportPicker.test.tsx`,
`src/components/you/SportsSetting.test.tsx`, `src/lib/sport/sport.test.ts`,
`src/components/sharing/SharingParts.test.tsx`; e2e `e2e/multi-sport.spec.ts`.

## Content-Security-Policy (hardening H4)

`src/proxy.ts` sets the page policy, with a fresh 128-bit nonce per request, on the response
and on the request header Next renders with (Next reads the `'nonce-…'` from it and stamps its
bootstrap, flight-data and chunk scripts):

```
default-src 'self'; script-src 'self' 'nonce-<n>' 'strict-dynamic'; style-src 'self' 'nonce-<n>';
style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self';
manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self';
frame-ancestors 'none'
```

- No `'unsafe-inline'` for scripts or `<style>` elements. Inline style *attributes* stay allowed
  (`style-src-attr`): data-driven bar widths and heights use `style={...}`, nonces cannot cover
  attributes, and an attribute cannot run script. Do not add inline `<style>` elements; put the
  rules in `src/app/globals.css` (the body map's rules live there for this reason).
- `next dev` only: `'unsafe-eval'` in `script-src` (React's dev error stacks) and
  `style-src 'self' 'unsafe-inline'` (the devtools overlay injects un-nonced styles).
- Nonces need per-request rendering, so the root layout calls `connection()` and every page,
  the landing page included, is dynamic (`ƒ` in the build output). Hash-based CSP cannot cover
  Next's streamed inline flight data, and experimental SRI only covers external files. The
  landing page is small and calls no API on the server, so rendering it per request is cheap.
- The proxy matcher covers every page and unknown path (their 404 page needs the nonce too), and
  prefetches (auth gating applies to them); it skips `/api`, `/_next/static`, `/_next/image` and
  file-like paths (`/icon.svg`, `/manifest.webmanifest`, ...).
- `e2e/csp.spec.ts` walks landing, signup, Today, log and parse, history, Trends, Body, You,
  Sharing and Ask Zamor and fails on any `securitypolicyviolation`, CSP console message, page
  error or failed page/router request. It runs against `next dev`; to check the production
  policy, run it against `next start` (or the standalone server) with `E2E_WEB_PORT`, or against
  the production smoke stack (Caddy, TLS, the standalone server, Postgres) with `E2E_BASE_URL`:

  ```bash
  KEEP=1 make prod-smoke     # from the repo root; leaves the stack up and prints its `down -v` command
  E2E_BASE_URL=https://localhost:18443 npx playwright test e2e/csp.spec.ts   # inside frontend/
  # then run the `... down -v` command prod-smoke printed
  ```

  With `E2E_BASE_URL` set, `playwright.config.ts` uses it as `baseURL`, starts no servers and
  (only then) sets `ignoreHTTPSErrors: true` for the stack's self-signed certificate.
- Caddy must not set its own `Content-Security-Policy` on pages: two policies are both enforced,
  so a second header would undo the nonce. See `docs/DEPLOYMENT.md`, "Security headers".

Segment prefetches across an auth redirect (H5): a segment prefetch names a segment of the URL
it was made for (e.g. `/(auth)/login/__PAGE__`); redirected to `/today`, it asked `/today` for a
segment it does not have and got a 404. That happened after signup, when the router reused the
`/login` route tree it had prefetched while signed out. The proxy now answers a segment prefetch
that it would redirect with an empty `204` (the router treats it as a prefetch miss; the real
navigation is still redirected). With every page dynamic, Next no longer makes per-segment
prefetches for these routes, so the 204 is a guard for any page that becomes static again.

## UX rules
Mobile-first (375px), tap targets ≥ 44px, no medical language, never color-only meaning,
loading and error states for every request, optimistic UI only where safe.
