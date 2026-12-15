/**
 * Fixture API for the athlete's two private record types (docs/API.md "Health problems",
 * "Measurements"; `backend/app/schemas/health_records.py`). Re-exported by `fixtureEndpoints.ts`.
 *
 * Seed (the fixture today is 2026-10-10): two health problems, newest onset first (a knee one
 * still going, a shoulder one that ended), and four measurements, oldest first (three of
 * shoulder internal rotation range, one of grip strength with only the right side entered).
 * Like the API, the list of problems is newest onset first and the list of measurements oldest
 * first; the only derived value is `days_missed_band`; nothing is computed from a measurement.
 */
import { vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type {
  DaysMissedBand,
  HealthProblemIn,
  HealthProblemListResponse,
  HealthProblemOut,
  MeasurementIn,
  MeasurementKind,
  MeasurementKindsResponse,
  MeasurementListResponse,
  MeasurementOut,
} from "@/lib/api/types";
import { BODY_AREAS_FIXTURE, FIXTURE_TODAY } from "./phase3Fixtures";

function settle<T>(value: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), 0));
}
function notFound(): ApiError {
  return new ApiError({ status: 404, code: "not_found", message: "Not found." });
}
function invalid(code: string, message: string): ApiError {
  return new ApiError({ status: 422, code, message });
}

export const HEALTH_RECORD_IDS = {
  knee: "2a000000-0000-4000-8000-000000000001",
  shoulder: "2a000000-0000-4000-8000-000000000002",
  rotationJuly: "2b000000-0000-4000-8000-000000000001",
  rotationAugust: "2b000000-0000-4000-8000-000000000002",
  rotationOctober: "2b000000-0000-4000-8000-000000000003",
  grip: "2b000000-0000-4000-8000-000000000004",
} as const;

/** `GET /measurements/kinds`, as the backend serves it (`MEASUREMENT_KIND_LABELS`, `MEASUREMENT_DEFAULT_UNIT`). */
export const MEASUREMENT_KINDS_FIXTURE: MeasurementKindsResponse = {
  kinds: [
    { id: "shoulder_internal_rotation_deg", label: "Shoulder internal rotation range", default_unit: "deg" },
    { id: "shoulder_external_rotation_deg", label: "Shoulder external rotation range", default_unit: "deg" },
    { id: "shoulder_er_strength", label: "Shoulder external rotation strength", default_unit: null },
    { id: "shoulder_ir_strength", label: "Shoulder internal rotation strength", default_unit: null },
    { id: "hip_internal_rotation_deg", label: "Hip internal rotation range", default_unit: "deg" },
    { id: "grip_strength_kg", label: "Grip strength", default_unit: "kg" },
    { id: "other", label: "Other", default_unit: null },
  ],
};

/** `days_missed_band` of the backend (`days_missed_band`): 0, 1 to 7, 8 to 28, 29 or more. */
export function fixtureDaysMissedBand(days: number): DaysMissedBand {
  if (days <= 0) return "none";
  if (days <= 7) return "1-7";
  return days <= 28 ? "8-28" : "over-28";
}

function problemOut(id: string, body: HealthProblemIn): HealthProblemOut {
  const days = body.days_missed ?? 0;
  return {
    id,
    onset_date: body.onset_date,
    area: body.area,
    area_name: BODY_AREAS_FIXTURE.areas.find((area) => area.id === body.area)?.name ?? body.area,
    side: body.side ?? null,
    sudden_onset: body.sudden_onset ?? null,
    days_missed: days,
    days_missed_band: fixtureDaysMissedBand(days),
    end_date: body.end_date ?? null,
    note: body.note ? body.note : null,
  };
}

function measurementOut(id: string, body: MeasurementIn): MeasurementOut {
  return {
    id,
    date: body.date,
    measured_by: body.measured_by ? body.measured_by : null,
    kind: body.kind,
    kind_label: MEASUREMENT_KINDS_FIXTURE.kinds.find((kind) => kind.id === body.kind)?.label ?? body.kind,
    left_value: body.left_value ?? null,
    right_value: body.right_value ?? null,
    unit: body.unit,
    note: body.note ? body.note : null,
  };
}

function seededProblems(): HealthProblemOut[] {
  return [
    problemOut(HEALTH_RECORD_IDS.knee, { onset_date: "2026-10-02", area: "knee", side: "left", sudden_onset: true, days_missed: 5, note: "Felt it on a wide forehand." }),
    problemOut(HEALTH_RECORD_IDS.shoulder, { onset_date: "2026-08-03", area: "shoulder", side: "right", sudden_onset: false, days_missed: 12, end_date: "2026-08-24" }),
  ];
}

function seededMeasurements(): MeasurementOut[] {
  return [
    measurementOut(HEALTH_RECORD_IDS.rotationJuly, { date: "2026-07-01", measured_by: "Club physio", kind: "shoulder_internal_rotation_deg", left_value: 60, right_value: 45, unit: "deg" }),
    measurementOut(HEALTH_RECORD_IDS.grip, { date: "2026-08-12", kind: "grip_strength_kg", right_value: 41.5, unit: "kg" }),
    measurementOut(HEALTH_RECORD_IDS.rotationAugust, { date: "2026-08-20", measured_by: "Club physio", kind: "shoulder_internal_rotation_deg", left_value: 61, right_value: 47, unit: "deg" }),
    measurementOut(HEALTH_RECORD_IDS.rotationOctober, { date: "2026-10-01", measured_by: "Club physio", kind: "shoulder_internal_rotation_deg", left_value: 62, right_value: 48, unit: "deg", note: "Seated, arm at 90 degrees." }),
  ];
}

let problems: HealthProblemOut[] = [];
let measurements: MeasurementOut[] = [];
let nextId = 0;

function newId(prefix: string): string {
  nextId += 1;
  return `${prefix}000000-0000-4000-9000-${String(nextId).padStart(12, "0")}`;
}

function checkProblem(body: HealthProblemIn): ApiError | null {
  if (!BODY_AREAS_FIXTURE.areas.some((area) => area.id === body.area)) return invalid("unknown_area", "Unknown body area.");
  if (body.onset_date > FIXTURE_TODAY || (body.end_date && body.end_date > FIXTURE_TODAY)) return invalid("date_in_future", "The date can't be in the future.");
  if (body.end_date && body.end_date < body.onset_date) return invalid("validation_error", "end_date must be on or after onset_date");
  return null;
}

function checkMeasurement(body: MeasurementIn): ApiError | null {
  if (body.date > FIXTURE_TODAY) return invalid("date_in_future", "The date can't be in the future.");
  if ((body.left_value ?? null) === null && (body.right_value ?? null) === null) return invalid("validation_error", "Enter at least one value.");
  if (body.unit.trim().length === 0 || body.unit.length > 16) return invalid("validation_error", "Invalid unit.");
  return null;
}

/** `GET /health-problems`: newest onset first. */
export const listHealthProblems = vi.fn((): Promise<HealthProblemListResponse> => {
  const items = [...problems].sort((a, b) => b.onset_date.localeCompare(a.onset_date) || a.id.localeCompare(b.id));
  return settle({ items, total: items.length });
});

export const createHealthProblem = vi.fn((body: HealthProblemIn): Promise<HealthProblemOut> => {
  const problem = checkProblem(body);
  if (problem) return Promise.reject(problem);
  const created = problemOut(newId("2c"), body);
  problems = [...problems, created];
  return settle(created);
});

export const getHealthProblem = vi.fn((id: string): Promise<HealthProblemOut> => {
  const found = problems.find((item) => item.id === id);
  return found ? settle(found) : Promise.reject(notFound());
});

export const updateHealthProblem = vi.fn((id: string, body: HealthProblemIn): Promise<HealthProblemOut> => {
  if (!problems.some((item) => item.id === id)) return Promise.reject(notFound());
  const problem = checkProblem(body);
  if (problem) return Promise.reject(problem);
  const updated = problemOut(id, body);
  problems = problems.map((item) => (item.id === id ? updated : item));
  return settle(updated);
});

export const deleteHealthProblem = vi.fn((id: string): Promise<void> => {
  if (!problems.some((item) => item.id === id)) return Promise.reject(notFound());
  problems = problems.filter((item) => item.id !== id);
  return settle(undefined);
});

export const listMeasurementKinds = vi.fn((): Promise<MeasurementKindsResponse> => settle(MEASUREMENT_KINDS_FIXTURE));

/** `GET /measurements?kind=`: oldest first. */
export const listMeasurements = vi.fn((kind?: MeasurementKind): Promise<MeasurementListResponse> => {
  const items = measurements.filter((item) => !kind || item.kind === kind).sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
  return settle({ items, total: items.length });
});

export const createMeasurement = vi.fn((body: MeasurementIn): Promise<MeasurementOut> => {
  const problem = checkMeasurement(body);
  if (problem) return Promise.reject(problem);
  const created = measurementOut(newId("2d"), body);
  measurements = [...measurements, created];
  return settle(created);
});

export const updateMeasurement = vi.fn((id: string, body: MeasurementIn): Promise<MeasurementOut> => {
  if (!measurements.some((item) => item.id === id)) return Promise.reject(notFound());
  const problem = checkMeasurement(body);
  if (problem) return Promise.reject(problem);
  const updated = measurementOut(id, body);
  measurements = measurements.map((item) => (item.id === id ? updated : item));
  return settle(updated);
});

export const deleteMeasurement = vi.fn((id: string): Promise<void> => {
  if (!measurements.some((item) => item.id === id)) return Promise.reject(notFound());
  measurements = measurements.filter((item) => item.id !== id);
  return settle(undefined);
});

/** Test seam: replace the seeded rows (for example with none). */
export function setFixtureHealthProblems(items: HealthProblemOut[]): void {
  problems = [...items];
}
export function setFixtureMeasurements(items: MeasurementOut[]): void {
  measurements = [...items];
}

export function resetHealthRecordsFixtureState(): void {
  nextId = 0;
  problems = seededProblems();
  measurements = seededMeasurements();
  for (const fn of [
    listHealthProblems, createHealthProblem, getHealthProblem, updateHealthProblem, deleteHealthProblem,
    listMeasurementKinds, listMeasurements, createMeasurement, updateMeasurement, deleteMeasurement,
  ]) {
    fn.mockClear();
  }
}

resetHealthRecordsFixtureState();
