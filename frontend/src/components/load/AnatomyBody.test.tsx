import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { BANNED_WORDING } from "@/test/wording";
import { ANATOMY_CREDIT, DRAWN_STRUCTURE_NOTE, NOT_SHADED_SENTENCE, NO_STRUCTURE_ESTIMATES_MESSAGE, SHADED_BY_GROUP_HEADING } from "@/lib/load/structureEstimates";
import type { RegionValue } from "@/lib/load/regionValues";
import { muscleGroupsWith } from "@/test/muscleGroups";
import { SCIENCE_LINK_LABEL } from "@/lib/load/method";
import { STRUCTURES } from "@/lib/load/structures";

/** Every "How Zamor works" link of the Detailed body leads to the muscles-and-tendons section; there is at least one. */
function expectScienceLink() {
  const links = screen.getAllByRole("link", { name: SCIENCE_LINK_LABEL });
  expect(links.length).toBeGreaterThan(0);
  for (const link of links) expect(link).toHaveAttribute("href", "/science#muscles-tendons");
}

type MountOptions = {
  onSelect?: (id: string | null, side: "left" | "right" | null) => void;
  reducedMotion?: boolean;
  intro?: boolean;
};

const anatomy = {
  structures: [],
  setValues: vi.fn(),
  select: vi.fn(),
  focusRegion: vi.fn(),
  view: vi.fn(),
  setLayers: vi.fn(),
  reset: vi.fn(),
  snapshot: vi.fn(() => ""),
  settle: vi.fn(),
  destroy: vi.fn(),
};
let mountOptions: MountOptions | undefined;
let mountFails = false;
let webgl = true;

// The real viewer needs a GPU and the model file, so the module is replaced by a recorder: these
// tests check what the screen asks of the viewer, never what the viewer draws.
vi.mock("@/lib/body3d/anatomy3d", () => ({
  mountAnatomy: vi.fn((_host: HTMLElement, options: MountOptions) => {
    mountOptions = options;
    return mountFails ? Promise.reject(new Error("no model")) : Promise.resolve(anatomy);
  }),
}));
vi.mock("@/lib/body3d/avatar3d", () => ({ webglAvailable: () => webgl }));

import { mountAnatomy } from "@/lib/body3d/anatomy3d";
import * as anatomyBodyModule from "./AnatomyBody";
import {
  ALL_STRUCTURES_HEADING,
  ANATOMY_FLAT_HINT,
  AnatomyBody,
  CONFIDENCE_VALUE_HEADING,
  GROUP_MEMBERS_LABEL,
  NO_ESTIMATE_SENTENCE,
  SKIN_OUTLINE_LABEL,
  STRUCTURES_HEADING,
  TOP_STRUCTURES_LABEL,
  WHOLE_BODY_BACK_LABEL,
  ZOOM_GROUP_LABEL,
} from "./AnatomyBody";

/**
 * The week's muscle groups (engine 0.8.0, docs/DESIGN.md 16.20): the muscular value per group on
 * a reference of 100. The knee group has one muscle (popliteus) beside two tendons and a fascia.
 */
const GROUPS = muscleGroupsWith({ knee: 80, quadriceps: 62, hamstrings: 45, hip_flexors: 20, neck: 1 }, { reference: 100, weeks: 4 });
const LEVEL_WORDS = /\b(Very high|High|Moderate|Low)\b/;
const BASIS = "From expert-set weights · 3 of 4 activities matched";

type HarnessProps = {
  groups?: RegionValue[] | null;
  initialRegion?: string | null;
  onRegion?: (regionId: string | null) => void;
};

/** Plays the screen: the region lives outside the component (the URL) and comes back as a prop. */
function Harness({ groups = GROUPS, initialRegion = null, onRegion }: HarnessProps) {
  const [region, setRegion] = useState<string | null>(initialRegion);
  return (
    <main>
      <AnatomyBody
        groups={groups}
        source="ai_estimated"
        region={region}
        onRegionChange={(next) => {
          onRegion?.(next);
          setRegion(next);
        }}
        basis={BASIS}
        fallback={<div data-testid="drawn-figure" />}
      />
    </main>
  );
}

async function ready() {
  await waitFor(() => expect(anatomy.setValues).toHaveBeenCalled());
}
const panel = () => screen.getByRole("region", { name: STRUCTURES_HEADING });

describe("AnatomyBody (the Detailed body)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    anatomy.snapshot.mockImplementation(() => "");
    mountOptions = undefined;
    mountFails = false;
    webgl = true;
    window.sessionStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    Reflect.deleteProperty(window, "matchMedia");
  });

  it("mounts the 3D muscles with the opening reveal and colours every muscle by its group's share of the reference", async () => {
    render(<Harness />);
    await ready();
    expect(screen.getByTestId("anatomy-body")).toHaveAttribute("data-figure", "3d");
    expect(screen.queryByTestId("drawn-figure")).toBeNull();
    expect(mountOptions).toMatchObject({ intro: true, reducedMotion: false });

    const [values, labels] = anatomy.setValues.mock.calls.at(-1) as [Record<string, number>, Record<string, string>];
    expect(Object.keys(values)).toHaveLength(STRUCTURES.length);
    // Every muscle of a group wears the group's shade; a tendon or fascia of a shaded group stays uncoloured.
    for (const id of ["rectus_femoris", "vastus_lateralis", "vastus_medialis", "vastus_intermedius"]) expect(values[id]).toBeCloseTo(0.62);
    expect(values.popliteus).toBeCloseTo(0.8);
    expect(values.patellar_tendon).toBe(0);
    expect(values.iliotibial_band).toBe(0);
    expect(values.soleus).toBe(0);
    expect(labels.rectus_femoris).toBe("Rectus femoris · Quadriceps: High, about 60%");
    expect(labels.patellar_tendon).toBe("Patellar tendon · Not shaded");
    expect(Object.values(labels).some((label) => /\bAU\b/.test(label))).toBe(false);

    // 2026-12-03: no method sentence or hint under the body; one link to the Science page, and the model's credit.
    expectScienceLink();
    expect(screen.queryByText(/No validated method exists/)).toBeNull();
    expect(screen.queryByText(/Drag to turn the body/)).toBeNull();
    expect(screen.getByText(ANATOMY_CREDIT)).toBeInTheDocument();
  });

  it("lists the highest muscle groups for the whole body, each a button named with its level and share", async () => {
    const onRegion = vi.fn();
    const user = userEvent.setup();
    render(<Harness onRegion={onRegion} />);
    await ready();
    expect(within(panel()).getByRole("heading", { name: "Muscles" })).toBeInTheDocument();
    const top = within(panel()).getByRole("list", { name: TOP_STRUCTURES_LABEL });
    const buttons = within(top).getAllByRole("button");
    expect(buttons.map((button) => button.getAttribute("aria-label"))).toEqual([
      "Knee: very high, about 80%",
      "Quadriceps: high, about 60%",
      "Hamstrings: moderate, about 45%",
      "Hip flexors: low, about 20%",
      "Neck: low, under 5%",
    ]);
    expect(buttons.map((button) => button.dataset.groupId)).toEqual(["knee", "quadriceps", "hamstrings", "hip_flexors", "neck"]);
    // Groups, not structures: no muscle or tendon is ranked on its own (engine 0.8.0).
    expect(top.querySelector("[data-structure-id]")).toBeNull();
    expect(within(top).queryByTestId("structure-region")).toBeNull();
    expect(top).not.toHaveTextContent(/Patellar tendon|Rectus femoris/);
    expect(within(panel()).queryByText(/largest estimates of/)).toBeNull();
    expect(within(panel()).queryByTestId("across-regions-note")).toBeNull();
    expect(panel()).not.toHaveTextContent(/rounded to the nearest 5/);
    // Colour is never the only cue: the level word and the share are printed on the row.
    const first = buttons[0] as HTMLElement;
    expect(first).toHaveTextContent("Knee");
    expect(first).toHaveTextContent("Very high");
    expect(first).toHaveTextContent("about 80%");
    expect(first).toHaveAttribute("data-level", "very_high");
    expect(panel()).not.toHaveTextContent(/\bAU\b/);

    // A group row zooms to its group.
    await user.click(buttons[1] as HTMLElement);
    expect(onRegion).toHaveBeenLastCalledWith("quadriceps");
    expect(panel()).toHaveAttribute("data-focus", "region");
    expect(within(panel()).getByRole("heading", { name: "Quadriceps" })).toBeInTheDocument();
  });

  it("lists at most six groups, largest first, and never one without an estimate", async () => {
    const groups = muscleGroupsWith({ knee: 80, quadriceps: 62, hamstrings: 45, hip_flexors: 20, neck: 1, calves: 70, chest: 30, lumbar: 10 }, { reference: 100 });
    render(<Harness groups={groups} />);
    await ready();
    const top = within(panel()).getByRole("list", { name: TOP_STRUCTURES_LABEL });
    expect([...top.querySelectorAll<HTMLElement>("[data-group-id]")].map((button) => button.dataset.groupId)).toEqual(["knee", "calves", "quadriceps", "hamstrings", "chest", "hip_flexors"]);
  });

  it("zooms to a muscle group, says its level once, lists its muscles by name, flies to one and backs out one step at a time", async () => {
    const onRegion = vi.fn();
    const user = userEvent.setup();
    render(<Harness onRegion={onRegion} />);
    await ready();
    expect(screen.queryByTestId("anatomy-back")).toBeNull();

    // Whole body -> region.
    await user.click(within(screen.getByRole("group", { name: ZOOM_GROUP_LABEL })).getByRole("button", { name: "Zoom to Quadriceps" }));
    expect(onRegion).toHaveBeenLastCalledWith("quadriceps");
    await waitFor(() => expect(anatomy.focusRegion).toHaveBeenLastCalledWith("quadriceps"));
    expect(panel()).toHaveAttribute("data-focus", "region");
    const rows = within(within(panel()).getByRole("list", { name: `${STRUCTURES_HEADING}: Quadriceps` })).getAllByRole("button");
    // The group's level and share are said once; every muscle below is named and wears that shade.
    const groupLevel = within(panel()).getByTestId("group-level");
    expect(groupLevel).toHaveTextContent(/^High, about 60%$/);
    expect(groupLevel).toHaveAttribute("data-level", "high");
    expect(within(panel()).getByText(GROUP_MEMBERS_LABEL)).toBeInTheDocument();
    expect(rows.map((button) => button.getAttribute("aria-label"))).toEqual([
      "Rectus femoris: shaded as quadriceps, high, about 60%",
      "Vastus lateralis: shaded as quadriceps, high, about 60%",
      "Vastus medialis: shaded as quadriceps, high, about 60%",
      "Vastus intermedius: shaded as quadriceps, high, about 60%",
    ]);
    // Name-only rows: no bar, level word or number per muscle.
    expect(rows.map((button) => button.textContent)).toEqual(["Rectus femoris", "Vastus lateralis", "Vastus medialis", "Vastus intermedius"]);
    for (const button of rows) {
      expect(button.querySelector(".app-structure-track, .app-structure-fill, .app-level-tick")).toBeNull();
      expect(button.textContent).not.toMatch(/%/);
      expect(button.textContent).not.toMatch(LEVEL_WORDS);
    }
    expect(screen.getByRole("button", { name: WHOLE_BODY_BACK_LABEL })).toBeInTheDocument();

    // Region -> one muscle: the camera is asked to fly to it and the card says everything about it.
    anatomy.select.mockClear();
    await user.click(rows[0] as HTMLElement);
    await waitFor(() => expect(anatomy.select).toHaveBeenLastCalledWith("rectus_femoris", undefined));
    expect(onRegion).toHaveBeenCalledTimes(1);
    const card = within(panel()).getByRole("group", { name: "Rectus femoris" });
    expect(card).toHaveTextContent("Muscle · Quadriceps");
    expect(within(card).getByText("High")).toHaveAttribute("data-level", "high");
    expect(within(card).getByTestId("structure-share")).toHaveTextContent("About 60%");
    // The estimate is its group's: said so, with no share of the region of its own.
    expect(card).toHaveTextContent(`${SHADED_BY_GROUP_HEADING}: Quadriceps`);
    expect(card).not.toHaveTextContent(/of the quadriceps estimate|Share of its region/i);
    expect(card.textContent?.match(/%/g)).toHaveLength(1);
    // CLAUDE.md rule 3: what it rests on, its confidence and its source; the method is on the Science page.
    expect(card).not.toHaveTextContent(/split between the region's muscles and tendons/);
    expect(card).not.toHaveTextContent(/has not been (reviewed|validated)/);
    expect(within(card).getByRole("link", { name: SCIENCE_LINK_LABEL })).toHaveAttribute("href", "/science#muscles-tendons");
    expect(card).toHaveTextContent(BASIS);
    expect(within(card).getByText(CONFIDENCE_VALUE_HEADING).nextElementSibling).toHaveTextContent(/^Low confidence/);
    expect(card).toHaveTextContent("Filled in by AI");
    // The link to how the estimates are made stays under the body, card open or not.
    expectScienceLink();
    expect(card).not.toHaveTextContent(DRAWN_STRUCTURE_NOTE);
    expect(card).not.toHaveTextContent(/\bAU\b/);
    await waitFor(() => expect(within(card).getByRole("heading", { name: "Rectus femoris" })).toHaveFocus());

    // Muscle -> region (the control names where it leads).
    anatomy.focusRegion.mockClear();
    await user.click(screen.getByRole("button", { name: "Back to Quadriceps" }));
    expect(panel()).toHaveAttribute("data-focus", "region");
    await waitFor(() => expect(anatomy.focusRegion).toHaveBeenLastCalledWith("quadriceps"));
    expect(onRegion).toHaveBeenCalledTimes(1);

    // Region -> whole body.
    await user.click(screen.getByRole("button", { name: WHOLE_BODY_BACK_LABEL }));
    expect(onRegion).toHaveBeenLastCalledWith(null);
    expect(panel()).toHaveAttribute("data-focus", "body");
    await waitFor(() => expect(anatomy.focusRegion).toHaveBeenLastCalledWith(null));
    expect(screen.queryByTestId("anatomy-back")).toBeNull();
  });

  it("Escape goes back out one step at a time", async () => {
    const onRegion = vi.fn();
    const user = userEvent.setup();
    render(<Harness initialRegion="knee" onRegion={onRegion} />);
    await ready();
    await user.click(within(panel()).getByRole("button", { name: /^Patellar tendon:/ }));
    expect(panel()).toHaveAttribute("data-focus", "structure");

    await user.keyboard("{Escape}");
    expect(panel()).toHaveAttribute("data-focus", "region");
    expect(onRegion).not.toHaveBeenCalled();
    await user.keyboard("{Escape}");
    expect(onRegion).toHaveBeenLastCalledWith(null);
    expect(panel()).toHaveAttribute("data-focus", "body");
    // Nothing further out: Escape is left alone.
    onRegion.mockClear();
    await user.keyboard("{Escape}");
    expect(onRegion).not.toHaveBeenCalled();
  });

  it("a tap on a muscle of the 3D body selects it with its side and puts its region in focus; a tap on empty space steps back", async () => {
    const onRegion = vi.fn();
    render(<Harness onRegion={onRegion} />);
    await ready();

    act(() => mountOptions?.onSelect?.("patellar_tendon", "right"));
    expect(onRegion).toHaveBeenLastCalledWith("knee");
    await waitFor(() => expect(anatomy.select).toHaveBeenLastCalledWith("patellar_tendon", "right"));
    expect(anatomy.focusRegion).toHaveBeenLastCalledWith("knee");
    const card = within(panel()).getByRole("group", { name: "Patellar tendon" });
    expect(card).toHaveTextContent("Tendon · Knee");
    // A tendon is never shaded, though its group is at 80%: no level, no share, nothing to rest a number on.
    expect(within(card).getByTestId("structure-share")).toHaveTextContent(NOT_SHADED_SENTENCE);
    expect(within(card).queryByTestId("structure-level")).toBeNull();
    expect(card).not.toHaveTextContent(/%/);
    expect(card).not.toHaveTextContent(SHADED_BY_GROUP_HEADING);
    expect(within(card).queryByText(CONFIDENCE_VALUE_HEADING)).toBeNull();
    // One of the five shapes Zamor drew itself says so.
    expect(card).toHaveTextContent(DRAWN_STRUCTURE_NOTE);

    // The viewer reports empty space, the selected structure again and its own Escape as null.
    act(() => mountOptions?.onSelect?.(null, null));
    expect(panel()).toHaveAttribute("data-focus", "region");
    act(() => mountOptions?.onSelect?.(null, null));
    expect(onRegion).toHaveBeenLastCalledWith(null);
    expect(panel()).toHaveAttribute("data-focus", "body");
    // An id the catalogue does not have selects nothing.
    onRegion.mockClear();
    act(() => mountOptions?.onSelect?.("not_in_the_model", "left"));
    expect(onRegion).not.toHaveBeenCalled();
  });

  it("drops the selected muscle when another region comes into focus from outside", async () => {
    const user = userEvent.setup();
    render(<Harness initialRegion="quadriceps" />);
    await ready();
    await user.click(within(panel()).getByRole("button", { name: /^Rectus femoris:/ }));
    expect(panel()).toHaveAttribute("data-focus", "structure");
    await user.click(screen.getByRole("button", { name: "Zoom to Knee" }));
    expect(panel()).toHaveAttribute("data-focus", "region");
    expect(within(panel()).getByRole("heading", { name: "Knee" })).toBeInTheDocument();
  });

  it("turns the body with Front / Back / Left / Right and switches the skin outline", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await ready();
    // The body opens on its own three-quarter view: nothing is turned until a side is chosen.
    expect(anatomy.view).not.toHaveBeenCalled();
    const tabs = screen.getByRole("group", { name: "Turn the body" });
    await user.click(within(tabs).getByRole("button", { name: "Back" }));
    expect(anatomy.view).toHaveBeenLastCalledWith("back");
    expect(within(tabs).getByRole("button", { name: "Back" })).toHaveAttribute("aria-pressed", "true");
    // The same side again turns the body back to it after a drag.
    await user.click(within(tabs).getByRole("button", { name: "Back" }));
    expect(anatomy.view).toHaveBeenCalledTimes(2);

    const skin = screen.getByRole("switch", { name: SKIN_OUTLINE_LABEL });
    expect(skin).toHaveAttribute("aria-checked", "true");
    expect(anatomy.setLayers).toHaveBeenLastCalledWith({ skin: true });
    await user.click(skin);
    expect(skin).toHaveAttribute("aria-checked", "false");
    expect(anatomy.setLayers).toHaveBeenLastCalledWith({ skin: false });
  });

  it("asks for no motion at all when the device prefers reduced motion", async () => {
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      value: (query: string) => ({ matches: query.includes("reduce"), media: query, addEventListener: () => undefined, removeEventListener: () => undefined }),
    });
    render(<Harness />);
    await ready();
    expect(mountOptions).toMatchObject({ reducedMotion: true, intro: false });
  });

  it("has every muscle in the full list, by group, with the tendons named and not shaded, reachable by keyboard", async () => {
    const user = userEvent.setup();
    const { container } = render(<Harness />);
    await ready();
    const all = screen.getByRole("region", { name: ALL_STRUCTURES_HEADING });
    const groups = all.querySelectorAll("details[data-structure-group]");
    expect(groups).toHaveLength(21);

    // Open every group: 114 rows, each a button with a name; nothing is left out.
    for (const group of groups) {
      const summary = group.querySelector("summary");
      if (!summary) throw new Error("summary");
      act(() => {
        (group as HTMLDetailsElement).open = true;
        group.dispatchEvent(new Event("toggle"));
      });
    }
    const buttons = await waitFor(() => {
      const found = all.querySelectorAll<HTMLButtonElement>("button[data-structure-id]");
      expect(found).toHaveLength(STRUCTURES.length);
      return found;
    });
    expect(new Set([...buttons].map((button) => button.dataset.structureId)).size).toBe(STRUCTURES.length);
    for (const button of buttons) {
      expect(button.getAttribute("aria-label")).toMatch(/: (shaded as [^,]+, (low|moderate|high|very high), (about \d+%|under 5%)|no estimate this week|not shaded)$/);
      // Name-only rows: a muscle has no level or number of its own; a non-muscle says "Not shaded".
      expect(button.textContent).not.toMatch(/%/);
      expect(button.textContent).not.toMatch(LEVEL_WORDS);
      expect(button.querySelector(".app-structure-track")).toBeNull();
    }
    expect(within(all).getByRole("heading", { name: "All muscles, by group" })).toBeInTheDocument();
    expect(within(all).getByRole("button", { name: "Soleus: no estimate this week" }).textContent).toBe("Soleus");
    expect(within(all).getByRole("button", { name: "Rectus femoris: shaded as quadriceps, high, about 60%" }).textContent).toBe("Rectus femoris");
    expect(within(all).getByRole("button", { name: "Patellar tendon: not shaded" })).toHaveTextContent(/^Patellar tendonTendonNot shaded$/);
    expect(within(all).getByRole("button", { name: "Iliotibial band, fascia: not shaded" })).toHaveTextContent(/^Iliotibial bandFasciaNot shaded$/);
    const unshaded = [...buttons].filter((button) => button.getAttribute("aria-label")?.endsWith(": not shaded"));
    expect(unshaded).toHaveLength(STRUCTURES.filter((info) => info.kind !== "muscle").length);
    for (const button of unshaded) expect(button).toHaveTextContent("Not shaded");

    // Choosing one from the list focuses its region and opens its card.
    const soleus = within(all).getByRole("button", { name: "Soleus: no estimate this week" });
    soleus.focus();
    await user.keyboard("{Enter}");
    await waitFor(() => expect(anatomy.select).toHaveBeenLastCalledWith("soleus", undefined));
    expect(anatomy.focusRegion).toHaveBeenLastCalledWith("calves");
    const card = within(panel()).getByRole("group", { name: "Soleus" });
    expect(within(card).getByTestId("structure-share")).toHaveTextContent("No estimate this week.");
    // Nothing is estimated for it, so there is no basis, confidence or source to state, and no group shade.
    expect(within(card).queryByText(CONFIDENCE_VALUE_HEADING)).toBeNull();
    expect(within(card).queryByTestId("structure-level")).toBeNull();
    expect(card).not.toHaveTextContent(SHADED_BY_GROUP_HEADING);
    expect(card).not.toHaveTextContent(BASIS);
    expect(container.textContent).not.toMatch(BANNED_WORDING);
  });

  it("still shows the model, uncoloured, with one plain line when the week has no muscle estimates", async () => {
    for (const groups of [[], null, muscleGroupsWith({})]) {
      vi.clearAllMocks();
      const { unmount } = render(<Harness groups={groups} initialRegion={null} />);
      await ready();
      expect(screen.getByTestId("anatomy-body")).toHaveAttribute("data-figure", "3d");
      const [values] = anatomy.setValues.mock.calls.at(-1) as [Record<string, number>];
      expect(Object.values(values).every((value) => value === 0)).toBe(true);
      expect(within(panel()).getByText(NO_STRUCTURE_ESTIMATES_MESSAGE)).toBeInTheDocument();
      expect(within(panel()).queryByRole("list", { name: TOP_STRUCTURES_LABEL })).toBeNull();
      expectScienceLink();
      unmount();
    }
  });

  it("lists a region's rows as 'no estimate this week' when the week has none", async () => {
    render(<Harness groups={[]} initialRegion="calves" />);
    await ready();
    const rows = within(within(panel()).getByRole("list", { name: `${STRUCTURES_HEADING}: Calves` })).getAllByRole("button");
    expect(rows.map((button) => button.getAttribute("aria-label"))).toEqual([
      "Gastrocnemius, inner head: no estimate this week",
      "Gastrocnemius, outer head: no estimate this week",
      "Soleus: no estimate this week",
      "Plantaris: no estimate this week",
    ]);
    expect(within(panel()).getByText(NO_STRUCTURE_ESTIMATES_MESSAGE)).toBeInTheDocument();
    expect(within(panel()).queryByTestId("group-level")).toBeNull();
  });

  it("a group without an estimate says so once, while other groups have one", async () => {
    render(<Harness initialRegion="calves" />);
    await ready();
    const groupLevel = within(panel()).getByTestId("group-level");
    expect(groupLevel).toHaveTextContent(NO_ESTIMATE_SENTENCE);
    expect(groupLevel).not.toHaveAttribute("data-level");
    expect(within(panel()).queryByText(NO_STRUCTURE_ESTIMATES_MESSAGE)).toBeNull();
    const rows = within(within(panel()).getByRole("list", { name: `${STRUCTURES_HEADING}: Calves` })).getAllByRole("button");
    expect(rows.map((button) => button.getAttribute("aria-label"))).toEqual([
      "Gastrocnemius, inner head: no estimate this week",
      "Gastrocnemius, outer head: no estimate this week",
      "Soleus: no estimate this week",
      "Plantaris: no estimate this week",
    ]);
  });

  it("in a group, muscles come first and its tendons and fascia are named, tagged and not shaded", async () => {
    render(<Harness initialRegion="knee" />);
    await ready();
    expect(within(panel()).getByTestId("group-level")).toHaveTextContent(/^Very high, about 80%$/);
    const rows = within(within(panel()).getByRole("list", { name: `${STRUCTURES_HEADING}: Knee` })).getAllByRole("button");
    expect(rows.map((button) => button.getAttribute("aria-label"))).toEqual([
      "Popliteus: shaded as knee, very high, about 80%",
      "Patellar tendon: not shaded",
      "Quadriceps tendon: not shaded",
      "Iliotibial band, fascia: not shaded",
    ]);
    expect(rows.map((button) => button.textContent)).toEqual(["Popliteus", "Patellar tendonTendonNot shaded", "Quadriceps tendonTendonNot shaded", "Iliotibial bandFasciaNot shaded"]);
    expect(rows.map((button) => button.dataset.level)).toEqual(["very_high", "none", "none", "none"]);
  });

  it("has no load-type filter note and no log mode: a tap on the 3D body always selects the muscle", async () => {
    // Removed 2026-12-04 with the load-type filter and the log mode on the map (DESIGN.md 16.20).
    expect(anatomyBodyModule).not.toHaveProperty("FILTER_NOT_APPLIED_NOTE");
    const onRegion = vi.fn();
    const { container } = render(<Harness onRegion={onRegion} />);
    await ready();
    expect(container.textContent).not.toMatch(/filter|type of load/i);
    act(() => mountOptions?.onSelect?.("rectus_femoris", "left"));
    expect(onRegion).toHaveBeenLastCalledWith("quadriceps");
    await waitFor(() => expect(anatomy.select).toHaveBeenLastCalledWith("rectus_femoris", "left"));
    expect(panel()).toHaveAttribute("data-focus", "structure");
    const card = within(panel()).getByRole("group", { name: "Rectus femoris" });
    expect(card).toHaveTextContent(`${SHADED_BY_GROUP_HEADING}: Quadriceps`);
    expect(within(card).getByTestId("structure-share")).toHaveTextContent("About 60%");
  });

  describe("fallbacks: the drawn figure stands in, the rows and the card still work", () => {
    async function expectFallbackWorks() {
      const user = userEvent.setup();
      await waitFor(() => expect(screen.getByTestId("anatomy-body")).toHaveAttribute("data-figure", "drawn"));
      expect(screen.getByTestId("drawn-figure")).toBeInTheDocument();
      expect(screen.getByText(ANATOMY_FLAT_HINT)).toBeInTheDocument();
      // No 3D picture: no view tabs, no skin switch, no model credit.
      expect(screen.queryByRole("group", { name: "Turn the body" })).toBeNull();
      expect(screen.queryByRole("switch", { name: SKIN_OUTLINE_LABEL })).toBeNull();
      expect(screen.queryByText(ANATOMY_CREDIT)).toBeNull();
      expectScienceLink();

      await user.click(screen.getByRole("button", { name: "Zoom to Knee" }));
      await user.click(within(panel()).getByRole("button", { name: "Popliteus: shaded as knee, very high, about 80%" }));
      const card = within(panel()).getByRole("group", { name: "Popliteus" });
      expect(within(card).getByTestId("structure-share")).toHaveTextContent("About 80%");
      expect(card).toHaveTextContent(`${SHADED_BY_GROUP_HEADING}: Knee`);
      // The way back out is in the panel when there is no picture to carry it.
      await user.click(within(panel()).getByRole("button", { name: "Back to Knee" }));
      await user.click(within(panel()).getByRole("button", { name: WHOLE_BODY_BACK_LABEL }));
      expect(panel()).toHaveAttribute("data-focus", "body");
    }

    it("without WebGL the viewer is never loaded", async () => {
      webgl = false;
      render(<Harness />);
      await expectFallbackWorks();
      expect(mountAnatomy).not.toHaveBeenCalled();
    });

    it("with a software renderer the viewer is never loaded", async () => {
      const getContext = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
        () =>
          ({
            RENDERER: 1,
            getExtension: () => null,
            getParameter: () => "Google SwiftShader",
          }) as unknown as RenderingContext,
      );
      render(<Harness />);
      await expectFallbackWorks();
      expect(mountAnatomy).not.toHaveBeenCalled();
      getContext.mockRestore();
    });

    it("when a frame is too slow the viewer is destroyed, for the rest of the visit", async () => {
      const now = vi.spyOn(performance, "now");
      let clock = 0;
      now.mockImplementation(() => clock);
      anatomy.snapshot.mockImplementation(() => {
        clock += 400;
        return "";
      });
      const { unmount } = render(<Harness />);
      await waitFor(() => expect(anatomy.destroy).toHaveBeenCalled());
      now.mockRestore();
      await expectFallbackWorks();
      unmount();

      // The next screen of the same visit does not try again.
      vi.mocked(mountAnatomy).mockClear();
      render(<Harness />);
      await waitFor(() => expect(screen.getByTestId("anatomy-body")).toHaveAttribute("data-figure", "drawn"));
      expect(mountAnatomy).not.toHaveBeenCalled();
    });

    it("when the model cannot be loaded", async () => {
      mountFails = true;
      render(<Harness />);
      await expectFallbackWorks();
      expect(mountAnatomy).toHaveBeenCalledTimes(1);
    });
  });

  it("has no accessibility violations on the whole body, a region and a structure", async () => {
    const user = userEvent.setup();
    const { container } = render(<Harness />);
    await ready();
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: "Zoom to Quadriceps" }));
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(panel()).getByRole("button", { name: /^Rectus femoris:/ }));
    expect(await runAxe(container)).toHaveNoViolations();
  }, 20_000);
});
