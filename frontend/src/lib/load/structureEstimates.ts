/**
 * The Detailed body's muscles (docs/DESIGN.md section 16.20, which replaces the per-structure
 * estimates of 16.13; maths in docs/LOAD_MODEL.md sections 6.17 and 13.7). Since engine 0.8.0 a
 * structure is shaded by its muscle group: every muscle of a group shares the group's level,
 * colour and percentage (the group's muscular value over the athlete's own highest group in the
 * shown week or the logged weeks among the 4 before it, `WeeklySummary.muscle_view`). The
 * per-muscle split is still computed and stored by the engine (`structures[].display: "group"`),
 * but no per-muscle number or shade is shown: it has not been reviewed by a sport scientist.
 *
 * Tendons, fascia and ligaments in the model are named and never shaded: the muscle estimate
 * describes muscle only. They are described by counts under "Joints, tendons and bone".
 */
import type { Source } from "@/lib/api/types";
import { LOAD_LEVEL_LABELS, type LoadLevel } from "./levels";
import { formatShare } from "./reference";
import type { RegionValue } from "./regionValues";
import { regionName } from "./regions";
import { STRUCTURES, type StructureInfo, type StructureKind } from "./structures";

/** A region's name without its bracketed note: "Knee (incl. patellar tendon)" -> "Knee". */
export function regionPlainName(regionId: string): string {
  return regionName(regionId).replace(/\s*\(.*\)$/, "");
}

export type StructureValue = StructureInfo & {
  /** The muscle group's plain name (`regionPlainName`). */
  regionName: string;
  /** True for a muscle whose group has an estimate this week: it takes the group's shade. */
  hasEstimate: boolean;
  /** False for a tendon, fascia or ligament: never shaded, whatever its group's estimate. */
  shadeable: boolean;
  /** The group's share of the muscle reference, 0..1 (0 when not shaded). */
  share: number;
  /** The group's level. */
  level: LoadLevel;
  /** The group's confidence; null when not shaded. Never dropped when there is one (CLAUDE.md rule 3). */
  confidence: number | null;
  source: Source | null;
};

export type StructureScale = {
  /** Every structure of the catalogue, in the model's drawing order. */
  values: StructureValue[];
  byId: ReadonlyMap<string, StructureValue>;
  /** The muscle groups, largest first (`rankRegions` over the muscle view). */
  groups: readonly RegionValue[];
  /** Earlier logged weeks behind the reference; 0 = none; null = the API sent no reference. */
  weeks: number | null;
  /** False when no muscle group has an estimate this week. */
  any: boolean;
};

/**
 * Every catalogue structure with its group's share and level for one week. `groups` is
 * `rankRegions` over `muscleWeek(week)`; `source` is the muscle view's.
 */
export function rankStructures(groups: readonly RegionValue[] | null | undefined, source: Source | null = null): StructureScale {
  const rows = groups ?? [];
  const byGroup = new Map(rows.map((row) => [row.id, row]));
  const values = STRUCTURES.map((info): StructureValue => {
    const group = byGroup.get(info.region);
    const shadeable = info.kind === "muscle";
    const shaded = shadeable && group !== undefined && group.value > 0;
    return {
      ...info,
      regionName: regionPlainName(info.region),
      hasEstimate: shaded,
      shadeable,
      share: shaded ? group.share : 0,
      level: shaded ? group.level : "rest",
      confidence: shaded ? group.region.confidence : null,
      source: shaded ? source : null,
    };
  });
  return {
    values,
    byId: new Map(values.map((value) => [value.id, value])),
    groups: rows,
    weeks: rows[0]?.referenceWeeks ?? null,
    any: rows.some((row) => row.value > 0),
  };
}

/** A group's structures in the model's order: muscles first, then tendons, fascia and ligaments. */
export function structuresOfRegion(values: readonly StructureValue[], regionId: string): StructureValue[] {
  const mine = values.filter((value) => value.region === regionId);
  return [...mine.filter((value) => value.shadeable), ...mine.filter((value) => !value.shadeable)];
}

/** The muscle groups with the largest estimates this week, largest first. */
export function topGroups(groups: readonly RegionValue[], limit = 6): RegionValue[] {
  return groups.filter((row) => row.value > 0).slice(0, limit);
}

/** The region ids that have structures, in the order given (the app's body order). */
export function regionsWithStructures(order: readonly string[]): string[] {
  const present = new Set(STRUCTURES.map((info) => info.region));
  return order.filter((id) => present.has(id));
}

export const STRUCTURE_KIND_LABELS: Record<StructureKind, string> = {
  muscle: "Muscle",
  tendon: "Tendon",
  fascia: "Fascia",
  ligament: "Ligament",
};

export const NO_STRUCTURE_ESTIMATE = "no estimate this week";
export const NO_STRUCTURE_ESTIMATE_SHORT = "No estimate";
/** A tendon, fascia or ligament of the model: named, never shaded. */
export const NOT_SHADED = "not shaded";
export const NOT_SHADED_SHORT = "Not shaded";
export const NOT_SHADED_SENTENCE = "Not shaded. The estimate covers muscle only.";
/** Detailed with no muscle estimate at all: the body stays, uncoloured. */
export const NO_STRUCTURE_ESTIMATES_MESSAGE = "No muscle estimates for this week yet.";
/** On the detail of a shape the source model lacks. */
export const DRAWN_STRUCTURE_NOTE = "Shape drawn by Zamor";
/** Wherever the 3D anatomy model is shown (its licence asks for it). */
export const ANATOMY_CREDIT = "3D anatomy: BodyParts3D, © The Database Center for Life Science, CC BY 4.0.";
/** On a muscle's detail: whose shade it wears. */
export const SHADED_BY_GROUP_HEADING = "Shaded as its muscle group";

/** The group's level in words ("High"), or null when the structure is not shaded. */
export function structureLevelWord(value: StructureValue): string | null {
  return value.hasEstimate ? LOAD_LEVEL_LABELS[value.level] : null;
}

/** The group's share, "about 60%" (nearest 5, `formatShare`), or null when not shaded. */
export function structureShareText(value: StructureValue): string | null {
  return value.hasEstimate ? formatShare(value.share) : null;
}

/** The kind, when the name does not already say it ("Iliotibial band" is a fascia; "Achilles tendon" names itself). */
export function structureKindTag(value: Pick<StructureInfo, "kind" | "name">): string | null {
  if (value.kind === "muscle") return null;
  return STRUCTURE_KIND_LABELS[value.kind];
}

/** A region's name inside a sentence: lower case, except a name that is a proper noun. */
export function regionNameInSentence(regionId: string): string {
  const name = regionPlainName(regionId);
  return regionId === "achilles" ? name : name.toLowerCase();
}

/** "Quadriceps: high, about 60%"; a group without an estimate reads "Neck: no estimate this week". */
export function describeGroup(row: Pick<RegionValue, "id" | "value" | "level" | "share">): string {
  const name = regionPlainName(row.id);
  if (row.value <= 0) return `${name}: ${NO_STRUCTURE_ESTIMATE}`;
  return `${name}: ${LOAD_LEVEL_LABELS[row.level].toLowerCase()}, ${formatShare(row.share)}`;
}

/** "High, about 60%" for a group, or null without an estimate. */
export function groupLevelText(row: Pick<RegionValue, "value" | "level" | "share"> | null | undefined): string | null {
  if (!row || row.value <= 0) return null;
  return `${LOAD_LEVEL_LABELS[row.level]}, ${formatShare(row.share)}`;
}

/**
 * The accessible name of one structure. A muscle says whose estimate it wears:
 * "Rectus femoris: shaded as quadriceps, high, about 60%". A muscle whose group has nothing:
 * "Plantaris: no estimate this week". A tendon, fascia or ligament: "Iliotibial band, fascia:
 * not shaded". No AU figure, no per-muscle number, no confidence word (16.10).
 */
export function describeStructure(value: StructureValue): string {
  const says = value.name.toLowerCase().includes(value.kind);
  const name = value.kind === "muscle" || says ? value.name : `${value.name}, ${value.kind}`;
  if (!value.shadeable) return `${name}: ${NOT_SHADED}`;
  if (!value.hasEstimate) return `${name}: ${NO_STRUCTURE_ESTIMATE}`;
  return `${name}: shaded as ${regionNameInSentence(value.region)}, ${LOAD_LEVEL_LABELS[value.level].toLowerCase()}, ${formatShare(value.share)}`;
}

/** The hover text on the 3D body: "Rectus femoris · Quadriceps: High, about 60%". */
export function structureTooltip(value: StructureValue): string {
  if (!value.shadeable) return `${value.name} · ${NOT_SHADED_SHORT}`;
  if (!value.hasEstimate) return `${value.name} · ${NO_STRUCTURE_ESTIMATE_SHORT} this week`;
  return `${value.name} · ${value.regionName}: ${LOAD_LEVEL_LABELS[value.level]}, ${formatShare(value.share)}`;
}

/** The smallest value the viewer colours: a muscle whose group has any estimate is never drawn as "nothing". */
export const SMALLEST_SHOWN_SHARE = 0.04;

/** The viewer's input: structure id -> 0..1 on the load scale (0 = uncoloured), and the hover text per id. */
export function anatomyValues(values: readonly StructureValue[]): { values: Record<string, number>; labels: Record<string, string> } {
  const out: Record<string, number> = {};
  const labels: Record<string, string> = {};
  for (const value of values) {
    out[value.id] = value.hasEstimate ? Math.max(SMALLEST_SHOWN_SHARE, Math.min(1, value.share)) : 0;
    labels[value.id] = structureTooltip(value);
  }
  return { values: out, labels };
}

// ---- Focus: whole body -> region -> one structure -------------------------------------------

export type BodyFocus = {
  /** The region in focus (the screen's `?region=`), or null for the whole body. */
  region: string | null;
  /** The structure in focus; only ever one of `region`'s. */
  structure: string | null;
};

/** The catalogue entry of a structure id. */
export function structureInfo(id: string | null | undefined): StructureInfo | null {
  if (!id) return null;
  return STRUCTURES.find((info) => info.id === id) ?? null;
}

/** A structure stays in focus only while its own region is: a region change from elsewhere (the URL) clears it. */
export function resolveFocus(region: string | null, structure: string | null): BodyFocus {
  const info = structureInfo(structure);
  return { region, structure: info && info.region === region ? info.id : null };
}

/** Choosing a structure puts its region in focus too, so going back passes through the region. */
export function focusOnStructure(id: string): BodyFocus | null {
  const info = structureInfo(id);
  return info ? { region: info.region, structure: info.id } : null;
}

/** One step out: a structure to its region, a region to the whole body, the whole body stays. */
export function backOut(focus: BodyFocus): BodyFocus {
  if (focus.structure) return { region: focus.region, structure: null };
  return { region: null, structure: null };
}
