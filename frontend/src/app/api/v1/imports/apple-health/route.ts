/**
 * POST /api/v1/imports/apple-health: the Apple Health export upload, streamed to the backend
 * without buffering (`src/lib/server/uploadProxy.ts`). This filesystem route takes precedence
 * over the `/api/:path*` rewrite in `next.config.ts` (rewrites returned as an array run after
 * the filesystem), so only this path gets the 512 MB allowance and the long timeout; every other
 * `/api` request keeps Next's default proxy limits (including `GET /api/v1/imports/jobs/{id}`,
 * the job poll, which goes through the rewrite).
 *
 * Since launch final L4 the backend answers `202 {job_id, status}` as soon as the file is on the
 * server and parses it in the background; the status is passed through unchanged.
 */
import { backendOrigin } from "@/lib/server/backend";
import { proxyUpload } from "@/lib/server/uploadProxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
/** Seconds, for hosts that honour it: real exports are large and a slow upload takes a while
 * (the handler's own limits are an idle timeout while sending and a response timeout after). */
export const maxDuration = 300;

/**
 * The backend caps the file part at `IMPORT_MAX_UPLOAD_BYTES` (512 MB by default); the whole
 * request also carries the multipart boundaries and part headers, so allow 64 KB on top. The
 * backend enforces its own cap.
 */
const UPLOAD_MAX_BYTES = 512 * 1024 * 1024 + 64 * 1024;
/** A stalled upload (no chunk for a minute) is aborted; a slow but steady one is not. */
const UPLOAD_IDLE_TIMEOUT_MS = 60_000;
/** The backend's `202`, once the whole file has been sent (it only checks the type, then queues the parse). */
const UPLOAD_RESPONSE_TIMEOUT_MS = 120_000;

export function POST(request: Request): Promise<Response> {
  return proxyUpload(request, {
    target: `${backendOrigin()}/api/v1/imports/apple-health`,
    maxBytes: UPLOAD_MAX_BYTES,
    idleTimeoutMs: UPLOAD_IDLE_TIMEOUT_MS,
    responseTimeoutMs: UPLOAD_RESPONSE_TIMEOUT_MS,
  });
}
