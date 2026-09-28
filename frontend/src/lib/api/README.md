# API client

- `client.ts` — `apiFetch<T>(path, init)` and `ApiError`. Paths are relative to `/api/v1`
  (`apiFetch("/auth/me")`). The request goes to the Next.js origin, which rewrites `/api/*` to
  the backend (`next.config.ts`, `API_URL`), so the httpOnly auth cookie is first-party.
- `schema.d.ts` — **generated, not committed by hand.** Run `npm run gen:api` with the backend
  up (`make dev`) to regenerate it from `http://localhost:8000/openapi.json`. Endpoint request and
  response types come from this file; never hand-write types the backend already defines
  (see `docs/API.md`). Generation and the typed endpoint helpers land in Phase 1 task T4b.

Errors: every failure is an `ApiError { status, code, message, details }`. `code` is one of the
documented business codes (`invalid_credentials`, `signup_under_13`, ...), `validation_error`
(FastAPI 422 list), `network_error` (fetch failed) or `http_error` (anything else). Switch on
`code`, never on `message`.
