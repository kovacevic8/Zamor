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
  TYPE_OF_LOAD_HEADING,
  sessionsForContributor,
  WHAT_BUILT_IT_HEADING,
} from "./RegionDetail";
import { DROPPED_TO_ZERO_LOAD_TYPE, NO_PREVIOUS_ESTIMATE, RegionList, describeRowDelta, describeRowFourWeek, sortedRegions } from "./RegionList";
import { STALE_MESSAGE, StaleNotice } from "./StaleNotice";

/**
 * This week's regions with the engine's "vs last week" deltas against a week with quadriceps 300
 * (so +37%), shoulder unchanged (about the same), hamstrings 200 (−20%), calves 0 and no chest.
 */
const WITH_DELTAS = regionsVsFixturePreviousWeek();

describe("RegionList: vs your average of the last 4 weeks (engine 0.2.4)", () => {
  it("adds the 4-week line under the vs-last-week delta and leaves it out without a baseline", () => {
    render(<RegionList regions={WITH_DELTAS} selectedRegion={null} onSelect={vi.fn()} />);
    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    const quads = within(list).getByRole("button", { name: /^Quadriceps/ });
    expect(quads).toHaveTextContent("+35% vs last week");
    expect(within(quads).getByTestId("region-four-week")).toHaveTextContent("about 20% above your average of the last 4 weeks");
    const hamstrings = within(list).getByRole("button", { name: /^Hamstrings/ });
    expect(within(hamstrings).getByTestId("region-four-week")).toHaveTextContent("about 25% below your average of the last 4 weeks");
    expect(within(within(list).getByRole("button", { name: /^Ankle/ })).queryByTestId("region-four-week")).not.toBeInTheDocument();
    expect(within(within(list).getByRole("button", { name: /^Chest/ })).queryByTestId("region-four-week")).not.toBeInTheDocument();
    const ranked = rankRegions(WEEKLY_LOAD_FIXTURE.regions);
    expect(describeRowFourWeek(ranked.find((row) => row.id === "hip_glutes")!)).toBe("about the same as your average of the last 4 weeks");
  });

  it("shows the 4-week line on the region detail as a sentence", () => {
    const ranked = rankRegions(WITH_DELTAS);
    const row = ranked.find((candidate) => candidate.id === "quadriceps")!;
    render(<RegionDetail region={row.region} row={row} source="reported" weekStart="2026-10-05" onBack={vi.fn()} onExplain={vi.fn()} />);
    expect(screen.getByTestId("region-delta")).toHaveTextContent("+35% vs last week");
    expect(screen.getByTestId("region-four-week")).toHaveTextContent("About 20% above your average of the last 4 weeks");
  });
});

describe("RegionList", () => {
  it("lists all 16 regions largest first, with the compact estimate, confidence dots and bars", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(<RegionList regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion="shoulder" onSelect={onSelect} />);

    const names = sortedRegions(WEEKLY_LOAD_FIXTURE.regions).map((r) => r.region_id);
    expect(names[0]).toBe("quadriceps");
    expect(names).not.toContain("whole_body");
    expect(names).toHaveLength(9);

    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    const buttons = within(list).getAllByRole("button");
    expect(buttons).toHaveLength(16);
    expect(buttons[0]).toHaveTextContent("Quadriceps");
    expect(buttons[0]).toHaveTextContent("Estimated 412 AU");
    expect(buttons[0]).toHaveTextContent("Medium confidence");
    expect(buttons[1]).toHaveTextContent("Glutes and hip abductors");
    expect(within(list).getByRole("button", { name: /^Shoulder/ })).toHaveAttribute("aria-pressed", "true");
    // The regions the engine produced nothing for come last, still as rows, reading 0 AU.
    const zeros = buttons.slice(9);
    expect(zeros.map((b) => b.getAttribute("data-region-row"))).toEqual([
      "achilles",
      "chest",
      "elbow",
      "forearm_wrist",
      "hip_flexors",
      "lumbar",
      "upper_back",
    ]);
    for (const row of zeros) {
      expect(row).toHaveTextContent("Estimated 0 AU");
      expect(row).toHaveTextContent("Confidence not available");
    }
    // Rows are 56px tall (min-h-14) and the bar is relative to the largest region.
    expect(buttons[0]!.className).toContain("min-h-14");

    await user.click(buttons[1]!);
    expect(onSelect).toHaveBeenCalledWith("hip_glutes");
    // Without a previous week there is no delta line at all.
    expect(screen.queryByText(/vs last week/)).not.toBeInTheDocument();
  });

  it("shows the engine's neutral 'vs last week' deltas", () => {
    render(
      <RegionList
        regions={WITH_DELTAS}
        selectedRegion={null}
        onSelect={vi.fn()}
      />,
    );
    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    expect(within(list).getByRole("button", { name: /^Quadriceps/ })).toHaveTextContent("+35% vs last week");
    expect(within(list).getByRole("button", { name: /^Shoulder/ })).toHaveTextContent("about the same as last week");
    expect(within(list).getByRole("button", { name: /^Hamstrings/ })).toHaveTextContent("−20% vs last week");
    expect(within(list).getByRole("button", { name: /^Calves/ })).toHaveTextContent(NO_PREVIOUS_ESTIMATE);
    // A region at 0 both weeks says nothing about last week.
    expect(within(list).getByRole("button", { name: /^Chest/ })).not.toHaveTextContent(/last week/);
    // Never red or green: the delta sits in the muted text colour.
    const delta = within(within(list).getByRole("button", { name: /^Quadriceps/ })).getByText("+35% vs last week");
    expect(delta.className).toContain("text-muted");
  });

  it("filters to one load type", () => {
    render(
      <RegionList regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={vi.fn()} loadType="rotational" />,
    );
    const buttons = within(screen.getByRole("list", { name: "Regions by estimated exposure" })).getAllByRole("button");
    expect(buttons[0]).toHaveTextContent("Trunk and obliques");
    expect(buttons[0]).toHaveTextContent("Estimated 190 AU");
    expect(buttons[1]).toHaveTextContent("Estimated 0 AU");
  });

  it("shows the filtered load type's change vs last week, hiding a null one (engine 0.3.2)", () => {
    render(<RegionList regions={regionsWithLoadTypeDeltas()} selectedRegion={null} onSelect={vi.fn()} loadType="deceleration" hadPrevious />);
    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    expect(within(list).getByRole("button", { name: /^Quadriceps/ })).toHaveTextContent("+40% vs last week");
    expect(within(list).getByRole("button", { name: /^Adductors/ })).toHaveTextContent("about the same as last week");
    // New this week (null): no line at all, not "no estimate last week".
    expect(within(list).getByRole("button", { name: /^Glutes/ })).not.toHaveTextContent(/last week/);
    expect(within(list).getByRole("button", { name: /^Knee/ })).toHaveTextContent(DROPPED_TO_ZERO_LOAD_TYPE);
    expect(within(list).getByRole("button", { name: /^Shoulder/ })).not.toHaveTextContent(/last week/);
    // The 4-week line stays for the totals only.
    expect(within(list).queryByTestId("region-four-week")).not.toBeInTheDocument();
  });

  it("describes a row's delta", () => {
    const [quads] = rankRegions(WITH_DELTAS);
    expect(describeRowDelta(quads!)).toBe("+35% vs last week");
    const [noPrevious] = rankRegions(WEEKLY_LOAD_FIXTURE.regions);
    expect(describeRowDelta(noPrevious!)).toBeNull();
  });

  it("has an empty state and still lists every region as 0", () => {
    render(<RegionList regions={[]} selectedRegion={null} onSelect={vi.fn()} />);
    expect(screen.getByText(/No matched activities this week/)).toBeInTheDocument();
    expect(within(screen.getByRole("list")).getAllByRole("button")).toHaveLength(16);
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

  it("shows the level pill, the total with confidence and source, the delta, the load types and what built it", async () => {
    const user = userEvent.setup();
    const { onExplain, onBack, container } = renderDetail();

    expect(screen.getByRole("region", { name: "Quadriceps" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Quadriceps" })).toBeInTheDocument();
    expect(screen.getByText("Detailed · Mon 5 Oct – Sun 11 Oct 2026")).toBeInTheDocument();
    const pill = screen.getByText("Very high");
    expect(pill).toHaveAttribute("data-level", "very_high");
    expect(screen.getByText("relative to your other regions this week")).toBeInTheDocument();

    expect(screen.getByText("Estimated region total")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("412 AU");
    expect(screen.getByText("Medium confidence")).toBeInTheDocument();
    expect(screen.getByText("Reported by you")).toBeInTheDocument();
    expect(screen.getByText("From 2 sessions this week.")).toBeInTheDocument();
    expect(screen.getByTestId("region-delta")).toHaveTextContent("+35% vs last week");
    // The standalone line starts with a capital when it is a sentence.
    expect(screen.getByTestId("region-delta").textContent?.charAt(0)).not.toMatch(/[a-z]/);

    const types = screen.getByRole("region", { name: TYPE_OF_LOAD_HEADING });
    expect(within(types).getByText("Muscular")).toBeInTheDocument();
    expect(within(types).getByText("236 AU · 57%")).toBeInTheDocument();
    expect(within(types).getByText("Deceleration")).toBeInTheDocument();
    expect(within(types).getByText("146 AU · 35%")).toBeInTheDocument();

    const built = screen.getByRole("region", { name: WHAT_BUILT_IT_HEADING });
    const contributors = within(built).getByRole("list", { name: "Contributing activities" });
    expect(within(contributors).getAllByRole("listitem")).toHaveLength(3);
    expect(within(built).getByText("Side-to-side groundstroke drill")).toBeInTheDocument();
    expect(within(built).getByText("190 AU · 46%")).toBeInTheDocument();
    expect(within(built).getByText("Back squat")).toBeInTheDocument();
    expect(within(built).getByText("132 AU · 32%")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(onExplain).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));
    expect(onBack).toHaveBeenCalledTimes(1);

    // No tip or advice text anywhere (docs/DESIGN.md section 1.5).
    expect(container.textContent).not.toMatch(/worth planning|you should|try to|consider/i);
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
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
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
    expect(screen.getByText("Rest")).toHaveAttribute("data-level", "rest");
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0 AU");
    expect(screen.getByText("Confidence not available")).toBeInTheDocument();
    expect(screen.getByText(NO_CONTRIBUTORS_MESSAGE)).toBeInTheDocument();
    expect(screen.queryByTestId("region-delta")).not.toBeInTheDocument();
  });
});

describe("StaleNotice", () => {
  it("renders nothing when nothing is stale", () => {
    const { container } = render(<StaleNotice count={0} onRecompute={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("explains and offers Recompute", async () => {
    const user = userEvent.setup();
    const onRecompute = vi.fn();
    render(<StaleNotice count={2} onRecompute={onRecompute} />);

    expect(screen.getByRole("status")).toHaveTextContent(STALE_MESSAGE);
    expect(screen.getByText("2 sessions will be refreshed.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Recompute" }));
    expect(onRecompute).toHaveBeenCalledTimes(1);
  });

  it("shows a busy state and an error", () => {
    render(<StaleNotice count={1} onRecompute={vi.fn()} recomputing error="Couldn't refresh." />);
    expect(screen.getByRole("button", { name: /Recompute/ })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't refresh.");
    expect(screen.getByText("1 session will be refreshed.")).toBeInTheDocument();
  });
});
