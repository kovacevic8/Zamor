/**
 * Polling the background Apple Health import (launch final L4, docs/API.md
 * "GET /imports/jobs/{job_id}"): after the `202`, read the job every `intervalMs` until it is
 * `done` or `failed`, give up after `maxMs` (the athlete sees "check back later"), and stop at
 * once when `signal` aborts (the page unmounted). A network error or a 5xx is retried on the next
 * tick; any other error (401, 404, ...) ends polling and is rethrown.
 */
import { isApiError } from "@/lib/api/client";
import type { ImportJobOut } from "@/lib/api/types";

export const IMPORT_POLL_INTERVAL_MS = 2_000;
export const IMPORT_POLL_MAX_MS = 15 * 60_000;

export type PollOutcome =
  | { kind: "finished"; job: ImportJobOut }
  /** `maxMs` passed while the job was still `processing` (or unreachable). */
  | { kind: "timeout" }
  /** `signal` aborted; nothing to show. */
  | { kind: "aborted" };

export type PollOptions = {
  fetchJob: (jobId: string) => Promise<ImportJobOut>;
  signal: AbortSignal;
  intervalMs?: number;
  maxMs?: number;
  /** Injected for tests; defaults to `Date.now`. */
  now?: () => number;
};

function isTransient(error: unknown): boolean {
  return isApiError(error) && (error.code === "network_error" || error.status === 0 || error.status >= 500);
}

function wait(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (signal.aborted) {
      resolve();
      return;
    }
    const onAbort = () => {
      clearTimeout(timer);
      resolve();
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

/** The first read happens right away (a small export may already be done), then every `intervalMs`. */
export async function pollImportJob(jobId: string, options: PollOptions): Promise<PollOutcome> {
  const { fetchJob, signal, intervalMs = IMPORT_POLL_INTERVAL_MS, maxMs = IMPORT_POLL_MAX_MS, now = Date.now } = options;
  const deadline = now() + maxMs;
  for (;;) {
    if (signal.aborted) return { kind: "aborted" };
    try {
      const job = await fetchJob(jobId);
      if (signal.aborted) return { kind: "aborted" };
      if (job.status !== "processing") return { kind: "finished", job };
    } catch (error) {
      if (signal.aborted) return { kind: "aborted" };
      if (!isTransient(error)) throw error;
    }
    if (now() + intervalMs > deadline) return { kind: "timeout" };
    await wait(intervalMs, signal);
  }
}
