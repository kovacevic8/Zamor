/**
 * POST /api/v1/imports/apple-health: the Apple Health export upload, streamed to the backend
 * without buffering (`src/lib/server/uploadProxy.ts`). This filesystem route takes precedence
 * over the `/api/:path*` rewrite in `next.config.ts` (rewrites returned as an array run after
 * the filesystem), so only this path gets the 512 MB allowance and the long timeout; every other
 * `/api` request keeps Next's default proxy limits.
 */
import { backendOrigin } from "@/lib/server/backend";
import { proxyUpload } from "@/lib/server/uploadProxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
/** Seconds, for hosts that honour it: the import is synchronous and real exports are large. */
export const maxDuration = 300;

/** The backend's `IMPORT_MAX_UPLOAD_BYTES` default (512 MB); the backend enforces its own cap too. */
const UPLOAD_MAX_BYTES = 512 * 1024 * 1024;
const UPLOAD_TIMEOUT_MS = 300_000;

export function POST(request: Request): Promise<Response> {
  return proxyUpload(request, {
    target: `${backendOrigin()}/api/v1/imports/apple-health`,
    maxBytes: UPLOAD_MAX_BYTES,
    timeoutMs: UPLOAD_TIMEOUT_MS,
  });
}
