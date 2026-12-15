"use client";

import { useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { AnatomySide } from "@/lib/body3d/anatomy3d";
import { webglAvailable, type AvatarView } from "@/lib/body3d/avatar3d";
import { SourceBadge } from "@/components/ui";
import { cn } from "@/lib/cn";
import { EXPERT_WEIGHTS_BASIS } from "@/lib/load/basis";
import { confidenceWord } from "@/lib/load/format";
import { LOAD_LEVEL_FILL, LOAD_LEVEL_LABELS } from "@/lib/load/levels";
import { formatShare } from "@/lib/load/reference";
import { BASIS_HEADING, SOURCE_HEADING, SOURCE_NOT_AVAILABLE } from "@/lib/load/method";
import { MAPPED_REGION_IDS, regionName } from "@/lib/load/regions";
import type { Source } from "@/lib/api/types";
import type { RegionValue } from "@/lib/load/regionValues";
import {
  ANATOMY_CREDIT,
  DRAWN_STRUCTURE_NOTE,
  NOT_SHADED_SENTENCE,
  NOT_SHADED_SHORT,
  NO_STRUCTURE_ESTIMATES_MESSAGE,
  NO_STRUCTURE_ESTIMATE_SHORT,
  SHADED_BY_GROUP_HEADING,
  STRUCTURE_KIND_LABELS,
  anatomyValues,
  backOut,
  describeGroup,
  describeStructure,
  focusOnStructure,
  groupLevelText,
  rankStructures,
  regionPlainName,
  regionsWithStructures,
  resolveFocus,
  structureKindTag,
  structureInfo,
  structureLevelWord,
  structureShareText,
  structuresOfRegion,
  topGroups,
  type StructureValue,
} from "@/lib/load/structureEstimates";
import { useHydrated } from "@/lib/useHydrated";
import { useReducedMotion } from "@/lib/useReducedMotion";
import { Anatomy3D, type AnatomyTurn } from "./Anatomy3D";
import { BodyViewTabs, softwareRenderer } from "./Body3D";
import { ScienceLink } from "./ScienceLink";

type AnatomyBodyProps = {
  /**
   * The week's muscle groups, largest first: `rankRegions` over `muscleWeek(week)`. Every muscle
   * of a group takes the group's shade; empty leaves the body uncoloured.
   */
  groups: readonly RegionValue[] | null | undefined;
  /** The muscle view's source (`WeeklySummary.muscle_view.source`). */
  source?: Source | null;
  /** The region in focus (the screen's `?region=`), or null for the whole body. */
  region: string | null;
  /** Zoom to a region, or back out to the whole body (null). The screen keeps the URL in step. */
  onRegionChange: (regionId: string | null) => void;
  /**
   * The drawn figure, shown instead of the 3D body where it cannot run (no WebGL, a software
   * renderer, a slow frame, a failed download) and before the browser has decided.
   */
  fallback: ReactNode;
  /** What the week's region estimates rest on (`describeRegionBasis`). */
  basis?: string;
  /** Play the opening reveal when the 3D body mounts (the switch from Simple). */
  intro?: boolean;
  /** The 3D body has drawn its first frame (the reveal has started). */
  onShown?: () => void;
};

export const STRUCTURES_HEADING = "Muscles";
export const ALL_STRUCTURES_HEADING = "All muscles, by group";
export const TOP_STRUCTURES_LABEL = "Highest this week";
export const WHOLE_BODY_BACK_LABEL = "Whole body";
export const ZOOM_GROUP_LABEL = "Zoom to a muscle group";
export const SKIN_OUTLINE_LABEL = "Skin outline";
export const ANATOMY_FLAT_HINT = "3D view unavailable. Every muscle is listed below by group.";
export const CONFIDENCE_VALUE_HEADING = "Confidence value";
export const NO_ESTIMATE_SENTENCE = "No estimate this week.";
/** Over a group's list of muscles: they are named, and all wear the group's shade. */
export const GROUP_MEMBERS_LABEL = "Muscles in this group share its shade";

export function backToRegionLabel(regionId: string): string {
  return `Back to ${regionPlainName(regionId)}`;
}
export function zoomLabel(regionId: string): string {
  return `Zoom to ${regionPlainName(regionId)}`;
}

const TOO_SLOW_KEY = "zamor-anatomy3d-too-slow";

/** A device that drew the muscles too slowly keeps the drawn figure for the rest of the visit. */
function readTooSlow(): boolean {
  try {
    return typeof window !== "undefined" && window.sessionStorage.getItem(TOO_SLOW_KEY) === "1";
  } catch {
    return false;
  }
}
function rememberTooSlow(): void {
  try {
    window.sessionStorage.setItem(TOO_SLOW_KEY, "1");
  } catch {
    // Private mode: the check simply runs again on the next screen.
  }
}

function capitalise(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
}

const EYEBROW = "font-mono text-[11px] leading-[14px] font-normal tracking-[.08em] text-muted uppercase";
const SMALL = "text-[13px] leading-[18px] text-muted";

/** One muscle group as a row that is a real button: name, bar, level word and share. Zooms to the group. */
function GroupRow({ row, onSelect }: { row: RegionValue; onSelect: (id: string) => void }) {
  const width = Math.round(Math.min(1, row.share) * 100);
  const text = groupLevelText(row);
  return (
    <li>
      <button type="button" aria-label={describeGroup(row)} data-group-id={row.id} data-level={row.value > 0 ? row.level : "none"} onClick={() => onSelect(row.id)} className="app-structure-row">
        <span className="flex min-w-0 flex-1 flex-col gap-1.5">
          <span className="app-structure-name min-w-0 text-[15px] leading-5 font-medium">{regionPlainName(row.id)}</span>
          {/* The bar is the same share as the percentage beside it. */}
          <span className="app-structure-track" aria-hidden="true">
            <span className="app-structure-fill block h-full" style={{ width: `${String(width)}%`, background: LOAD_LEVEL_FILL[row.level] }} />
          </span>
        </span>
        {text ? (
          <span className="flex shrink-0 flex-col items-end gap-0.5 text-right">
            <span className="flex items-center gap-1.5 text-sm font-medium">
              <span aria-hidden="true" className="app-level-tick" style={{ background: LOAD_LEVEL_FILL[row.level] }} />
              {LOAD_LEVEL_LABELS[row.level]}
            </span>
            <span className="font-mono text-[13px] whitespace-nowrap text-muted tabular-nums">{formatShare(row.share)}</span>
          </span>
        ) : (
          <span className="shrink-0 text-[13px] leading-[18px] text-muted">{NO_STRUCTURE_ESTIMATE_SHORT}</span>
        )}
      </button>
    </li>
  );
}

/**
 * One muscle (or tendon, fascia, ligament) of a group as a row that is a real button: its name
 * and kind. No bar, level or number of its own: a muscle wears its group's shade, and a tendon,
 * fascia or ligament is not shaded.
 */
function StructureRow({ value, selected, onSelect }: { value: StructureValue; selected: boolean; onSelect: (id: string) => void }) {
  const tag = structureKindTag(value);
  return (
    <li>
      <button
        type="button"
        aria-label={describeStructure(value)}
        aria-pressed={selected}
        data-structure-id={value.id}
        data-level={value.hasEstimate ? value.level : "none"}
        onClick={() => onSelect(value.id)}
        className="app-structure-row"
      >
        <span className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2">
          <span className="app-structure-name min-w-0 text-[15px] leading-5 font-medium">{value.name}</span>
          {tag ? <span className="font-mono text-[10.5px] tracking-[.08em] text-muted uppercase">{tag}</span> : null}
        </span>
        {value.shadeable ? null : <span className="shrink-0 text-[13px] leading-[18px] text-muted">{NOT_SHADED_SHORT}</span>}
      </button>
    </li>
  );
}

/** The detail of one structure: what it is, the group whose shade it wears, and what that rests on. */
function StructureCard({ value, basis, headingRef }: { value: StructureValue; basis: string; headingRef: React.RefObject<HTMLHeadingElement | null> }) {
  const headingId = useId();
  const share = structureShareText(value);
  return (
    <div role="group" aria-labelledby={headingId} className="app-structure-card flex flex-col gap-3.5" data-testid="structure-card" data-structure-id={value.id}>
      <div className="flex flex-col gap-1.5">
        <p className={EYEBROW}>
          {STRUCTURE_KIND_LABELS[value.kind]} · {value.regionName}
        </p>
        <h4 id={headingId} ref={headingRef} tabIndex={-1} className="text-[22px] leading-7 font-medium tracking-[-0.02em] outline-none">
          {value.name}
        </h4>
      </div>
      {!value.shadeable ? (
        <p data-testid="structure-share">{NOT_SHADED_SENTENCE}</p>
      ) : share ? (
        <div className="flex flex-col gap-1">
          <p className={EYEBROW}>
            {SHADED_BY_GROUP_HEADING}: {value.regionName}
          </p>
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="flex items-center gap-2 text-[15px] leading-5 font-medium" data-testid="structure-level" data-level={value.level}>
              <span aria-hidden="true" className="app-level-tick" style={{ background: LOAD_LEVEL_FILL[value.level] }} />
              {LOAD_LEVEL_LABELS[value.level]}
            </span>
            <span className="app-num2" data-testid="structure-share">
              {capitalise(share)}
            </span>
          </p>
        </div>
      ) : (
        <p data-testid="structure-share">{NO_ESTIMATE_SENTENCE}</p>
      )}
      {value.drawn ? <p className={EYEBROW}>{DRAWN_STRUCTURE_NOTE}</p> : null}
      {value.hasEstimate ? (
        <dl className="app-structure-facts">
          <div>
            <dt>{BASIS_HEADING}</dt>
            <dd>{basis}</dd>
          </div>
          <div>
            <dt>{CONFIDENCE_VALUE_HEADING}</dt>
            <dd>{capitalise(confidenceWord(value.confidence))}</dd>
          </div>
          <div>
            <dt>{SOURCE_HEADING}</dt>
            <dd>{value.source ? <SourceBadge source={value.source} /> : SOURCE_NOT_AVAILABLE}</dd>
          </div>
        </dl>
      ) : null}
      <ScienceLink anchor="muscles-tendons" />
    </div>
  );
}

/**
 * The Detailed body's first layer, "Muscles" (docs/DESIGN.md 16.20, on the frame of 16.13): the
 * anatomy model shaded by muscle group from the muscular estimate only. Every muscle of a group
 * shares the group's shade and is still named; tendons, fascia and ligaments are named and never
 * shaded. Three steps of focus, whole body, one group, one structure; the camera flies between
 * them and the panel follows (the highest groups, the group's muscles, the detail). No explanatory sentences
 * (owner, 2026-12-03): one "How Zamor works" link leads to the method. A "Whole body" control and
 * Escape go back out one step at a time. Where the 3D body cannot run, `fallback` (the drawn
 * figure) takes its place and the rows and the card work the same, so the picture is never the
 * only way to a value; every row prints its level word, so colour is never the only cue.
 *
 * Rendered with `display: contents` (`.app-anatomy`): the Body screen's grid places its pieces.
 */
export function AnatomyBody({ groups, source = null, region, onRegionChange, fallback, basis = EXPERT_WEIGHTS_BASIS, intro = true, onShown }: AnatomyBodyProps) {
  const hydrated = useHydrated();
  const reducedMotion = useReducedMotion();
  const [tooSlow, setTooSlow] = useState(() => readTooSlow());
  const [failed, setFailed] = useState(false);
  // Decided once in the browser; the server and browsers without WebGL get the drawn figure.
  const use3d = useMemo(() => hydrated && !tooSlow && !failed && webglAvailable() && !softwareRenderer(), [hydrated, tooSlow, failed]);

  const [picked, setPicked] = useState<{ id: string; side: AnatomySide | null } | null>(null);
  // A region change from elsewhere (the URL, the region list) drops a structure of another region.
  const [lastRegion, setLastRegion] = useState(region);
  if (lastRegion !== region) {
    setLastRegion(region);
    if (picked && structureInfo(picked.id)?.region !== region) setPicked(null);
  }
  const [turn, setTurn] = useState<AnatomyTurn | null>(null);
  const [skin, setSkin] = useState(true);
  // The full list renders a region's rows only while that region is open (114 rows otherwise).
  const [openGroups, setOpenGroups] = useState<ReadonlySet<string>>(() => new Set());
  const stageRef = useRef<HTMLDivElement>(null);
  const cardHeadingRef = useRef<HTMLHeadingElement>(null);
  const panelHeadingRef = useRef<HTMLHeadingElement>(null);
  const panelId = useId();
  const allHeadingId = useId();

  const scale = useMemo(() => rankStructures(groups, source), [groups, source]);
  const painted = useMemo(() => anatomyValues(scale.values), [scale]);
  const focus = resolveFocus(region, picked?.id ?? null);
  const selected = focus.structure ? (scale.byId.get(focus.structure) ?? null) : null;
  const regionRows = region ? structuresOfRegion(scale.values, region) : [];
  const top = topGroups(scale.groups);
  const focusGroup = focus.region ? (scale.groups.find((row) => row.id === focus.region) ?? null) : null;
  const focusGroupText = groupLevelText(focusGroup);
  const regionIds = regionsWithStructures(MAPPED_REGION_IDS);

  /** After a choice: bring the body into view and move focus to what the panel now shows. */
  function follow(target: "card" | "panel") {
    // After React has rendered the new panel.
    window.setTimeout(() => {
      // Focus first (the browser scrolls to the heading), then settle on the body above it.
      (target === "card" ? cardHeadingRef : panelHeadingRef).current?.focus();
      stageRef.current?.scrollIntoView?.({ block: "nearest", behavior: reducedMotion ? "auto" : "smooth" });
    }, 0);
  }

  function selectStructure(id: string, side: AnatomySide | null = null) {
    const next = focusOnStructure(id);
    if (!next) return;
    setPicked({ id: next.structure ?? id, side });
    if (next.region !== region) onRegionChange(next.region);
    follow("card");
  }

  function stepBack() {
    if (!focus.region && !focus.structure) return;
    const next = backOut(focus);
    setPicked(null);
    if (next.region !== region) onRegionChange(next.region);
    follow("panel");
  }

  function zoomTo(regionId: string) {
    setPicked(null);
    onRegionChange(region === regionId ? null : regionId);
    follow("panel");
  }

  /** A tap on the 3D body (or Escape on its canvas, which arrives as null). */
  function handlePick(id: string | null, side: AnatomySide | null) {
    if (id === null) {
      stepBack();
      return;
    }
    const next = focusOnStructure(id);
    if (!next) return;
    selectStructure(id, side);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    // The canvas handles its own Escape: the viewer reports it through `handlePick(null)`.
    if (event.key !== "Escape" || (event.target as HTMLElement).tagName === "CANVAS") return;
    if (!focus.region && !focus.structure) return;
    event.preventDefault();
    stepBack();
  }

  const backControl =
    focus.region || focus.structure ? (
      <button type="button" onClick={stepBack} className="app-anatomy-back" data-testid="anatomy-back">
        <span aria-hidden="true">&larr;</span> {focus.structure && focus.region ? backToRegionLabel(focus.region) : WHOLE_BODY_BACK_LABEL}
      </button>
    ) : null;

  return (
    <div className="app-anatomy" data-testid="anatomy-body" data-figure={use3d ? "3d" : "drawn"} onKeyDown={handleKeyDown}>
      {use3d ? (
        <BodyViewTabs view={(turn?.view ?? "front") as AvatarView} onChange={(view) => setTurn((current) => ({ view: view as AnatomyTurn["view"], turn: (current?.turn ?? 0) + 1 }))} />
      ) : null}

      {use3d ? (
        <div ref={stageRef} className="app-body-stage app-anatomy-stage">
          <Anatomy3D
            values={painted.values}
            labels={painted.labels}
            region={focus.region}
            structure={focus.structure}
            side={picked?.side ?? null}
            turn={turn}
            skin={skin}
            reducedMotion={reducedMotion}
            intro={intro}
            onPick={handlePick}
            onTooSlow={() => {
              rememberTooSlow();
              setTooSlow(true);
            }}
            onFailed={() => setFailed(true)}
            onReady={onShown}
          />
          {backControl ? <div className="app-anatomy-overlay-top">{backControl}</div> : null}
          {/* What the camera is on, in words on the picture; the panel says the same to everyone. */}
          {selected || focus.region ? (
            <p className="app-anatomy-caption" aria-hidden="true">
              <span className="font-medium text-foreground">{selected ? selected.name : regionPlainName(focus.region ?? "")}</span>
              {selected ? (
                <span>
                  {!selected.shadeable
                    ? NOT_SHADED_SHORT
                    : structureLevelWord(selected) && structureShareText(selected)
                      ? `${selected.regionName}: ${structureLevelWord(selected) ?? ""} · ${structureShareText(selected) ?? ""}`
                      : NO_STRUCTURE_ESTIMATE_SHORT}
                </span>
              ) : null}
            </p>
          ) : null}
        </div>
      ) : (
        <div ref={stageRef} className="contents">
          {fallback}
        </div>
      )}

      <div className="app-anatomy-tools flex flex-col gap-3">
        {use3d ? (
          <>
            {/* The heat scale: the body's own colours, low to high. */}
            <div className="flex items-center gap-3 font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase" aria-hidden="true">
              <span>Low</span>
              <span className="app-heat-scale flex-1" />
              <span>High</span>
            </div>
            <button type="button" role="switch" aria-checked={skin} onClick={() => setSkin((value) => !value)} className="flex min-h-11 items-center justify-between gap-3 self-stretch text-left">
              <span className="text-[15px] leading-5 font-medium">{SKIN_OUTLINE_LABEL}</span>
              <span aria-hidden="true" className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">{skin ? "On" : "Off"}</span>
            </button>
          </>
        ) : null}
        <div role="group" aria-label={ZOOM_GROUP_LABEL} className="flex flex-col gap-2">
          <p className={EYEBROW} aria-hidden="true">
            {ZOOM_GROUP_LABEL}
          </p>
          <div className="app-zoom-list scrollbar-none">
            {regionIds.map((id) => (
              <button key={id} type="button" aria-pressed={region === id} aria-label={zoomLabel(id)} onClick={() => zoomTo(id)} className="app-zoom-link" data-zoom-region={id}>
                {regionPlainName(id)}
              </button>
            ))}
          </div>
        </div>
      </div>

      <section id={panelId} aria-label={STRUCTURES_HEADING} className="app-anatomy-panel flex flex-col gap-3" data-testid="structure-panel" data-focus={selected ? "structure" : focus.region ? "region" : "body"}>
        {use3d ? null : backControl}
        {selected ? (
          <StructureCard value={selected} basis={basis} headingRef={cardHeadingRef} />
        ) : focus.region ? (
          <>
            <div className="flex flex-col gap-1.5">
              <p className={EYEBROW}>{STRUCTURES_HEADING}</p>
              <h3 ref={panelHeadingRef} tabIndex={-1} className="text-[22px] leading-7 font-medium tracking-[-0.02em] outline-none">
                {regionPlainName(focus.region)}
              </h3>
            </div>
            {scale.any ? null : <p className={SMALL}>{NO_STRUCTURE_ESTIMATES_MESSAGE}</p>}
            {/* The group's own level and share: the one estimate every muscle below wears. */}
            {focusGroupText && focusGroup ? (
              <p className="flex items-center gap-2 text-[15px] leading-5 font-medium" data-testid="group-level" data-level={focusGroup.level}>
                <span aria-hidden="true" className="app-level-tick" style={{ background: LOAD_LEVEL_FILL[focusGroup.level] }} />
                {focusGroupText}
              </p>
            ) : scale.any ? (
              <p className={SMALL} data-testid="group-level">
                {NO_ESTIMATE_SENTENCE}
              </p>
            ) : null}
            <p className={EYEBROW}>{GROUP_MEMBERS_LABEL}</p>
            <ol className="flex flex-col" aria-label={`${STRUCTURES_HEADING}: ${regionPlainName(focus.region)}`}>
              {regionRows.map((value) => (
                <StructureRow key={value.id} value={value} selected={false} onSelect={selectStructure} />
              ))}
            </ol>
          </>
        ) : (
          <>
            <h3 ref={panelHeadingRef} tabIndex={-1} className={cn(EYEBROW, "outline-none")}>
              {STRUCTURES_HEADING}
            </h3>
            {scale.any ? (
              <>
                <p className="text-[15px] leading-5 font-medium">{TOP_STRUCTURES_LABEL}</p>
                <ol className="flex flex-col" aria-label={TOP_STRUCTURES_LABEL}>
                  {top.map((row) => (
                    <GroupRow key={row.id} row={row} onSelect={zoomTo} />
                  ))}
                </ol>
              </>
            ) : (
              <p data-testid="no-structure-estimates">{NO_STRUCTURE_ESTIMATES_MESSAGE}</p>
            )}
          </>
        )}
      </section>

      <div className="app-anatomy-notes flex flex-col gap-2">
        {!use3d && hydrated ? <p className={SMALL}>{ANATOMY_FLAT_HINT}</p> : null}
        {/* The method and its limits (no validated split exists) are on the Science page. */}
        <ScienceLink anchor="muscles-tendons" />
        {use3d ? (
          <p className="text-xs leading-4 text-muted" data-testid="anatomy-credit">
            {ANATOMY_CREDIT}
          </p>
        ) : null}
      </div>

      <section aria-labelledby={allHeadingId} className="app-anatomy-all flex flex-col">
        <h3 id={allHeadingId} className="pb-2 text-lg font-bold">
          {ALL_STRUCTURES_HEADING}
        </h3>
        {regionIds.map((id) => {
          const list = structuresOfRegion(scale.values, id);
          const open = openGroups.has(id);
          return (
            <details
              key={id}
              className="app-disclosure"
              data-structure-group={id}
              open={open}
              onToggle={(event) => {
                const isOpen = event.currentTarget.open;
                setOpenGroups((current) => {
                  if (current.has(id) === isOpen) return current;
                  const next = new Set(current);
                  if (isOpen) next.add(id);
                  else next.delete(id);
                  return next;
                });
              }}
            >
              <summary>
                <span>
                  {regionName(id)} <span className="font-mono text-[13px] font-normal text-muted">{list.length}</span>
                </span>
              </summary>
              {open ? (
                <ul className="flex flex-col" aria-label={`${regionPlainName(id)}: ${STRUCTURES_HEADING.toLowerCase()}`}>
                  {list.map((value) => (
                    <StructureRow key={value.id} value={value} selected={focus.structure === value.id} onSelect={selectStructure} />
                  ))}
                </ul>
              ) : null}
            </details>
          );
        })}
      </section>
    </div>
  );
}
