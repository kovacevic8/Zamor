import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { ImportJobOut } from "@/lib/api/types";
import { pollImportJob } from "./importJob";

function job(status: ImportJobOut["status"]): ImportJobOut {
  return {
    job_id: "j",
    status,
    source_app: "apple_health",
    counts: status === "done" ? { workouts_new: 2, workouts_existing: 0, recovery_days: 0, recovery_existing: 0, skipped: 0 } : null,
    batch_id: status === "done" ? "b" : null,
    error_code: status === "failed" ? "import_failed" : null,
    error_message: status === "failed" ? "Something went wrong." : null,
    created_at: "2026-10-11T12:00:00Z",
    finished_at: status === "processing" ? null : "2026-10-11T12:00:05Z",
  };
}

describe("pollImportJob", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("reads at once, then every interval, until the job is done", async () => {
    const fetchJob = vi.fn<(id: string) => Promise<ImportJobOut>>().mockResolvedValueOnce(job("processing")).mockResolvedValueOnce(job("processing")).mockResolvedValueOnce(job("done"));
    const promise = pollImportJob("j", { fetchJob, signal: new AbortController().signal, intervalMs: 2000, maxMs: 60_000 });
    await vi.advanceTimersByTimeAsync(0);
    expect(fetchJob).toHaveBeenCalledTimes(1);
    expect(fetchJob).toHaveBeenCalledWith("j");
    await vi.advanceTimersByTimeAsync(1999);
    expect(fetchJob).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(fetchJob).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(2000);
    await expect(promise).resolves.toEqual({ kind: "finished", job: job("done") });
    expect(fetchJob).toHaveBeenCalledTimes(3);
  });

  it("returns a failed job as finished", async () => {
    const fetchJob = vi.fn<(id: string) => Promise<ImportJobOut>>().mockResolvedValue(job("failed"));
    await expect(pollImportJob("j", { fetchJob, signal: new AbortController().signal })).resolves.toMatchObject({ kind: "finished", job: { status: "failed" } });
  });

  it("retries network errors and 5xx, rethrows anything else", async () => {
    const fetchJob = vi
      .fn<(id: string) => Promise<ImportJobOut>>()
      .mockRejectedValueOnce(new ApiError({ status: 0, code: "network_error", message: "Offline." }))
      .mockRejectedValueOnce(new ApiError({ status: 503, code: "http_error", message: "x" }))
      .mockResolvedValueOnce(job("done"));
    const promise = pollImportJob("j", { fetchJob, signal: new AbortController().signal, intervalMs: 10 });
    await vi.advanceTimersByTimeAsync(30);
    await expect(promise).resolves.toMatchObject({ kind: "finished" });

    const notFound = vi.fn<(id: string) => Promise<ImportJobOut>>().mockRejectedValue(new ApiError({ status: 404, code: "not_found", message: "Not found." }));
    await expect(pollImportJob("j", { fetchJob: notFound, signal: new AbortController().signal })).rejects.toMatchObject({ status: 404 });
  });

  it("gives up after maxMs while the job is still processing", async () => {
    const fetchJob = vi.fn<(id: string) => Promise<ImportJobOut>>().mockResolvedValue(job("processing"));
    const promise = pollImportJob("j", { fetchJob, signal: new AbortController().signal, intervalMs: 2000, maxMs: 10_000 });
    await vi.advanceTimersByTimeAsync(20_000);
    await expect(promise).resolves.toEqual({ kind: "timeout" });
    // Reads at 0, 2, 4, 6, 8 and 10 s at most.
    expect(fetchJob.mock.calls.length).toBeLessThanOrEqual(6);
  });

  it("stops at once when the signal aborts", async () => {
    const fetchJob = vi.fn<(id: string) => Promise<ImportJobOut>>().mockResolvedValue(job("processing"));
    const controller = new AbortController();
    const promise = pollImportJob("j", { fetchJob, signal: controller.signal, intervalMs: 2000 });
    await vi.advanceTimersByTimeAsync(0);
    controller.abort();
    await expect(promise).resolves.toEqual({ kind: "aborted" });
    await vi.advanceTimersByTimeAsync(10_000);
    expect(fetchJob).toHaveBeenCalledTimes(1);
  });
});
