# API client

- `client.ts` — `apiFetch<T>(path, init)` and `ApiError`. Paths are relative to `/api/v1`
  (`apiFetch("/auth/me")`). The request goes to the Next.js origin, which rewrites `/api/*` to
  the backend (`next.config.ts`, `API_URL`), so the httpOnly auth cookie is first-party.
- `endpoints.ts` — one typed function per endpoint: `signup`, `login`, `logout`, `me`,
  (launch final) `getLegalVersions`, `getLegalDocument`, `verifyEmail`, `resendVerification`,
  `requestPasswordReset`, `confirmPasswordReset`, `changeEmail`, `confirmEmailChange`,
  `parseSession`, `createSession`, `listSessions(limit, offset, {from, to}?)`, `getSession(id)`,
  `patchActivity(id, position, patch)`, `patchSession(id, patch)` (session-level corrections:
  `session_rpe`, `duration_min`, `surface`, `notes`; absent = untouched, explicit null = cleared),
  `deleteSession(id)`, and the Phase 2 load calls `getWeeklyLoad(start)`, `getSessionLoad(id)`,
  `recomputeLoad(force?)`, `listKbActivities()`, and the Phase 3 calls `listVocabulary`,
  `createVocabulary`, `deleteVocabulary`, `putWellness(date, body)`, `getWellness(start, end)`,
  `deleteWellness(date)`, `createSoreness`, `getSoreness(start, end)`, `deleteSoreness(id)`,
  `getSorenessAreas()` (`GET /soreness/areas`: the pain log's areas, sides and option labels),
  `getSafetyInfo()` (`GET /safety-info`: the static notes, rendered verbatim),
  the own-record calls of 2026-12-04 `listIllnessNotes(start, end)`, `getIllnessOptions`,
  `createIllnessNote`, `updateIllnessNote`, `deleteIllnessNote`, `listHealthProblems`,
  `createHealthProblem`, `getHealthProblem`, `updateHealthProblem`, `deleteHealthProblem`,
  `listMeasurementKinds`, `listMeasurements(kind?)`, `createMeasurement`, `updateMeasurement`,
  `deleteMeasurement`,
  `getWeeklyReport(start)`, `regenerateWeeklyReport(start)` (429 `regenerate_limit`). Their
  types are aliases in `src/lib/phase3/types.ts`. Phase 4: `createMatch(sessionId, body)`,
  `patchMatch`, `deleteMatch`, `listTournaments(limit, offset)`, `createTournament`,
  `getTournament` (with matches, sessions and the deterministic brief), `patchTournament`,
  `deleteTournament`, `listEquipment`, `createEquipment`, `getEquipment`, `patchEquipment`,
  `deleteEquipment`, `createEquipmentEvent(equipmentId, body)`, `deleteEquipmentEvent` and
  `updateProfile({handedness})`; `createSession` takes the confirmed `extras` (matches, weather)
  and `patchSession` the weather fields. Their types are aliases in `types.ts`. Phase 5:
  `listGrants`, `createGrant`, `patchGrant`, `revokeGrant`, `getSharingSummary`,
  `getAccessLog(limit, offset)`, `createGuardianInvite`, `listGuardianLinks`,
  `acceptGuardianLink`, `cancelGuardianLink` (minor side), `redeemGuardianCode`,
  `listGuardianMinors`, `approveGuardianGrant`, `revokeGuardianGrant`, `cancelGuardianSideLink`
  (guardian side), `listSharedAthletes` and the shared reads `getSharedSessions`,
  `getSharedWeeklyLoad`, `getSharedWellness`, `getSharedSoreness`, `getSharedMatches` (every
  denial is the same 404). Phase 5 planning: `createGroupPlan`, `listGroupPlans`,
  `withdrawGroupPlan` (coach), `createOwnPlan`, `listPlans(start, end)`, `listProposals`,
  `acceptProposal(id, {adjustments?, session_date?})`, `declineProposal`, `getPlanComparison`,
  `getCoachDigest(start)` and `listGuardianProposals(minorAthleteId)`. Integrations: `listConnections`, `startConnection(provider, returnTo?)`
  (the caller navigates to `authorize_url`), `syncConnection(provider)` and
  `disconnectConnection(provider, deleteData)` (docs/API.md "Connections"). Screens and the hooks in `src/lib/load/hooks.ts`
  import these, never `apiFetch` directly; unit tests mock this module with
  `src/test/fixtureEndpoints.ts`. `POST /load/preview` is deliberately not wrapped (a
  stateless tool for tests; the UI shows stored estimates only).
- `types.ts` — named aliases into the generated schema (`ParsedSession`, `SessionDetail`,
  `SessionPatch`, `Sport`, and the load schemas `WeeklySummary`, `SessionLoadExplanation`,
  `LoadEstimate`, `RegionSummary`, `UnmappedActivityRef`, `UnmappedReason`, `KBActivityOut`,
  ...). Nothing is hand-written; a backend change becomes a type error after regeneration.
  Enum labels live in `src/lib/labels.ts` as `Record<Enum, string>` so a new enum member fails
  to compile until it has a label.
- `schema.d.ts` — **generated and committed.** Run `npm run gen:api` with the backend up
  (`make dev`, or the SQLite/stub command in `frontend/README.md`) to regenerate it from
  `http://localhost:8000/openapi.json`. Never edit it by hand; it is excluded from ESLint.
  Regenerate whenever `backend/app/schemas/` changes and commit the result.

Errors: every failure is an `ApiError { status, code, message, details, retryAfter }`. `code`
is one of the documented business codes (`invalid_credentials`, `signup_under_13`, ...),
`validation_error` (FastAPI 422 list; `message` and `fieldErrors` are plain wording from
`validation.ts`, never Pydantic text), `network_error` (fetch failed) or `http_error` (anything
else). `retryAfter` is the `Retry-After` header in seconds when the server sent one (429
`rate_limited`). Switch on `code`, never on `message`.

401 handling: client components pass caught errors to the handler returned by
`useUnauthorizedRedirect()` (`src/lib/useUnauthorizedRedirect.ts`). For a 401 it calls
`POST /auth/logout` (clears a stale cookie so the proxy cannot bounce the athlete straight
back in) and redirects to `/login?next=<current path>`.
