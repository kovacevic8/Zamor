import { defineConfig } from "@playwright/test";

/**
 * End-to-end tests on a 375x812 mobile viewport (the design baseline, frontend/README.md).
 *
 * Two servers are started: the FastAPI backend with SQLite + the deterministic stub parser
 * (no network, no API key; `rm -f e2e.db` gives every run a clean database) and `next dev`,
 * which proxies `/api/*` to the backend so the auth cookie is first-party.
 * `reuseExistingServer` lets a developer keep `make dev`-style servers running locally.
 */
/**
 * Ports are overridable (`E2E_API_PORT`, `E2E_WEB_PORT`) so a run can live next to another
 * backend or dev server on the defaults; `next dev` then proxies `/api/*` to `API_URL`.
 */
const API_PORT = process.env.E2E_API_PORT ?? "8000";
const WEB_PORT = process.env.E2E_WEB_PORT ?? "3000";
/** One SQLite file per backend port, so two runs never share (or delete) each other's database. */
const E2E_DB = API_PORT === "8000" ? "e2e.db" : `e2e-${API_PORT}.db`;

/**
 * `E2E_BASE_URL`: run against an already running stack (e.g. the production smoke stack,
 * `KEEP=1 make prod-smoke`, then `E2E_BASE_URL=https://localhost:18443`). No servers are started,
 * and only then are HTTPS errors ignored (that stack uses a self-signed certificate).
 */
const EXTERNAL_BASE_URL = process.env.E2E_BASE_URL;

const BACKEND_COMMAND = [
  "cd ../backend",
  `rm -f ${E2E_DB}`,
  // LOGIN_RATE_LIMIT_ATTEMPTS, SIGNUP_IP_RATE_LIMIT_ATTEMPTS: parallel specs share one login and
  // one signup bucket per IP (every spec signs up a fresh athlete).
  // INTEGRATIONS_FAKE, PUBLIC_BASE_URL: the in-process fake WHOOP (development/test only) with its
  // consent page; the OAuth redirect_uri is built from PUBLIC_BASE_URL, which must be the e2e
  // frontend origin so the callback runs through the Next.js rewrite with the auth cookie.
  // TRUSTED_PROXY_IPS: local convenience only. Next.js passes X-Forwarded-For through unchanged,
  // so the header is spoofable here; never set this in production without an appending proxy.
  `DATABASE_URL=sqlite+pysqlite:///./${E2E_DB} DB_AUTO_CREATE=true LLM_PROVIDER=stub COOKIE_SECURE=false LOGIN_RATE_LIMIT_ATTEMPTS=1000 SIGNUP_IP_RATE_LIMIT_ATTEMPTS=1000 TRUSTED_PROXY_IPS=127.0.0.1,::1 JWT_SECRET=e2e-only-throwaway-secret-not-for-production-0000 INTEGRATIONS_FAKE=1 PUBLIC_BASE_URL=http://localhost:${WEB_PORT} uv run uvicorn app.main:app --port ${API_PORT}`,
].join(" && ");

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? "github" : "list",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  use: {
    baseURL: EXTERNAL_BASE_URL ?? `http://localhost:${WEB_PORT}`,
    ...(EXTERNAL_BASE_URL ? { ignoreHTTPSErrors: true } : {}),
    trace: "retain-on-failure",
    // The UI formats dates and numbers for the device locale; pin it so the specs can assert on text.
    locale: "en-GB",
  },
  projects: [
    {
      name: "chromium",
      use: {
        browserName: "chromium",
        viewport: { width: 375, height: 812 },
        deviceScaleFactor: 3,
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: EXTERNAL_BASE_URL ? [] : [
    {
      command: BACKEND_COMMAND,
      url: `http://localhost:${API_PORT}/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command: `API_URL=http://localhost:${API_PORT} npx next dev --port ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}/login`,
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
