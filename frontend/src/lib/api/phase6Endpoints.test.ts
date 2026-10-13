import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, UPLOAD_ABORTED_CODE } from "./client";
import {
  addWorkoutAsSession,
  askCoach,
  deleteRecovery,
  deleteWorkout,
  getAssociations,
  getCoachQAStatus,
  getImportJob,
  getRecovery,
  ignoreWorkout,
  importAppleHealth,
  linkWorkout,
  listWorkouts,
  restoreWorkout,
  setCoachQAOptIn,
  unlinkWorkout,
} from "./endpoints";

/** A minimal XMLHttpRequest stand-in: records the request, lets the test drive progress and the response. */
class FakeXhr {
  static last: FakeXhr | null = null;
  method = "";
  url = "";
  body: unknown = null;
  withCredentials = false;
  headers: Record<string, string> = {};
  status = 0;
  responseText = "";
  responseHeaders = "";
  private listeners: Record<string, Array<() => void>> = {};
  upload = {
    listeners: [] as Array<(event: { loaded: number; total: number; lengthComputable: boolean }) => void>,
    addEventListener: (_type: string, fn: (event: { loaded: number; total: number; lengthComputable: boolean }) => void) => {
      this.upload.listeners.push(fn);
    },
  };

  constructor() {
    FakeXhr.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  addEventListener(type: string, fn: () => void) {
    (this.listeners[type] ??= []).push(fn);
  }
  getAllResponseHeaders() {
    return this.responseHeaders;
  }
  send(body: unknown) {
    this.body = body;
  }
  abort() {
    this.emit("abort");
  }
  progress(loaded: number, total: number) {
    for (const fn of this.upload.listeners) fn({ loaded, total, lengthComputable: true });
  }
  respond(status: number, body: string, headers = "") {
    this.status = status;
    this.responseText = body;
    this.responseHeaders = headers;
    this.emit("load");
  }
  emit(type: string) {
    for (const fn of this.listeners[type] ?? []) fn();
  }
}

describe("importAppleHealth (XHR multipart upload)", () => {
  beforeEach(() => {
    FakeXhr.last = null;
    vi.stubGlobal("XMLHttpRequest", FakeXhr);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("POSTs the file as the `file` field with the cookie, reports progress and resolves the 202 job", async () => {
    const file = new File(["<HealthData/>"], "export.xml", { type: "text/xml" });
    const progress = vi.fn();
    const promise = importAppleHealth(file, { onProgress: progress });
    const xhr = FakeXhr.last!;
    expect(xhr.method).toBe("POST");
    expect(xhr.url).toBe("/api/v1/imports/apple-health");
    expect(xhr.withCredentials).toBe(true);
    expect(xhr.headers.Accept).toBe("application/json");
    expect(xhr.body).toBeInstanceOf(FormData);
    expect((xhr.body as FormData).get("file")).toBeInstanceOf(File);
    expect(((xhr.body as FormData).get("file") as File).name).toBe("export.xml");
    xhr.progress(5, 10);
    expect(progress).toHaveBeenCalledWith({ loaded: 5, total: 10 });
    xhr.respond(202, JSON.stringify({ job_id: "3f1c9a2e-7b4d-4e8f-9a01-2b3c4d5e6f70", status: "processing" }));
    await expect(promise).resolves.toEqual({ job_id: "3f1c9a2e-7b4d-4e8f-9a01-2b3c4d5e6f70", status: "processing" });
  });

  it("turns error bodies into ApiErrors with the code and Retry-After", async () => {
    const promise = importAppleHealth(new File(["x"], "a.zip"));
    FakeXhr.last!.respond(429, JSON.stringify({ detail: { code: "rate_limited", message: "Too many imports. Please try again later." } }), "content-type: application/json\r\nretry-after: 1200\r\n");
    const error = (await promise.catch((e: unknown) => e)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(429);
    expect(error.code).toBe("rate_limited");
    expect(error.retryAfter).toBe(1200);

    const tooLarge = importAppleHealth(new File(["x"], "a.zip"));
    FakeXhr.last!.respond(413, JSON.stringify({ detail: { code: "import_too_large", message: "That file is too large to import (the limit is 512 MB). Nothing was imported." } }));
    await expect(tooLarge).rejects.toMatchObject({ status: 413, code: "import_too_large" });
  });

  it("maps a network failure and an abort", async () => {
    const network = importAppleHealth(new File(["x"], "a.zip"));
    FakeXhr.last!.emit("error");
    await expect(network).rejects.toMatchObject({ code: "network_error", status: 0 });

    const controller = new AbortController();
    const aborted = importAppleHealth(new File(["x"], "a.zip"), { signal: controller.signal });
    controller.abort();
    await expect(aborted).rejects.toMatchObject({ code: UPLOAD_ABORTED_CODE });

    const already = new AbortController();
    already.abort();
    await expect(importAppleHealth(new File(["x"], "a.zip"), { signal: already.signal })).rejects.toMatchObject({ code: UPLOAD_ABORTED_CODE });
  });
});

/** docs/API.md "Reconciliation", "Recovery", "Insights", "Ask Zamor": paths, methods and bodies. */
describe("Phase 6 JSON endpoints", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    fetchMock.mockImplementation(async () => new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function call(index = 0): { url: string; method: string; body: unknown } {
    const [url, init] = fetchMock.mock.calls[index]!;
    return { url: String(url), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined };
  }

  it.each([
    ["import job", () => getImportJob("j 1"), "/api/v1/imports/jobs/j%201", "GET", undefined],
    ["listWorkouts default", () => listWorkouts(), "/api/v1/imports/workouts?status=unreviewed&limit=50&offset=0", "GET", undefined],
    ["listWorkouts all", () => listWorkouts("all", 10, 20), "/api/v1/imports/workouts?status=all&limit=10&offset=20", "GET", undefined],
    ["link", () => linkWorkout("w1", { session_id: "s1", use_wearable_duration: false }), "/api/v1/imports/workouts/w1/link", "POST", { session_id: "s1", use_wearable_duration: false }],
    ["unlink", () => unlinkWorkout("w1"), "/api/v1/imports/workouts/w1/unlink", "POST", undefined],
    ["add", () => addWorkoutAsSession("w1", { session_rpe: 6 }), "/api/v1/imports/workouts/w1/add", "POST", { session_rpe: 6 }],
    ["ignore", () => ignoreWorkout("w1"), "/api/v1/imports/workouts/w1/ignore", "POST", undefined],
    ["restore", () => restoreWorkout("w1"), "/api/v1/imports/workouts/w1/restore", "POST", undefined],
    ["recovery", () => getRecovery(), "/api/v1/recovery", "GET", undefined],
    ["associations", () => getAssociations(), "/api/v1/insights/associations", "GET", undefined],
    ["status", () => getCoachQAStatus(), "/api/v1/coach-qa/status", "GET", undefined],
    ["opt in", () => setCoachQAOptIn(true), "/api/v1/coach-qa/opt-in", "PUT", { enabled: true }],
    ["ask", () => askCoach("How was my week?"), "/api/v1/coach-qa/ask", "POST", { question: "How was my week?" }],
  ] as const)("%s", async (_name, run, url, method, body) => {
    await run();
    expect(call()).toEqual({ url, method, body });
    expect(fetchMock.mock.calls[0]![1]?.credentials).toBe("same-origin");
  });

  it("deletes a workout and recovery values (one source app or all) with 204", async () => {
    fetchMock.mockImplementation(async () => new Response(null, { status: 204 }));
    await deleteWorkout("w 1");
    await deleteRecovery("apple_health");
    await deleteRecovery();
    expect([call(0), call(1), call(2)].map(({ url, method }) => `${method} ${url}`)).toEqual([
      "DELETE /api/v1/imports/workouts/w%201",
      "DELETE /api/v1/recovery?source_app=apple_health",
      "DELETE /api/v1/recovery",
    ]);
  });

  it("surfaces the Ask Zamor error codes", async () => {
    fetchMock.mockImplementation(
      async () =>
        new Response(JSON.stringify({ detail: { code: "coach_qa_limit", message: "You can ask Zamor 20 questions a day. Please try again tomorrow." } }), {
          status: 429,
          headers: { "Retry-After": "3600" },
        }),
    );
    await expect(askCoach("Hi")).rejects.toMatchObject({ status: 429, code: "coach_qa_limit", retryAfter: 3600 });
  });
});
