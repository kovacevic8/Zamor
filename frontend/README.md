# Frontend (built in Phase 1 by `frontend-engineer`)

## Stack
Next.js (App Router) · TypeScript strict · Tailwind CSS · Vitest + Testing Library (unit) ·
Playwright (e2e) · `openapi-typescript` for API types · installable PWA (manifest + icons).

## Scaffold (Phase 1, first task)
`create-next-app` refuses non-empty directories, so scaffold beside this folder and move in:
```bash
npx create-next-app@latest frontend-tmp --typescript --tailwind --eslint --app --src-dir \
  --import-alias "@/*" --use-npm --yes
mv frontend-tmp/* frontend-tmp/.[!.]* frontend/ 2>/dev/null; rmdir frontend-tmp
```
Keep this README (merge, don't overwrite). Then add dev deps: `vitest`, `@vitejs/plugin-react`,
`jsdom`, `@testing-library/react`, `@testing-library/jest-dom`, `@playwright/test`,
`openapi-typescript`.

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
src/app/(auth)/login, signup      src/app/today        src/app/sessions/[id]
src/app/history                   src/components/      src/lib/api/ (typed client + schema.d.ts)
```

## Screen specs (Phase 1)
**Today** — large textarea placeholder "What did you do today?", mic button (Web Speech API when
available; hidden otherwise), "Parse" button, recent sessions below. Keyboard-friendly.
**Session Review** — one card per activity: name_raw, mapped activity name (or "Not recognized"),
editable quantities, intensity chips, confidence badge (High ≥ 0.8, Medium ≥ 0.5, Low), assumptions
as a small list. Clarification question (if any) as tappable options at the top; the draft is
saveable without answering. "Save session" button.
**History** — reverse-chronological list with date, sport, duration, activity count.

## UX rules
Mobile-first (375px), tap targets ≥ 44px, no medical language, never color-only meaning,
loading and error states for every request, optimistic UI only where safe.
