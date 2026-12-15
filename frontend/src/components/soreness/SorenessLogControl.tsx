"use client";

import { Button } from "@/components/ui";
import { SEVERITY_MAX, SORENESS_KIND_LABELS, areaWithSide, describeRating } from "@/lib/phase3/copy";
import type { SorenessCreateResponse, SorenessEntry, SorenessGuidance } from "@/lib/phase3/types";
import { GuidanceBox } from "./GuidanceBox";

type SorenessLogControlProps = {
  /** Opens the entry sheet. */
  onOpen: () => void;
  /**
   * The entry just logged, for the confirmation line and the guidance box. The box shows
   * `guidance_today` (the area as of today) so a back-filled entry that makes the guidance
   * apply now shows it at once; `guidance` (as of the entry's date) is the fallback.
   */
  lastLogged: SorenessEntry | SorenessCreateResponse | null;
  disabled?: boolean;
};

export const LOG_SORENESS_LABEL = "Log soreness or pain";

/** What an entry is about: its body area and side ("Knee, left"); an older entry's region name without an area. */
export function entryPlace(entry: Pick<SorenessEntry, "area_name" | "region_name" | "side">): string {
  return areaWithSide(entry.area_name ?? entry.region_name, entry.side);
}

/** "Logged pain 8 of 10 for Shoulder, right." */
export function describeLogged(entry: SorenessEntry): string {
  return `Logged ${SORENESS_KIND_LABELS[entry.kind].toLowerCase()} ${describeRating(entry.severity, SEVERITY_MAX)} for ${entryPlace(entry)}.`;
}

/** The guidance to show after a save: as of today when the API sent it, else as of the entry's date. */
export function guidanceNow(entry: SorenessEntry | SorenessCreateResponse): SorenessGuidance {
  return "guidance_today" in entry && entry.guidance_today ? entry.guidance_today : entry.guidance;
}

/**
 * The pain log's entry point: the "Log soreness or pain" button that opens the sheet (a list
 * of body areas; nothing is tapped on the muscle picture), and after a save the confirmation
 * plus the API's guidance with its reasons when it applies.
 */
export function SorenessLogControl({ onOpen, lastLogged, disabled = false }: SorenessLogControlProps) {
  return (
    <div className="flex flex-col gap-2" data-testid="soreness-log-control">
      <div>
        <Button variant="secondary" onClick={onOpen} disabled={disabled}>
          {LOG_SORENESS_LABEL}
        </Button>
      </div>
      {lastLogged ? (
        <p role="status" className="text-sm" data-testid="soreness-logged">
          {describeLogged(lastLogged)}
        </p>
      ) : null}
      {lastLogged ? <GuidanceBox guidance={guidanceNow(lastLogged)} regionName={entryPlace(lastLogged)} /> : null}
    </div>
  );
}
