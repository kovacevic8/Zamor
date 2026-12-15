"use client";

/**
 * Data hooks for the Phase 7b record screens. `404` is the API's single "nothing you may read"
 * answer: `useRecords` and `useRecord` turn it into `null` so the screens hide the section or
 * show "nothing to show", and never a count (hidden tabs leak no counts).
 */
import { isApiError } from "@/lib/api/client";
import {
  getRecord,
  getRecordCapabilities,
  getSharePreview,
  listReceivedSummaries,
  listRecipientOptions,
  listRecords,
  listRecordVersions,
  type RecordListQuery,
} from "@/lib/api/endpoints";
import type {
  ReceivedSummaryListResponse,
  RecipientOptionsResponse,
  RecordCapabilities,
  RecordListResponse,
  RecordOut,
  RecordVersionListResponse,
  RestrictionSharePreview,
} from "@/lib/api/types";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import { PREVIEW_FETCH_ERROR, RECORDS_FETCH_ERROR, RECORD_FETCH_ERROR } from "./copy";

async function nullOn404<T>(request: Promise<T>): Promise<T | null> {
  try {
    return await request;
  } catch (cause: unknown) {
    if (isApiError(cause) && cause.status === 404) return null;
    throw cause;
  }
}

/** Fails closed: if capabilities cannot be read, clinical and psych editors stay hidden. */
async function readCapabilities(): Promise<RecordCapabilities> {
  try {
    return await getRecordCapabilities();
  } catch (cause: unknown) {
    if (isApiError(cause) && cause.status === 401) throw cause;
    return { clinical_notes_enabled: false };
  }
}

const fetchCapabilities = () => readCapabilities();
const fetchRecord = (id: string) => nullOn404(getRecord(id));
const fetchVersions = (id: string) => nullOn404(listRecordVersions(id));
const fetchPreview = (id: string) => getSharePreview(id);
const fetchReceived = () => listReceivedSummaries();

export function useRecordCapabilities(enabled = true): AsyncState<RecordCapabilities> {
  return useLoadRequest(enabled ? "record-capabilities" : null, fetchCapabilities, RECORDS_FETCH_ERROR);
}

/** The query is serialised into the key, so a new search or page refetches. */
export function useRecords(query: RecordListQuery | null): AsyncState<RecordListResponse | null> {
  const key = query === null ? null : JSON.stringify(query);
  return useLoadRequest(key, fetchRecordsByKey, RECORDS_FETCH_ERROR);
}

function fetchRecordsByKey(key: string): Promise<RecordListResponse | null> {
  return nullOn404(listRecords(JSON.parse(key) as RecordListQuery));
}

export function useRecord(id: string | null): AsyncState<RecordOut | null> {
  return useLoadRequest(id, fetchRecord, RECORD_FETCH_ERROR);
}

export function useRecordVersions(id: string | null): AsyncState<RecordVersionListResponse | null> {
  return useLoadRequest(id, fetchVersions, RECORD_FETCH_ERROR);
}

export function useSharePreview(id: string | null): AsyncState<RestrictionSharePreview> {
  return useLoadRequest(id, fetchPreview, PREVIEW_FETCH_ERROR);
}

export function useRecipientOptions(athleteId: string | null, teamId: string | null): AsyncState<RecipientOptionsResponse | null> {
  const key = athleteId === null ? null : `${athleteId}|${teamId ?? ""}`;
  return useLoadRequest(key, fetchRecipientsByKey, RECORDS_FETCH_ERROR);
}

function fetchRecipientsByKey(key: string): Promise<RecipientOptionsResponse | null> {
  const [athleteId = "", teamId = ""] = key.split("|");
  return nullOn404(listRecipientOptions(athleteId, teamId === "" ? null : teamId));
}

export function useReceivedSummaries(enabled = true): AsyncState<ReceivedSummaryListResponse> {
  return useLoadRequest(enabled ? "received-summaries" : null, fetchReceived, RECORDS_FETCH_ERROR);
}
