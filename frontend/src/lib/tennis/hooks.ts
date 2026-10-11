"use client";

/**
 * Data hooks for the Phase 4 tennis screens on the typed endpoints (`@/lib/api/endpoints`),
 * the same `{ data, loading, error, reload }` shape as the load and Phase 3 hooks. Unit tests
 * mock the endpoints with `src/test/fixtureEndpoints.ts`.
 */
import { getTournament, listEquipment, listTournaments } from "@/lib/api/endpoints";
import type { EquipmentListResponse, TournamentDetail, TournamentListResponse } from "@/lib/api/types";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import { EQUIPMENT_FETCH_ERROR } from "./copy";

export const TOURNAMENTS_FETCH_ERROR = "Couldn't fetch your tournaments. Please try again.";
export const TOURNAMENT_FETCH_ERROR = "Couldn't fetch this tournament. Please try again.";
/** How many tournaments History shows (newest first); "Show more" is a follow-up if anyone needs it. */
export const TOURNAMENT_PAGE_SIZE = 50;

const fetchTournaments = () => listTournaments(TOURNAMENT_PAGE_SIZE, 0);
const fetchTournament = (id: string) => getTournament(id);
const fetchEquipment = () => listEquipment();

/** `GET /tournaments`: newest first. */
export function useTournaments(): AsyncState<TournamentListResponse> {
  return useLoadRequest("tournaments", fetchTournaments, TOURNAMENTS_FETCH_ERROR);
}

/** `GET /tournaments/{id}`: dates, matches, sessions and the brief. */
export function useTournament(id: string): AsyncState<TournamentDetail> {
  return useLoadRequest(id, fetchTournament, TOURNAMENT_FETCH_ERROR);
}

/** `GET /equipment`: active first, then racket, strings, shoes. */
export function useEquipment(): AsyncState<EquipmentListResponse> {
  return useLoadRequest("equipment", fetchEquipment, EQUIPMENT_FETCH_ERROR);
}
