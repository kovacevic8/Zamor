/**
 * The backend origin the Next.js server talks to (server-side only, never exposed to the
 * client). Shared by the `/api` rewrite in `next.config.ts` and the streaming upload route
 * (`src/app/api/v1/imports/apple-health/route.ts`). Override with `API_URL`.
 */
export const DEFAULT_API_URL = "http://localhost:8000";

export function backendOrigin(): string {
  return (process.env.API_URL ?? DEFAULT_API_URL).replace(/\/+$/, "");
}
