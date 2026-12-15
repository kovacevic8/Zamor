import { CARRYING_MOST_LABEL } from "@/components/today/CarryingMost";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { validationFailure } from "@/test/validationFixtures";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { createVocabulary, getWeeklyLoad, listVocabulary, patchActivity } from "@/lib/api/endpoints";
import { resetFixtureState, setFixtureBackhand, setFixtureHandedness, setFixtureMinor } from "@/test/fixtureEndpoints";
import { FIXTURE_EMPTY_WEEK_START } from "@/test/loadFixtures";
import { withoutFields } from "@/test/muscleGroups";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { MUSCLE_ESTIMATE_CAPTION, NO_MUSCLE_VIEW_MESSAGE } from "@/lib/load/muscleView";
import { SITES_HEADING } from "@/lib/load/sites";
import { PICKER_TITLE, pickerRememberLabel } from "./ActivityPicker";
import { ALL_STRUCTURES_HEADING, STRUCTURES_HEADING, TOP_STRUCTURES_LABEL, WHOLE_BODY_BACK_LABEL } from "./AnatomyBody";
import { NO_STRUCTURE_ESTIMATES_MESSAGE, SHADED_BY_GROUP_HEADING } from "@/lib/load/structureEstimates";
import { SCIENCE_LINK_LABEL } from "@/lib/load/method";
import { LOAD_TYPE_LABELS } from "@/lib/load/regions";
import * as bodyScreenModule from "./BodyScreen";
import * as loadComponents from "./index";
import { ALL_REGIONS_HEADING, BODY_TITLE, BodyScreen, EMPTY_WEEK_MESSAGE, MINOR_FIGURE_NOTE, PICK_SAVE_ERROR } from "./BodyScreen";
import { EXPLAIN_TITLE } from "./ExplainPanel";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { BACK_TO_REGIONS_LABEL, WHAT_BUILT_IT_HEADING } from "./RegionDetail";
import { STALE_MESSAGE } from "./StaleNotice";

/** Phase 7b: each region row is a button plus its own info button (AC7b.13); count the rows. */
const isRegionRow = (button: HTMLElement) => button.hasAttribute("data-region-row");

const patch = vi.mocked(patchActivity);
const weekly = vi.mocked(getWeeklyLoad);

/**
 * The load-type filter was a `group` named "Type of load" holding the chips "All", "Muscular",
 * "Rotational"… (removed 2026-12-04, docs/DESIGN.md 16.20: the body paints the muscular estimate only).
 */
function expectNoLoadTypeFilter() {
  expect(screen.queryByRole("group", { name: "Type of load" })).not.toBeInTheDocument();
  expect(screen.queryByText(/Type of load|All types/i)).not.toBeInTheDocument();
  for (const name of ["All", ...Object.values(LOAD_TYPE_LABELS)]) {
    expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    expect(screen.queryByRole("radio", { name })).not.toBeInTheDocument();
  }
  expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
}

async function renderBody(query = "start=2026-10-05") {
  setSearch(query);
  const utils = render(
    <main>
      <BodyScreen />
    </main>,
  );
  await screen.findByRole("heading", { name: "Muscle groups, estimated" });
  return utils;
}

/** The signed-in athlete around the screen: age (the 3D model is for adults) and the playing hand and backhand. */
async function renderBodyAsAthlete(query = "start=2026-10-05") {
  setSearch(query);
  const utils = render(
    <main>
      <AthleteProvider>
        <BodyScreen />
      </AthleteProvider>
    </main>,
  );
  await screen.findByRole("heading", { name: "Muscle groups, estimated" });
  return utils;
}

/** The Detailed heading over the region list: "Muscles · All 21 regions". */
const REGION_LIST_HEADING = `Muscles · ${ALL_REGIONS_HEADING}`;
const SIDES_SENTENCE = "Serving and forehands are on your right arm. Your two-handed backhand also uses your left wrist. Serving works the left side of your abdomen more than the right.";

describe("BodyScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/body");
    resetFixtureState();
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("renders the title, the map with no load-type filter and the unmatched activity, with no whole-body stat (review 2.2)", async () => {
    // Pinned inside the shown week: from the next week on, the week navigator repeats the range
    // label, and this test was written for the current-week view.
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 7, 12, 0, 0));
    await renderBody();

    expect(screen.getByRole("heading", { level: 1, name: BODY_TITLE })).toBeInTheDocument();
    expect(screen.getByText("Mon 5 Oct – Sun 11 Oct 2026")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Previous week" })).toHaveAttribute("href", "/body?start=2026-09-28");
    expect(screen.getByRole("tablist", { name: "View" })).toBeInTheDocument();
    expectNoLoadTypeFilter();
    expect(
      screen.getByRole("button", { name: "Quadriceps: very high, about 100%" }),
    ).toBeInTheDocument();
    // No second, differently scaled whole-body figure (medical-biomechanics review 2.2, 2026-12-04).
    expect(screen.queryByText("Whole body (systemic)")).not.toBeInTheDocument();
    // Simple: "Carrying the most" names the top regions once; the stat cards that repeated it
    // are gone (2026-12-02) and the full list waits for Detailed.
    // Two in the DOM: beside the body from `lg`, and under it on phones (one is shown at a time).
    expect(screen.getAllByText(CARRYING_MOST_LABEL)).toHaveLength(2);
    expect(screen.queryByRole("list", { name: "Regions at a glance" })).not.toBeInTheDocument();
    expect(screen.queryByText("Least loaded")).not.toBeInTheDocument();
    expect(screen.queryByText(/Engine version/)).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: REGION_LIST_HEADING })).not.toBeInTheDocument();
    expect(screen.getByText("red-ball footwork")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: PICKER_TITLE })).toBeInTheDocument();
    // Only the shown week is fetched: the "vs last week" deltas come from the engine (0.2.4).
    expect(weekly).toHaveBeenCalledWith("2026-10-05");
    expect(weekly).not.toHaveBeenCalledWith("2026-09-28");
  });

  it("Detailed shows all 21 regions without region changes, remembered in localStorage", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(screen.getByRole("heading", { name: REGION_LIST_HEADING })).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Regions by exposure" });
    expect(within(list).getAllByRole("button").filter(isRegionRow)).toHaveLength(21);
    // No region line about last week at all (medical-biomechanics review 4.2).
    expect(list).not.toHaveTextContent(/last week/);
    expect(window.localStorage.getItem("zamor.view.body")).toBe("detailed");
    expect(screen.queryByRole("list", { name: "Regions at a glance" })).not.toBeInTheDocument();
  });

  it("shows no region change even when the week before has data (review 4.2)", async () => {
    const user = userEvent.setup();
    await renderBody("start=2026-10-12");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    // The fixture serves the same numbers for 2026-10-05: the engine sends a change for every region.
    const list = screen.getByRole("list", { name: "Regions by exposure" });
    expect(list).not.toHaveTextContent(/last week|last 4 weeks/);
    await user.click(within(list).getByRole("button", { name: /^Quadriceps/ }));
    expect(screen.queryByTestId("region-delta")).not.toBeInTheDocument();
    expect(screen.queryByTestId("region-four-week")).not.toBeInTheDocument();
  });

  it("has no load-type filter in Simple or Detailed, and none is exported any more", async () => {
    const user = userEvent.setup();
    await renderBody();
    expectNoLoadTypeFilter();
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expectNoLoadTypeFilter();
    // With a region open in Detailed too.
    await user.click(within(screen.getByRole("list", { name: "Regions by exposure" })).getByRole("button", { name: /^Quadriceps/ }));
    await screen.findByRole("region", { name: "Quadriceps" });
    expectNoLoadTypeFilter();
    expect(loadComponents).not.toHaveProperty("LoadTypeFilter");
    expect(loadComponents).not.toHaveProperty("LOAD_TYPE_FILTER_LABEL");
    // No guidance marker on a region either: pain is never drawn on the muscle estimate.
    expect(bodyScreenModule).not.toHaveProperty("GUIDANCE_MARKER");
  });

  it("paints and ranks the muscular estimate only, never the all-types totals", async () => {
    const user = userEvent.setup();
    await renderBody();
    await user.click(screen.getByRole("tab", { name: "Detailed" }));

    // Muscular values on their own reference (quadriceps 236): shoulder 96, trunk 60.
    expect(screen.getByTestId("region-label-quadriceps")).toHaveTextContent(/^100%$/);
    expect(screen.getByTestId("region-label-hip_glutes")).toHaveTextContent(/^95%$/);
    expect(screen.getByTestId("region-label-shoulder")).toHaveTextContent(/^40%$/);
    expect(screen.getByTestId("region-label-trunk_obliques")).toHaveTextContent(/^25%$/);
    // Knee and ankle have joint, tendon and impact exposure in the all-types totals (240 and 120) and no muscular part.
    expect(screen.getByTestId("region-label-knee")).toHaveTextContent(/^0%$/);
    expect(screen.getByTestId("region-label-ankle_foot")).toHaveTextContent(/^0%$/);

    const rows = within(screen.getByRole("list", { name: "Regions by exposure" })).getAllByRole("button").filter(isRegionRow);
    expect(rows.slice(0, 7).map((row) => row.getAttribute("data-region-row"))).toEqual(["quadriceps", "hip_glutes", "hamstrings", "hip_adductors", "shoulder", "calves", "trunk_obliques"]);
    expect(rows[0]).toHaveTextContent("about 100%");
    expect(rows[2]).toHaveTextContent("Hamstrings");
    expect(rows[2]).toHaveTextContent("about 55%");
    // The previous week (the empty fixture week) has no logged day: no change is shown.
    expect(rows[0]).not.toHaveTextContent(/last week/);
  });

  it("says what the picture is under the figure, in both views; an older response without a muscle view paints nothing", async () => {
    const user = userEvent.setup();
    const { unmount } = await renderBody();
    expect(screen.getByTestId("muscle-caption")).toHaveTextContent(MUSCLE_ESTIMATE_CAPTION);
    expect(MUSCLE_ESTIMATE_CAPTION).toBe("Which muscle groups your logged activities involved, estimated from expert-set weights. Not a measurement.");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(screen.getByTestId("muscle-caption")).toHaveTextContent(MUSCLE_ESTIMATE_CAPTION);
    expect(screen.getAllByTestId("muscle-caption")).toHaveLength(1);
    unmount();

    // No `muscle_view` (an older backend): the all-types totals are not painted in its place.
    const fixture = weekly.getMockImplementation()!;
    weekly.mockImplementationOnce(async (start: string) => {
      return withoutFields(await fixture(start), "muscle_view");
    });
    await renderBody();
    expect(screen.getByTestId("muscle-caption")).toHaveTextContent(NO_MUSCLE_VIEW_MESSAGE);
    expect(screen.queryByText(MUSCLE_ESTIMATE_CAPTION)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Quadriceps: very high/ })).not.toBeInTheDocument();
    expect(document.querySelector('[data-level="very_high"], [data-level="high"], [data-level="moderate"], [data-level="low"]')).toBeNull();
  });

  it("Detailed lists joints, tendons and bone as plain counts under the muscles; Simple does not", async () => {
    const user = userEvent.setup();
    await renderBody();
    expect(screen.queryByTestId("sites-list")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: SITES_HEADING })).not.toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const sites = screen.getByTestId("sites-list");
    expect(within(sites).getByRole("heading", { level: 2, name: "Joints, tendons and bone" })).toBeInTheDocument();
    expect(within(sites).getAllByRole("heading", { level: 3 }).map((heading) => heading.textContent)).toEqual(["Shoulder and elbow (racket arm)", "Wrist", "Knee (front)"]);
    expect(sites).toHaveTextContent("Serves counted: 190 serves (you stated) · last week 150 serves");
    // The second layer comes after the muscles and carries no level, share or shade.
    const regionList = screen.getByRole("list", { name: "Regions by exposure" });
    expect(regionList.compareDocumentPosition(sites) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(sites.textContent).not.toMatch(/%/);
    expect(sites.querySelector("[data-level], .app-level-tick, .app-structure-track")).toBeNull();

    // Back in Simple it goes again.
    await user.click(screen.getByRole("tab", { name: "Simple" }));
    expect(screen.queryByTestId("sites-list")).not.toBeInTheDocument();
  });

  it("hides the sites list when the API sends no sites (a week with nothing counted, an older backend)", async () => {
    const user = userEvent.setup();
    const fixture = weekly.getMockImplementation()!;
    weekly.mockImplementationOnce(async (start: string) => ({ ...(await fixture(start)), sites: [] }));
    const first = await renderBody();
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(screen.getByRole("list", { name: "Regions by exposure" })).toBeInTheDocument();
    expect(screen.queryByTestId("sites-list")).not.toBeInTheDocument();
    expect(screen.queryByText(SITES_HEADING)).not.toBeInTheDocument();
    first.unmount();

    weekly.mockImplementationOnce(async (start: string) => {
      return withoutFields(await fixture(start), "sites");
    });
    await renderBody();
    // Detailed is remembered from the first render.
    expect(screen.getByRole("tab", { name: "Detailed" })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByTestId("sites-list")).not.toBeInTheDocument();
  });

  it("under 18, Detailed keeps the drawn figure: no 3D muscles, a note why, and the sites list still shown", async () => {
    setFixtureMinor(true);
    const user = userEvent.setup();
    const { container } = await renderBodyAsAthlete();
    // Simple is the same for everyone: no note.
    expect(screen.queryByTestId("minor-figure-note")).not.toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    await screen.findByTestId("minor-figure-note");
    expect(screen.getByTestId("minor-figure-note")).toHaveTextContent(MINOR_FIGURE_NOTE);
    expect(MINOR_FIGURE_NOTE).toBe("The 3D muscle view is for athletes aged 18 and over.");
    expect(screen.queryByTestId("anatomy-body")).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: STRUCTURES_HEADING })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: ALL_STRUCTURES_HEADING })).not.toBeInTheDocument();
    expect(container.querySelector("[data-structure-id], [data-group-id], [data-zoom-region]")).toBeNull();
    // The region figure, from the muscle view, with its caption.
    expect(screen.getByTestId("body-card")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Quadriceps: very high, about 100%" })).toBeInTheDocument();
    expect(screen.getByTestId("muscle-caption")).toHaveTextContent(MUSCLE_ESTIMATE_CAPTION);
    // The rest of Detailed is unchanged: the region list and the counts.
    expect(screen.getByRole("heading", { name: REGION_LIST_HEADING })).toBeInTheDocument();
    expect(within(screen.getByTestId("sites-list")).getByRole("heading", { name: SITES_HEADING })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  }, 15_000);

  it("an adult gets the 3D muscles in Detailed and no note about age", async () => {
    const user = userEvent.setup();
    await renderBodyAsAthlete();
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(await screen.findByTestId("anatomy-body")).toBeInTheDocument();
    expect(screen.queryByTestId("minor-figure-note")).not.toBeInTheDocument();
    expect(screen.queryByText(MINOR_FIGURE_NOTE)).not.toBeInTheDocument();
    expect(screen.getByTestId("sites-list")).toBeInTheDocument();
  });

  describe("left and right in words", () => {
    it("says which side the strokes are on in Detailed when the playing hand and the backhand are both known", async () => {
      setFixtureBackhand("two_handed");
      const user = userEvent.setup();
      await renderBodyAsAthlete();
      // Detailed only.
      expect(screen.queryByTestId("sides-sentence")).not.toBeInTheDocument();
      await user.click(screen.getByRole("tab", { name: "Detailed" }));
      const sentence = await screen.findByTestId("sides-sentence");
      expect(sentence.textContent).toBe(SIDES_SENTENCE);
      // Direction only: no percentage and no number.
      expect(sentence.textContent).not.toMatch(/[%\d]/);

      // With a region open, the region's detail has the page: the sentence steps aside.
      await user.click(within(screen.getByRole("list", { name: "Regions by exposure" })).getByRole("button", { name: /^Shoulder/ }));
      await screen.findByRole("region", { name: "Shoulder" });
      expect(screen.queryByTestId("sides-sentence")).not.toBeInTheDocument();
    });

    it("is for a left-hander with a one-handed backhand too", async () => {
      setFixtureHandedness("left");
      setFixtureBackhand("one_handed");
      const user = userEvent.setup();
      await renderBodyAsAthlete();
      await user.click(screen.getByRole("tab", { name: "Detailed" }));
      expect((await screen.findByTestId("sides-sentence")).textContent).toBe(
        "Serving, forehands and your one-handed backhand are on your left arm. Serving works the right side of your abdomen more than the left.",
      );
    });

    it("says nothing when the backhand is not set (the fixture athlete), or the playing hand is not", async () => {
      const user = userEvent.setup();
      // Playing hand known, backhand not.
      const first = await renderBodyAsAthlete();
      await user.click(screen.getByRole("tab", { name: "Detailed" }));
      await screen.findByTestId("sites-list");
      expect(screen.queryByTestId("sides-sentence")).not.toBeInTheDocument();
      first.unmount();

      // Backhand known, playing hand not.
      setFixtureBackhand("two_handed");
      setFixtureHandedness(null);
      await renderBodyAsAthlete();
      await screen.findByTestId("sites-list");
      expect(screen.queryByTestId("sides-sentence")).not.toBeInTheDocument();
      expect(screen.queryByText(/on your (left|right) arm/)).not.toBeInTheDocument();
    });
  });

  it("puts Simple / Detailed first under the title, above the week selector and the body (owner 2026-12-04)", async () => {
    await renderBody();
    const title = screen.getByRole("heading", { level: 1, name: BODY_TITLE });
    const toggle = screen.getByRole("tablist", { name: "View" });
    const previous = screen.getByRole("link", { name: "Previous week" });
    const firstRegion = screen.getByRole("button", { name: /^Quadriceps: very high/ });
    expect(title.compareDocumentPosition(toggle) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(toggle.compareDocumentPosition(previous) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(toggle.compareDocumentPosition(firstRegion) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(toggle.closest('[data-testid="screen-head"]')).toBe(title.closest('[data-testid="screen-head"]'));
  });

  it("opens the region detail from the map and goes back, keeping the URL in step", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: /^Quadriceps: very high/ }));
    expect(router.push).toHaveBeenCalledWith("/body?start=2026-10-05&region=quadriceps");
    const detail = screen.getByRole("region", { name: "Quadriceps" });
    expect(within(detail).getByRole("heading", { level: 1, name: "Quadriceps" })).toBeInTheDocument();
    expect(within(detail).getByText("Region this week")).toBeInTheDocument();
    // The muscular estimate against its own reference; "What built it" names the activities with no
    // percentage and no bar (the API's shares are of the all-types total, not of the muscle view).
    expect(within(detail).getByTestId("load-stat-value")).toHaveTextContent(/^About 100%$/);
    const built = within(within(detail).getByRole("region", { name: WHAT_BUILT_IT_HEADING })).getByRole("list", { name: "Contributing activities" });
    expect(within(built).getAllByRole("listitem").length).toBeGreaterThan(0);
    expect(built.textContent).not.toMatch(/%/);
    expect(within(detail).queryByTestId("contributor-bar")).not.toBeInTheDocument();
    expect(within(detail).getByText("Very high")).toHaveAttribute("data-level", "very_high");
    expect(screen.queryByRole("heading", { level: 1, name: BODY_TITLE })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));
    expect(router.push).toHaveBeenLastCalledWith("/body?start=2026-10-05");
    expect(screen.getByRole("heading", { level: 1, name: BODY_TITLE })).toBeInTheDocument();
  });

  it("shows no 28-day region chart and no Type of load on the region detail, and fetches only the shown week (review 4.2)", async () => {
    const user = userEvent.setup();
    await renderBody();
    expect(weekly).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: /^Quadriceps: very high/ }));
    const detail = screen.getByRole("region", { name: "Quadriceps" });
    expect(screen.queryByRole("region", { name: "Last 28 days" })).not.toBeInTheDocument();
    expect(within(detail).queryByTestId("history-bar")).not.toBeInTheDocument();
    const headings = within(detail).getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(headings).toEqual(["What built it"]);
    expect(weekly).toHaveBeenCalledTimes(1);
  });

  it("opens the region detail from a deep link, also for a region with nothing this week", async () => {
    setSearch("start=2026-10-05&region=chest");
    render(<BodyScreen />);
    const detail = await screen.findByRole("region", { name: "Chest" });
    expect(within(detail).getByText("None")).toHaveAttribute("data-level", "rest");
    expect(within(detail).getByText("No matched activities contributed.")).toBeInTheDocument();
    expect(within(detail).getByTestId("load-stat-value")).toHaveTextContent("0%");
  });

  it("ignores an unknown or whole-body ?region=", async () => {
    await renderBody("start=2026-10-05&region=whole_body");
    expect(screen.getByRole("heading", { level: 1, name: BODY_TITLE })).toBeInTheDocument();
  });

  it("opens How was this calculated? for a region; the whole body has no stat of its own any more", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: /^Hamstrings:/ }));
    const detail = screen.getByRole("region", { name: "Hamstrings" });
    const built = within(detail).getByRole("region", { name: WHAT_BUILT_IT_HEADING });
    // The week's session refs reach "What built it": the Romanian deadlift came from Saturday's session.
    expect(within(within(built).getByRole("list", { name: "Sessions with Romanian deadlift" })).getByRole("link")).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/sessions\//),
    );
    await user.click(within(detail).getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByText("Hamstrings")).toBeInTheDocument();
    expect(within(dialog).getByText("Romanian deadlift")).toBeInTheDocument();
    // Muscle view (DESIGN 16.20): the contributor values cover every kind of load, and the line says so.
    expect(within(dialog).getByText("Contributed 72 region units across all kinds of load (45% of the region's total)")).toBeInTheDocument();
    expect(within(dialog).getByTestId("explain-versions")).toHaveTextContent("Knowledge base version 0.1.0");
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));

    // No load-type split in the sheet (review 4.2).
    expect(within(dialog).queryByText(/By load type/)).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(screen.queryByText("Whole body (systemic)")).not.toBeInTheDocument();
    expect(document.querySelector('[data-region-id="whole_body"]')).toBeNull();
  });

  it("maps an unmatched drill through the picker and refreshes the week (AC2.6)", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.type(within(dialog).getByLabelText("Search activities"), "side");
    await user.click(await within(dialog).findByRole("button", { name: /Side-to-side groundstroke drill/ }));

    // Saved as a canonical_id correction on the Wednesday session's third activity.
    expect(patch).toHaveBeenCalledWith("0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02", 2, {
      canonical_id: "tennis_side_to_side_drill",
    });
    // Nothing is left to match: the "Not included yet" section goes (2026-12-03: no "all matched" sentence).
    await vi.waitFor(() => expect(screen.queryByRole("heading", { name: "Not included yet" })).not.toBeInTheDocument());
    // The notice names the knowledge-base activity as the athlete saw it in the picker, not its id.
    await vi.waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent('Matched "red-ball footwork" to Side-to-side groundstroke drill.'),
    );
  });

  it("offers Remember this in the picker, on by default, and saves the phrase after the match (decision 2026-10-10)", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    const remember = within(dialog).getByRole("checkbox", { name: pickerRememberLabel("red-ball footwork") });
    expect(remember).toBeChecked();
    await user.click(await within(dialog).findByRole("button", { name: /Side-to-side groundstroke drill/ }));

    await vi.waitFor(() =>
      expect(createVocabulary).toHaveBeenCalledWith({ phrase: "red-ball footwork", canonical_id: "tennis_side_to_side_drill" }),
    );
    // The match is saved first; the phrase never blocks it.
    expect(patch.mock.invocationCallOrder[0]).toBeLessThan(vi.mocked(createVocabulary).mock.invocationCallOrder[0]!);
    expect(await screen.findByText(/Saved to your phrases\.$/)).toHaveAttribute("role", "status");
    const saved = await listVocabulary();
    expect(saved.items.find((item) => item.phrase_normalized === "red ball footwork")?.canonical_id).toBe("tennis_side_to_side_drill");
  });

  it("does not remember the phrase when Remember this is switched off", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.click(within(dialog).getByRole("checkbox", { name: pickerRememberLabel("red-ball footwork") }));
    await user.click(await within(dialog).findByRole("button", { name: /Side-to-side groundstroke drill/ }));
    expect(await screen.findByText(/^Matched "red-ball footwork" to .*\.$/)).toHaveAttribute("role", "status");
    expect(createVocabulary).not.toHaveBeenCalled();
  });

  it("shows the API's message when the phrase is reserved for repeating a session", async () => {
    const user = userEvent.setup();
    vi.mocked(createVocabulary).mockRejectedValueOnce(
      new ApiError({ status: 422, code: "reserved_phrase", message: "That phrase is used for repeating a session, so it can\'t be saved." }),
    );
    await renderBody();
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await user.click(await within(screen.getByRole("dialog", { name: PICKER_TITLE })).findByRole("button", { name: /Serve practice/ }));
    const notice = await screen.findByText(/That phrase is used for repeating a session, so it can't be saved\.$/);
    expect(notice).toHaveAttribute("role", "status");
    expect(notice).not.toHaveTextContent("couldn't be saved for next time");
  });

  it("keeps the match and says so when the phrase cannot be saved", async () => {
    const user = userEvent.setup();
    vi.mocked(createVocabulary).mockRejectedValueOnce(new TypeError("offline"));
    await renderBody();
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.click(await within(dialog).findByRole("button", { name: /Serve practice/ }));
    expect(await screen.findByText(/The phrase couldn't be saved for next time\./)).toHaveAttribute("role", "status");
    expect(patch).toHaveBeenCalledTimes(1);
    await vi.waitFor(() => expect(screen.queryByRole("heading", { name: "Not included yet" })).not.toBeInTheDocument());
  });

  it("reports a failed save and keeps the item", async () => {
    const user = userEvent.setup();
    patch.mockRejectedValueOnce(new TypeError("offline"));
    await renderBody();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.click(await within(dialog).findByRole("button", { name: /Serve practice/ }));

    expect(await screen.findByRole("alert")).toHaveTextContent(PICK_SAVE_ERROR);
    expect(screen.getByText("red-ball footwork")).toBeInTheDocument();

    patch.mockRejectedValueOnce(validationFailure("canonical_id", "string_too_short", "String should have at least 1 character"));
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await user.click(await within(screen.getByRole("dialog")).findByRole("button", { name: /Serve practice/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Activity can't be empty.");
  });

  it("leaves the stale notice to Today, for a stale week too", async () => {
    await renderBody("start=2026-09-21");
    // The notice and its Recompute are in one place, on Today (owner 2026-12-04).
    expect(screen.queryByText(STALE_MESSAGE)).not.toBeInTheDocument();
  });

  it("shows no region deltas when the engine has no previous week, with one request and no error", async () => {
    const user = userEvent.setup();
    // The fixture week after the empty week (every region's change_vs_previous_week_pct is null),
    // with the week-level change null too and `previous_week.logged` false, as the engine sends it
    // when last week was not logged.
    const fixture = weekly.getMockImplementation()!;
    weekly.mockImplementationOnce(async (start: string) => {
      const week = await fixture(start);
      return { ...week, change_vs_previous_week_pct: null, previous_week: week.previous_week ? { ...week.previous_week, logged: false } : null };
    });
    await renderBody("start=2026-10-05");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(weekly).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Regions by exposure" });
    expect(list).not.toHaveTextContent(/last week/);
  });

  it("fetches only the shown week, and shows none of the engine's region deltas in Detailed", async () => {
    const user = userEvent.setup();
    await renderBody("start=2026-10-12");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const list = screen.getByRole("list", { name: "Regions by exposure" });
    expect(list).not.toHaveTextContent(/vs last week|about the same as last week/);
    expect(weekly).toHaveBeenCalledTimes(1);
  });

  it("redirects to /login when saving a match returns 401", async () => {
    const user = userEvent.setup();
    patch.mockRejectedValueOnce(
      new ApiError({ status: 401, code: "not_authenticated", message: "Please log in." }),
    );
    await renderBody();
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await user.click(await within(screen.getByRole("dialog")).findByRole("button", { name: /Serve practice/ }));
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fbody"));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("Detailed shows the muscles body with the week's highest muscle groups, and still lists every muscle by group", async () => {
    const user = userEvent.setup();
    await renderBody();
    // Simple is unchanged: no structure panel.
    expect(screen.queryByRole("region", { name: STRUCTURES_HEADING })).not.toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const body = screen.getByTestId("anatomy-body");
    // jsdom has no WebGL: the drawn figure stands in, with its regions as controls.
    expect(body).toHaveAttribute("data-figure", "drawn");
    expect(within(within(body).getByTestId("body-card")).getByRole("button", { name: "Quadriceps: very high, about 100%" })).toBeInTheDocument();
    // "Highest this week" ranks muscle groups (the top 6 of the 7 with a muscular estimate), never single structures.
    const panel = screen.getByRole("region", { name: STRUCTURES_HEADING });
    expect(STRUCTURES_HEADING).toBe("Muscles");
    const top = within(panel).getByRole("list", { name: TOP_STRUCTURES_LABEL });
    expect(within(top).getAllByRole("button").map((button) => button.getAttribute("aria-label"))).toEqual([
      "Quadriceps: very high, about 100%",
      "Glutes and hip abductors: very high, about 95%",
      "Hamstrings: high, about 55%",
      "Adductors and groin: high, about 50%",
      "Shoulder: moderate, about 40%",
      "Calves: moderate, about 40%",
    ]);
    expect(top.querySelector("[data-structure-id]")).toBeNull();
    expect(within(panel).queryByText(NO_STRUCTURE_ESTIMATES_MESSAGE)).not.toBeInTheDocument();
    // No method sentence under the body: one link to the Science page.
    expect(screen.queryByText(/No validated method exists/)).not.toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: SCIENCE_LINK_LABEL })[0]).toHaveAttribute("href", "/science#muscles-tendons");
    expect(ALL_STRUCTURES_HEADING).toBe("All muscles, by group");
    expect(within(screen.getByRole("region", { name: ALL_STRUCTURES_HEADING })).getByText("Quadriceps")).toBeInTheDocument();
    // The region list is still there; no whole-body stat (review 2.2).
    expect(screen.queryByText("Whole body (systemic)")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: REGION_LIST_HEADING })).toBeInTheDocument();
  });

  it("Detailed, a week with no muscular estimate: the body stays and says so in one line", async () => {
    const user = userEvent.setup();
    await renderBody(`start=${FIXTURE_EMPTY_WEEK_START}`);
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const panel = screen.getByRole("region", { name: STRUCTURES_HEADING });
    expect(within(panel).getByText(NO_STRUCTURE_ESTIMATES_MESSAGE)).toBeInTheDocument();
    expect(within(panel).queryByRole("list", { name: TOP_STRUCTURES_LABEL })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: ALL_STRUCTURES_HEADING }).querySelectorAll("details[data-structure-group]")).toHaveLength(21);
    // The empty week sends no sites: nothing is listed under a heading with no rows.
    expect(screen.queryByTestId("sites-list")).not.toBeInTheDocument();
  });

  it("Detailed: choosing a group keeps the body, says the group's level once, names its muscles and shows the region detail under it", async () => {
    const user = userEvent.setup();
    await renderBody();
    await user.click(screen.getByRole("tab", { name: "Detailed" }));

    const list = screen.getByRole("list", { name: "Regions by exposure" });
    await user.click(within(list).getByRole("button", { name: /^Hamstrings/ }));
    expect(router.push).toHaveBeenLastCalledWith("/body?start=2026-10-05&region=hamstrings");

    // The body stays, with the group's rows beside it; the region's heading is the page title.
    expect(screen.getByTestId("anatomy-body")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 1, name: BODY_TITLE })).not.toBeInTheDocument();
    const panel = screen.getByRole("region", { name: STRUCTURES_HEADING });
    expect(panel).toHaveAttribute("data-focus", "region");
    expect(within(panel).getByTestId("group-level")).toHaveTextContent(/^High, about 55%$/);
    const rows = within(within(panel).getByRole("list", { name: `${STRUCTURES_HEADING}: Hamstrings` })).getAllByRole("button");
    expect(rows.map((row) => row.getAttribute("aria-label"))).toEqual([
      "Biceps femoris, long head: shaded as hamstrings, high, about 55%",
      "Biceps femoris, short head: shaded as hamstrings, high, about 55%",
      "Semitendinosus: shaded as hamstrings, high, about 55%",
      "Semimembranosus: shaded as hamstrings, high, about 55%",
    ]);
    // Name-only rows: the number is the group's, said once above them.
    for (const row of rows) expect(row.textContent).not.toMatch(/%|High/);
    const detail = screen.getByRole("region", { name: "Hamstrings" });
    expect(within(detail).getByRole("heading", { level: 1, name: "Hamstrings" })).toBeInTheDocument();
    expect(within(detail).getByText("Region this week")).toBeInTheDocument();
    expect(within(detail).getByTestId("load-stat-value")).toHaveTextContent(/^About 55%$/);
    // "What built it" under the muscle view: the activities and their sessions, no percentage and no bar.
    const built = within(within(detail).getByRole("region", { name: WHAT_BUILT_IT_HEADING })).getByRole("list", { name: "Contributing activities" });
    expect(built).toHaveTextContent("Romanian deadlift");
    expect(built.textContent).not.toMatch(/%/);
    expect(within(detail).queryByTestId("contributor-bar")).not.toBeInTheDocument();
    // Pain is never drawn on the muscle estimate: no guidance box inside a region's detail.
    expect(within(detail).queryByText(/soreness|pain/i)).not.toBeInTheDocument();

    // One muscle: its card says whose shade it wears, with the group's level, share, confidence and source.
    await user.click(rows[0] as HTMLElement);
    const card = within(panel).getByRole("group", { name: "Biceps femoris, long head" });
    expect(card).toHaveTextContent(`${SHADED_BY_GROUP_HEADING}: Hamstrings`);
    expect(within(card).getByTestId("structure-level")).toHaveTextContent("High");
    expect(within(card).getByTestId("structure-share")).toHaveTextContent(/^About 55%$/);
    expect(card).not.toHaveTextContent(/of the hamstrings estimate|Share of its region/i);
    // Hamstrings confidence 0.66 in the fixture's muscle view; the view's source is `reported`.
    expect(card).toHaveTextContent(/confidence/i);
    expect(card).toHaveTextContent("Reported");

    // Out again, one step at a time: the muscle, then the group (the URL follows).
    await user.click(within(panel).getByRole("button", { name: "Back to Hamstrings" }));
    expect(panel).toHaveAttribute("data-focus", "region");
    await user.click(within(panel).getByRole("button", { name: WHOLE_BODY_BACK_LABEL }));
    expect(router.push).toHaveBeenLastCalledWith("/body?start=2026-10-05");
    expect(screen.getByRole("heading", { level: 1, name: BODY_TITLE })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: STRUCTURES_HEADING })).toHaveAttribute("data-focus", "body");
  });

  it("has no axe violations in Simple, Detailed, the region detail and with the picker open", async () => {
    const user = userEvent.setup();
    const { container } = await renderBody();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(screen.getByTestId("sites-list")).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    // In Detailed the figure's region and the "Highest this week" group row share a name: take the figure's.
    await user.click(within(screen.getByTestId("body-card")).getByRole("button", { name: /^Quadriceps: very high/ }));
    await screen.findByRole("region", { name: "Quadriceps" });
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await within(screen.getByRole("dialog")).findByRole("list", { name: "Activities" });
    expect(await runAxe(container)).toHaveNoViolations();
    // Four full axe passes over the whole screen; under a parallel run they can exceed the 5s default.
  }, 20_000);

  it("says what an empty week is waiting for, instead of claiming every activity was matched", async () => {
    await renderBody(`start=${FIXTURE_EMPTY_WEEK_START}`);
    expect(await screen.findByTestId("body-empty-week")).toHaveTextContent(EMPTY_WEEK_MESSAGE);
    expect(screen.queryByText(/was matched/)).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Not included yet" })).not.toBeInTheDocument();
  });
});
