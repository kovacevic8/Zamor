import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FIXTURE_SESSION_IDS, WEEKLY_LOAD_FIXTURE, WEEKLY_SESSIONS_FIXTURE, regionsVsFixturePreviousWeek, regionsWithLoadTypeDeltas } from "@/test/loadFixtures";
import { rankRegions } from "@/lib/load/regionValues";
import { runAxe } from "@/test/axe";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import {
  BACK_TO_REGIONS_LABEL,
  NO_CONTRIBUTORS_MESSAGE,
  RegionDetail,
  sessionsForContributor,
  WHAT_BUILT_IT_HEADING,
} from "./RegionDetail";
import { RegionList, sortedRegions } from "./RegionList";
import { STALE_MESSAGE, StaleNotice } from "./StaleNotice";

/** Phase 7b: each region row is a button plus its own info button (AC7b.13); count the rows. */
const isRegionRow = (button: HTMLElement) => button.hasAttribute("data-region-row");

/**
 * This week's regions with the engine's "vs last week" deltas against a week with quadriceps 300
 * (so +37%), shoulder unchanged (about the same), hamstrings 200 (−20%), calves 0 and no chest.
 */
const WITH_DELTAS = regionsVsFixturePreviousWeek();

describe("RegionList and RegionDetail: no region percentage changes (medical-biomechanics review 4.2)", () => {
  it("prints no change vs last week or vs the 4-week average on any row, even when the engine sends them", () => {
    render(<RegionList regions={WITH_DELTAS} selectedRegion={null} onSelect={vi.fn()} />);
    const list = screen.getByRole("list", { name: "Regions by exposure" });
    // The engine's numbers are there (+37% for the quadriceps); the screen does not show them.
    expect(WITH_DELTAS.find((region) => region.region_id === "quadriceps")?.change_vs_previous_week_pct).toBeGreaterThan(30);
    expect(list).not.toHaveTextContent(/last week|last 4 weeks|average|[+−-]\d+%/);
    expect(within(list).queryByTestId("region-four-week")).not.toBeInTheDocument();
    expect(within(list).queryByTestId("surface-adjusted-note")).not.toBeInTheDocument();
  });

  it("prints no change on the region detail either", () => {
    const ranked = rankRegions(WITH_DELTAS);
    const row = ranked.find((candidate) => candidate.id === "quadriceps")!;
    render(<RegionDetail region={row.region} row={row} source="reported" weekStart="2026-10-05" onBack={vi.fn()} onExplain={vi.fn()} />);
    expect(screen.queryByTestId("region-delta")).not.toBeInTheDocument();
    expect(screen.queryByTestId("region-four-week")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Quadriceps" })).not.toHaveTextContent(/last week|last 4 weeks|[+−]\d+%/);
  });

  it("shows no filtered load type's change either", () => {
    render(<RegionList regions={regionsWithLoadTypeDeltas()} selectedRegion={null} onSelect={vi.fn()} loadType="deceleration" />);
    const list = screen.getByRole("list", { name: "Regions by exposure" });
    expect(list).not.toHaveTextContent(/last week|[+−]\d+%/);
  });
});

describe("RegionList", () => {
  it("lists all 21 regions largest first, with the share of the reference and bars, and what the estimates rest on once", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(<RegionList regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion="shoulder" onSelect={onSelect} basis="From expert-set weights · 5 of 6 activities matched" />);

    const names = sortedRegions(WEEKLY_LOAD_FIXTURE.regions).map((r) => r.region_id);
    expect(names[0]).toBe("quadriceps");
    expect(names).not.toContain("whole_body");
    expect(names).toHaveLength(9);

    const list = screen.getByRole("list", { name: "Regions by exposure" });
    const buttons = within(list).getAllByRole("button").filter(isRegionRow);
    expect(buttons).toHaveLength(21);
    expect(buttons[0]).toHaveTextContent("Quadriceps");
    // 2026-12-02: the share of the reference to the nearest 5%; never an AU figure.
    expect(buttons[0]).toHaveTextContent("about 100%");
    expect(buttons[1]).toHaveTextContent("about 85%");
    expect(list.textContent).not.toMatch(/\bAU\b/);
    // 2026-12-02: no confidence word on any row; one statement of facts for the group.
    expect(list).not.toHaveTextContent(/confidence/i);
    expect(screen.getAllByTestId("region-group-basis")).toHaveLength(1);
    expect(screen.getByTestId("region-group-basis")).toHaveTextContent("From expert-set weights · 5 of 6 activities matched");
    expect(buttons[1]).toHaveTextContent("Glutes and hip abductors");
    expect(within(list).getByRole("button", { name: /^Shoulder/ })).toHaveAttribute("aria-pressed", "true");
    // The regions the engine produced nothing for come last, still as rows, reading 0%.
    const zeros = buttons.slice(9);
    expect(zeros.map((b) => b.getAttribute("data-region-row"))).toEqual([
      "achilles",
      "chest",
      "elbow",
      "foot",
      "forearm_wrist",
      "hand",
      "hip_flexors",
      "lumbar",
      "neck",
      "shin",
      "upper_arm",
      "upper_back",
    ]);
    for (const row of zeros) {
      expect(row).toHaveTextContent("0%");
    }
    // Rows are 56px tall (min-h-14) and the bar is relative to the largest region.
    expect(buttons[0]!.className).toContain("min-h-14");

    await user.click(buttons[1]!);
    expect(onSelect).toHaveBeenCalledWith("hip_glutes");
    // Without a previous week there is no delta line at all.
    expect(screen.queryByText(/vs last week/)).not.toBeInTheDocument();
  });

  it("filters to one load type", () => {
    render(
      <RegionList regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={vi.fn()} loadType="rotational" />,
    );
    const buttons = within(screen.getByRole("list", { name: "Regions by exposure" })).getAllByRole("button").filter(isRegionRow);
    expect(buttons[0]).toHaveTextContent("Trunk and obliques");
    expect(buttons[0]).toHaveTextContent("about 100%");
    expect(buttons[1]).toHaveTextContent("0%");
  });

  it("has an empty state and still lists every region as 0", () => {
    render(<RegionList regions={[]} selectedRegion={null} onSelect={vi.fn()} />);
    expect(screen.getByText("No region estimates yet.")).toBeInTheDocument();
    expect(within(screen.getByRole("list")).getAllByRole("button").filter(isRegionRow)).toHaveLength(21);
  });
});

describe("RegionDetail", () => {
  function renderDetail(regionId = "quadriceps", regions = WITH_DELTAS) {
    const onExplain = vi.fn();
    const onBack = vi.fn();
    const region = WEEKLY_LOAD_FIXTURE.regions.find((r) => r.region_id === regionId)!;
    const row = rankRegions(regions).find((r) => r.id === regionId)!;
    const utils = render(
      <RegionDetail region={region} row={row} source="reported" weekStart="2026-10-05" onBack={onBack} onExplain={onExplain} />,
    );
    return { ...utils, onExplain, onBack };
  }

  it("shows the level pill, the share with what it rests on and its source, the load types as names and what built it", async () => {
    const user = userEvent.setup();
    const { onExplain, onBack, container } = renderDetail();

    expect(screen.getByRole("region", { name: "Quadriceps" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Quadriceps" })).toBeInTheDocument();
    expect(screen.getByText("Detailed · Mon 5 Oct – Sun 11 Oct 2026")).toBeInTheDocument();
    const pill = screen.getByText("Very high");
    expect(pill).toHaveAttribute("data-level", "very_high");
    // The level word alone: what it is compared with is on the Science page (2026-12-03).
    expect(screen.queryByText("relative to your other regions this week")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "How Zamor works" })).toHaveAttribute("href", "/science#body-regions");

    expect(screen.getByText("Region this week")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("About 100%");
    expect(screen.getByRole("region", { name: "Quadriceps" }).textContent).not.toMatch(/\bAU\b/);
    expect(screen.getByTestId("load-stat-basis")).toHaveTextContent("From expert-set weights");
    expect(screen.getByRole("region", { name: "Quadriceps" })).not.toHaveTextContent(/confidence/i);
    expect(screen.getByText("Reported by you")).toBeInTheDocument();
    expect(screen.getByTestId("region-sessions")).toHaveTextContent("2 sessions this week");
    expect(screen.queryByText(/Each percentage is a share/)).not.toBeInTheDocument();
    // No change vs last week (review 4.2), though the row carries one.
    expect(screen.queryByTestId("region-delta")).not.toBeInTheDocument();

    // The "Type of load" block and the "Last 28 days" chart are gone (impl spec F1.7, review 4.2).
    expect(screen.queryByRole("region", { name: "Type of load" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Last 28 days" })).not.toBeInTheDocument();

    const built = screen.getByRole("region", { name: WHAT_BUILT_IT_HEADING });
    const contributors = within(built).getByRole("list", { name: "Contributing activities" });
    expect(within(contributors).getAllByRole("listitem")).toHaveLength(3);
    expect(within(built).getByText("Side-to-side groundstroke drill")).toBeInTheDocument();
    expect(within(built).getByText("about 45%")).toBeInTheDocument();
    expect(within(built).getByText("Back squat")).toBeInTheDocument();
    expect(within(built).getByText("about 30%")).toBeInTheDocument();
    // The default (`contributorShares`): the stacked bar, one segment per activity, and a share on every row.
    expect(within(built).getByTestId("contributor-bar").children).toHaveLength(3);
    for (const item of within(contributors).getAllByRole("listitem")) expect(item.textContent).toMatch(/\d+%/);

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(onExplain).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));
    expect(onBack).toHaveBeenCalledTimes(1);

    // No tip or advice text anywhere (docs/DESIGN.md section 1.5).
    expect(container.textContent).not.toMatch(/worth planning|you should|try to|consider/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("without contributorShares (the muscle view on Body) lists the activities with no bar and no percentage", async () => {
    // The API's `pct` is a share of the region's all-types total, not of the muscular estimate shown (DESIGN.md 16.20).
    const region = WEEKLY_LOAD_FIXTURE.regions.find((r) => r.region_id === "quadriceps")!;
    const row = rankRegions(WITH_DELTAS).find((r) => r.id === "quadriceps")!;
    const { container } = render(
      <RegionDetail region={region} row={row} source="reported" weekStart="2026-10-05" sessions={WEEKLY_SESSIONS_FIXTURE} onBack={vi.fn()} onExplain={vi.fn()} contributorShares={false} />,
    );
    const built = screen.getByRole("region", { name: WHAT_BUILT_IT_HEADING });
    expect(within(built).queryByTestId("contributor-bar")).not.toBeInTheDocument();
    const contributors = within(built).getByRole("list", { name: "Contributing activities" });
    // The same activities in the API's order, with their session counts and session links.
    const items = within(contributors).getAllByRole("listitem").filter((item) => item.parentElement === contributors);
    expect(items).toHaveLength(region.top_contributors.length);
    expect(items.map((item) => item.querySelector(".font-medium")?.textContent)).toEqual(region.top_contributors.map((contributor) => contributor.name));
    expect(contributors.textContent).not.toMatch(/%/);
    expect(within(built).queryByText("about 45%")).not.toBeInTheDocument();
    expect(within(built).getAllByTestId("contributor-sessions")).toHaveLength(region.top_contributors.length);
    expect(within(within(built).getByRole("list", { name: "Sessions with Back squat" })).getByRole("link")).toHaveAttribute("href", `/sessions/${FIXTURE_SESSION_IDS.saturday}`);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("links each contributor to the sessions behind it (canonical_ids, launch final L4)", async () => {
    const region = WEEKLY_LOAD_FIXTURE.regions.find((r) => r.region_id === "quadriceps")!;
    const row = rankRegions(WITH_DELTAS).find((r) => r.id === "quadriceps")!;
    const { container } = render(
      <RegionDetail region={region} row={row} source="reported" weekStart="2026-10-05" sessions={WEEKLY_SESSIONS_FIXTURE} onBack={vi.fn()} onExplain={vi.fn()} />,
    );
    const built = screen.getByRole("region", { name: WHAT_BUILT_IT_HEADING });
    const sideToSide = within(built).getByRole("list", { name: "Sessions with Side-to-side groundstroke drill" });
    const links = within(sideToSide).getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", `/sessions/${FIXTURE_SESSION_IDS.wednesday}`);
    expect(links[0]).toHaveTextContent(/Wed.*Tennis/);
    const squat = within(built).getByRole("list", { name: "Sessions with Back squat" });
    expect(within(squat).getByRole("link")).toHaveAttribute("href", `/sessions/${FIXTURE_SESSION_IDS.saturday}`);
    expect(within(built).getAllByTestId("contributor-sessions")).toHaveLength(region.top_contributors.length);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows no session list when the refs carry no canonical_ids (the shared view) or none are passed", () => {
    const region = WEEKLY_LOAD_FIXTURE.regions.find((r) => r.region_id === "quadriceps")!;
    const row = rankRegions(WITH_DELTAS).find((r) => r.id === "quadriceps")!;
    const shared = WEEKLY_SESSIONS_FIXTURE.map((item) => ({ ...item, canonical_ids: [] }));
    const { unmount } = render(
      <RegionDetail region={region} row={row} source="reported" weekStart="2026-10-05" sessions={shared} onBack={vi.fn()} onExplain={vi.fn()} />,
    );
    expect(screen.getByRole("list", { name: "Contributing activities" })).toBeInTheDocument();
    expect(screen.queryByTestId("contributor-sessions")).not.toBeInTheDocument();
    // The only link is the one to the Science page.
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(["/science#body-regions"]);
    unmount();
    render(<RegionDetail region={region} row={row} source="reported" weekStart="2026-10-05" onBack={vi.fn()} onExplain={vi.fn()} />);
    expect(screen.queryByTestId("contributor-sessions")).not.toBeInTheDocument();
  });

  it("sessionsForContributor matches by canonical id and tolerates refs without the field", () => {
    expect(sessionsForContributor(WEEKLY_SESSIONS_FIXTURE, "tennis_serve_practice").map((item) => item.session_id)).toEqual([FIXTURE_SESSION_IDS.monday]);
    expect(sessionsForContributor(WEEKLY_SESSIONS_FIXTURE, "unknown_activity")).toEqual([]);
    expect(sessionsForContributor(undefined, "back_squat")).toEqual([]);
    const withoutField = { ...WEEKLY_SESSIONS_FIXTURE[0]! };
    delete withoutField.canonical_ids;
    expect(sessionsForContributor([withoutField], "tennis_serve_practice")).toEqual([]);
  });

  it("handles a region with nothing this week", () => {
    const row = rankRegions(WEEKLY_LOAD_FIXTURE.regions).find((r) => r.id === "chest")!;
    render(
      <RegionDetail region={row.region} row={row} source={null} weekStart="2026-10-05" onBack={vi.fn()} onExplain={vi.fn()} />,
    );
    expect(screen.getByText("None")).toHaveAttribute("data-level", "rest");
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0%");
    expect(screen.getByText(NO_CONTRIBUTORS_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByTestId("region-delta")).not.toBeInTheDocument();
  });
});

describe("StaleNotice", () => {
  it("renders nothing when nothing is stale", () => {
    const { container } = render(<StaleNotice count={0} onRecompute={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("is one short line with Recompute", async () => {
    const user = userEvent.setup();
    const onRecompute = vi.fn();
    render(<StaleNotice count={2} onRecompute={onRecompute} />);

    expect(screen.getByRole("status")).toHaveTextContent(STALE_MESSAGE);
    expect(STALE_MESSAGE).toBe("Estimates use an older rule set.");
    // The explanation is on the Science page, not here (2026-12-03).
    expect(screen.getByRole("status").querySelectorAll("p")).toHaveLength(1);
    expect(screen.queryByText(/will be worked out again|Nothing you entered is changed/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Recompute" }));
    expect(onRecompute).toHaveBeenCalledTimes(1);
  });

  it("shows a busy state and an error", () => {
    render(<StaleNotice count={1} onRecompute={vi.fn()} recomputing error="Couldn't refresh." />);
    expect(screen.getByRole("button", { name: /Recompute/ })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't refresh.");
  });
});
