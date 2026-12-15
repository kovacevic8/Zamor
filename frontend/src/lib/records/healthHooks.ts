"use client";

/**
 * Data hooks for the athlete's two private record types (`/health-problems`, `/measurements`).
 * Owner-only on the server: there is no shared or team read, so these are only ever called for
 * the signed-in athlete. A 401 redirects to /login (`useLoadRequest`), like every other screen.
 */
import { getSorenessAreas, listHealthProblems, listMeasurementKinds, listMeasurements } from "@/lib/api/endpoints";
import type { HealthProblemListResponse, MeasurementKindsResponse, MeasurementListResponse } from "@/lib/api/types";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import type { BodyAreasResponse } from "@/lib/phase3/types";
import { MEASUREMENTS_FETCH_ERROR, PROBLEMS_FETCH_ERROR } from "./healthCopy";

const fetchProblems = () => listHealthProblems();
const fetchMeasurements = () => listMeasurements();
const fetchKinds = () => listMeasurementKinds();
const fetchAreas = () => getSorenessAreas();

/** `GET /health-problems`: newest onset first. */
export function useHealthProblems(enabled = true): AsyncState<HealthProblemListResponse> {
  return useLoadRequest(enabled ? "health-problems" : null, fetchProblems, PROBLEMS_FETCH_ERROR);
}

/** `GET /measurements`: oldest first. */
export function useMeasurements(enabled = true): AsyncState<MeasurementListResponse> {
  return useLoadRequest(enabled ? "measurements" : null, fetchMeasurements, MEASUREMENTS_FETCH_ERROR);
}

/** `GET /measurements/kinds`: the kinds with their labels and usual units. */
export function useMeasurementKinds(enabled = true): AsyncState<MeasurementKindsResponse> {
  return useLoadRequest(enabled ? "measurement-kinds" : null, fetchKinds, MEASUREMENTS_FETCH_ERROR);
}

/** `GET /soreness/areas`: the 18 body areas and the side labels a health problem is entered from. */
export function useRecordBodyAreas(enabled = true): AsyncState<BodyAreasResponse> {
  return useLoadRequest(enabled ? "record-body-areas" : null, fetchAreas, PROBLEMS_FETCH_ERROR);
}
