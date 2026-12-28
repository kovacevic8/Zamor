# Zamor launch checklist (manual steps for the owner)

Everything here needs a person: an account, a key, a signature, a review or a decision. The code
side is done. Work top to bottom; each group lists what to do, why, and where the details are.
Tick items as you go. When a step says "record", add a dated line to `docs/PROGRESS.md`.

## 1. Accounts and keys you need to create

- [ ] **Server and domain.** A Linux host with Docker, a domain name, and DNS `A`/`AAAA` records
      pointing at it. Caddy gets the HTTPS certificate automatically.
      Details: `docs/DEPLOYMENT.md` "Prerequisites".
- [ ] **Anthropic API key** for parsing, the weekly narrative and Ask Zamor (a workspace-scoped
      production key, separate from your development key). Review Anthropic's data-processing
      terms with counsel (group 3).
- [ ] **Email sending account** (any SMTP provider, for example Postmark, Amazon SES, Mailgun or
      Resend). Verify your sending domain (SPF, DKIM, DMARC records) so emails don't land in spam.
      Settings: `EMAIL_BACKEND=smtp`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`,
      `SMTP_STARTTLS` or `SMTP_SSL`, `EMAIL_FROM`, `EMAIL_REPLY_TO`.
- [ ] **WHOOP developer app** (needs a WHOOP account) in the WHOOP Developer Dashboard: redirect URI
      `https://<your domain>/api/v1/connections/whoop/callback`, webhook URL
      `https://<your domain>/api/v1/webhooks/whoop`. Put the client id and secret in
      `.env.production`. Details: `docs/INTEGRATIONS.md` section 3 and `docs/DEPLOYMENT.md`.
- [ ] **Garmin Connect Developer Program** application (business approval; commercial use needs a
      licence fee). Optional for launch: without credentials the Garmin card shows "Not available
      yet". Details: `docs/INTEGRATIONS.md` section 12.
- [ ] **Off-host backup storage** (an S3-compatible bucket or similar) with a 13-day expiry rule, and
      an `age` key pair for encrypting backups (keep the private key offline).
      Details: `docs/DEPLOYMENT.md` "Backups".

## 2. Configure and deploy

- [ ] Copy `deploy/env.production.example` to `.env.production` on the server and fill every value.
      Generate secrets with `openssl rand` as the comments say. **No `REPLACE_ME` may remain**, and
      `RATE_LIMIT_PEPPER`, `JWT_SECRET` and `PROVIDER_TOKEN_KEY` must all be different. The app
      refuses to start with unsafe values and names the setting (never the value).
- [ ] Website photos (`frontend/public/img/vital/`, from the VITAL design handoff): confirm each
      original on Pixabay (the copies came via a GitHub redistribution), and that no identifiable
      person is used in a way that implies endorsement. Have counsel review the footer wording
      ("Not medical advice") with the FDA/MDR positioning item.
- [ ] Keep `CLINICAL_NOTES_ENABLED=false` in `.env.production` until counsel has reviewed clinical
      records handling (GDPR Art. 9 basis, HIPAA/FTC HBNR applicability, retention) and a security
      review has passed. Restriction summaries work without it. Details: `docs/ROADMAP.md` Phase 7b.
- [ ] Keep `AI_ESTIMATE_POLICY=off` in `.env.production` until all three hold: the repeatability
      run passes, the published-order check passes, and counsel approves the new privacy line.
      This applies to `unmatched` and to `always`. For `always` (the estimator on every logged
      activity) also decide whether to wait for the expert panel, and check the expected cost
      against `ESTIMATOR_DAILY_CALL_CAP`.
      Also decide retention of `ai_activity_profiles.request` (the activity name as written
      outlives its session until account deletion). Details: `docs/DEPLOYMENT.md` "AI load
      estimator" and `docs/decisions/0003-ai-load-estimator.md`.
- [ ] Keep `SIGNUPS_OPEN=false` in `.env.production` (owner decision 2026-12-27) until the
      counsel items of group 3 and the safeguarding review of group 4 are recorded in
      `docs/PROGRESS.md`. While false the website, the waitlist and login work; the signup page
      shows a notice with the early-access link. To open: set it to `true` and restart `backend`.
- [ ] Set `PUBLIC_BASE_URL=https://<your domain>` and the Caddy site address to your domain with
      `HSTS=on`.
- [ ] Set `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL` (shown on the landing page and legal pages) and,
      if you want it shown, `NEXT_PUBLIC_INSTAGRAM_HANDLE`.
- [ ] Put the final legal texts in `legal/privacy.md` and `legal/terms.md` (group 3). Production
      refuses to start while either still contains the template marker or is empty.
- [ ] Run the local smoke test once before the first deploy: `make prod-smoke`
      (if you use `KEEP=1`, delete the `zamor-smoke.*` folder in your temp directory afterwards).
- [ ] First deploy: `docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build`.
      The `migrate` service runs the database migrations before the API starts; the `jobs` service
      runs the daily retention job (keep exactly one). Details: `docs/DEPLOYMENT.md` "Build and first deploy".
- [ ] Send each email (verification, password reset, email change to both addresses, password
      changed, invitation) to real inboxes (Gmail, Outlook, iCloud) and check it renders and does not
      land in spam.
- [ ] Check the live site: sign up with a real address, receive and confirm the verification
      email, reset your password, log a session, export your data, delete the test account.
- [ ] Keep access logs **off** at Caddy and uvicorn (the defaults). If you ever turn them on,
      redact `/api/v1/webhooks/garmin/*` and rotate `GARMIN_WEBHOOK_PATH_SECRET`.
- [ ] Do not put a CDN or another proxy in front of Caddy without revisiting the client-IP rule
      (`docs/DEPLOYMENT.md`), or rate limits will treat everyone as one visitor.

## 3. Legal and counsel (before any real user signs up)

Full drafts are in `legal/privacy.md` and `legal/terms.md` (written 2026-12-27 for: the owner as
a private person in Belgium, domain zamor.ai, Hetzner, Resend, Anthropic; WHOOP, Garmin,
clinical notes and the AI estimator off; Apple Health file imports on). They are drafts, not legal advice, and still carry the
template marker: fill in `[YOUR FULL NAME]`, `[POSTAL ADDRESS]` and `[DATE]`, read them, then
delete the marker line. Counsel should cover:

- [ ] **Privacy notice**: what is collected; that structured summaries (no notes, no names) are
      sent to the AI provider for the weekly narrative and, with opt-in, Ask Zamor; Apple Health
      imports; WHOOP and Garmin (their scores reach the server and are discarded); sharing with
      coaches, S&C, physios, family and guardians; pseudonymised rate-limit records (up to about
      48 hours); backups (deleted data gone within 14 days); the 35-day deletion log; how to export
      and delete; contact address.
- [ ] **Terms of use**, including that Zamor gives estimates, not medical advice.
- [ ] **Minors (13 to 17)**: the under-13 refusal and the self-declared age, guardian controls
      (in-app guardian verification with a 48-hour cooling-off), whether minors may use Ask Zamor,
      imports and WHOOP/Garmin with only an advisory "check with a parent or guardian" line, and
      parents' access rights by country (COPPA, GDPR/UK GDPR age of digital consent, US state laws
      such as Texas SB 2420, Utah, Washington MHMDA).
- [ ] **Health data**: GDPR Article 9 lawful basis and explicit-consent wording for wellness,
      soreness, recovery and wearable data; a DPIA before launching in the UK/EU; HIPAA/FERPA only
      if a clinic or university becomes a customer; FDA general-wellness positioning.
- [ ] **Providers' terms**: Anthropic (data processing, retention, zero-retention option), WHOOP and
      Garmin (allowed uses, attribution, deletion on disconnect), your email provider.
- [ ] Single "I agree" checkbox for 13 to 17 year olds: decide whether minors need a guardian step
      or different wording.
- [ ] Retention choices to confirm: `access_log` kept while the account exists, waitlist rows 180
      days, Ask Zamor audit rows (no question text).

## 4. Expert reviews

- [ ] **Sport scientist**: the knowledge-base weights and tennis entries, surface multipliers,
      dominant-side shares, serve counts, recovery confidences, the source-selection rule, the
      association thresholds and wording, and the reconciliation rules. Everything is listed in
      `docs/LOAD_MODEL.md` (sections marked "expert default") and
      `docs/research/phase4-tennis-loading.md`. Record the outcome; Phase 4 is marked complete
      only after this.
- [ ] **Safeguarding lead** (named person): that an adult invited by a minor sees the minor's display
      name before the guardian approves, and that the guardian approves after the adult accepts;
      the no-messaging policy; the parent-who-is-coach rule; the
      Ask Zamor crisis and wellbeing phrase lists and texts; abuse-specific helplines (for example
      Childline UK 0800 1111, Childhelp US 1-800-422-4453) and helplines for each launch country;
      what to do when a minor's disclosure involves their guardian; display-name filtering;
      quiet hours if notifications are ever added. Plan a periodic review of crisis-classifier
      misses using the eval set.

## 5. Integrations go-live

- [ ] **WHOOP**: with your app registered, connect a real account; check the 30-day backfill, that a
      new workout arrives by webhook, Sync now, and disconnect (with and without deleting data).
      Confirm WHOOP's consent screen matches Zamor's "keeps / doesn't keep" wording. Submit for
      WHOOP's app review before opening it to more than test users.
- [ ] **Garmin** (if approved): check the OAuth endpoints and every field name against Garmin's
      specification (list in `docs/INTEGRATIONS.md` 12.8), then test push or ping with the
      evaluation environment.
- [ ] **Health Connect / direct Apple Health**: needs a native companion app (for example a Capacitor
      shell) and app-store review; not built. Until then Apple Health works through the export
      file and Health Connect is unavailable.

## 6. Operations

- [ ] Install `deploy/backup.sh` in root's crontab on the server (the documented cron line), with
      `AGE_RECIPIENT` and `RCLONE_REMOTE` set. The script has only been linted, never run against
      a real server: run it once by hand and check the encrypted file appears off-host.
- [ ] Do a **restore test** on a separate machine using the "Restore" runbook in
      `docs/DEPLOYMENT.md` (including `make reapply-deletions`). Record the date.
- [ ] Set up uptime monitoring on `https://<your domain>/api/v1/health` and alerts on the server
      (disk, memory, the `jobs` container restarting).
- [ ] Write down in your ops notes: rotating `RATE_LIMIT_PEPPER` orphans invitations still waiting
      for someone to sign up, and resets rate-limit counters.
- [ ] Support requests: send exported files to the requester securely (for example an encrypted
      download link) and delete your copy afterwards. Use the operator CLI (`make account-export`, `make account-delete
      CONFIRM=yes`, `make account-resend`, `make account-status`) for data requests by email.
- [ ] Watch costs and limits for a week: parsing (60 per hour, 300 per 24 hours per athlete), the
      weekly narrative (20 model calls per day) and Ask Zamor (20 questions per day). Change the
      settings if they bite real users.
- [ ] Clean up local leftovers: delete any `zamor-smoke.*` folders in your temp directory (two exist
      from development runs).

## 7. Launch content

- [ ] Instagram: pick the handle, set `NEXT_PUBLIC_INSTAGRAM_HANDLE`, and use
      `https://<your domain>/?src=instagram` as the bio link. The campaign kit was delivered in
      chat on 2026-10-09.
- [ ] Waitlist: send beta invites, then let the daily job remove waitlist rows after 180 days (or
      lower `WAITLIST_RETENTION_DAYS`). Decide whether to confirm waitlist addresses before the first
      beta email (the waitlist accepts any address today).
- [ ] App store presence is not needed for the web app (it installs as a PWA from the browser).

## 8. After launch

- [ ] Re-run the live parser and Ask Zamor evals (`make eval-parser`, `make eval-coach`) whenever a
      prompt or model changes, and keep the gates at their thresholds.
- [ ] Review a sample of real weekly narratives and Ask Zamor answers each month.
- [ ] Keep the pre-launch human reviews on record in `docs/PROGRESS.md`.
