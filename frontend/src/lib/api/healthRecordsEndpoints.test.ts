/** docs/API.md "Health problems" and "Measurements": paths, methods and bodies of the typed functions. */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  createHealthProblem,
  createMeasurement,
  deleteHealthProblem,
  deleteMeasurement,
  getHealthProblem,
  listHealthProblems,
  listMeasurementKinds,
  listMeasurements,
  updateHealthProblem,
  updateMeasurement,
} from "./endpoints";
import type { HealthProblemIn, MeasurementIn } from "./types";

const PROBLEM: HealthProblemIn = { onset_date: "2026-10-01", area: "shoulder", side: "right", sudden_onset: false, days_missed: 9, end_date: null, note: null };
const MEASUREMENT: MeasurementIn = { date: "2026-10-01", measured_by: "Club physio", kind: "shoulder_internal_rotation_deg", left_value: 62, right_value: 48, unit: "deg", note: null };

describe("health problem and measurement endpoints", () => {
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
    ["list problems", () => listHealthProblems(), "/api/v1/health-problems", "GET", undefined],
    ["create problem", () => createHealthProblem(PROBLEM), "/api/v1/health-problems", "POST", PROBLEM],
    ["get problem", () => getHealthProblem("p 1"), "/api/v1/health-problems/p%201", "GET", undefined],
    ["replace problem", () => updateHealthProblem("p1", PROBLEM), "/api/v1/health-problems/p1", "PUT", PROBLEM],
    ["kinds", () => listMeasurementKinds(), "/api/v1/measurements/kinds", "GET", undefined],
    ["list measurements", () => listMeasurements(), "/api/v1/measurements", "GET", undefined],
    ["list one kind", () => listMeasurements("grip_strength_kg"), "/api/v1/measurements?kind=grip_strength_kg", "GET", undefined],
    ["create measurement", () => createMeasurement(MEASUREMENT), "/api/v1/measurements", "POST", MEASUREMENT],
    ["replace measurement", () => updateMeasurement("m1", MEASUREMENT), "/api/v1/measurements/m1", "PUT", MEASUREMENT],
  ] as const)("%s", async (_name, run, url, method, body) => {
    await run();
    expect(call()).toEqual({ url, method, body });
    expect(fetchMock.mock.calls[0]![1]?.credentials).toBe("same-origin");
  });

  it("deletes with 204", async () => {
    fetchMock.mockImplementation(async () => new Response(null, { status: 204 }));
    await deleteHealthProblem("p 1");
    await deleteMeasurement("m1");
    expect(call(0)).toEqual({ url: "/api/v1/health-problems/p%201", method: "DELETE", body: undefined });
    expect(call(1)).toEqual({ url: "/api/v1/measurements/m1", method: "DELETE", body: undefined });
  });
});
