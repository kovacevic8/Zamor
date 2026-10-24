/**
 * Sport capability flags (Phase 7, docs/API.md "Sport capabilities"). The API computes
 * `AthleteOut.capabilities` from the athlete's sports; the UI only reads the flags. Nothing here
 * knows which sport grants what: that table lives in one place on the backend
 * (`app.core.sport_capabilities.capabilities_for`), so the frontend never hard-codes
 * `primary_sport === "tennis"`.
 */
import type { SportCapabilities, SportCapability } from "@/lib/api/types";

export const CAPABILITY_KEYS: readonly SportCapability[] = [
  "matches",
  "tournaments",
  "equipment",
  "surface",
  "serve_counts",
  "asymmetry",
];

function withEvery(value: boolean): SportCapabilities {
  return {
    matches: value,
    tournaments: value,
    equipment: value,
    surface: value,
    serve_counts: value,
    asymmetry: value,
  };
}

/**
 * Nothing sport-specific: what the signed-in shell uses while the profile is still loading (or
 * failed to load), so a non-tennis athlete never sees a tennis panel flash in (AC7.2).
 */
export const NO_CAPABILITIES: SportCapabilities = withEvery(false);

/**
 * Everything on: what a component sees when rendered outside `<AthleteProvider>` (there is no
 * athlete to gate on, e.g. a component test or a shared read of someone else's data), which keeps
 * the pre-Phase 7 behaviour there. Inside the shell the real flags always win.
 */
export const ALL_CAPABILITIES: SportCapabilities = withEvery(true);

/** True when any flag is on (the athlete has at least one sport with extra screens). */
export function hasAnyCapability(capabilities: SportCapabilities): boolean {
  return CAPABILITY_KEYS.some((key) => capabilities[key]);
}
