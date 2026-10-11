/**
 * Phase 4 additions to the load screens: the serves card on Trends, the dominant-side split on
 * the shoulder/elbow/forearm detail (and its "set your dominant hand" prompt), regions that
 * dropped to zero, the surface factor in the explain sheet, the surface-adjusted note (engine
 * 0.3.1) on Body and Trends, and the session's split in the session load card.
 */
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { BodyScreen } from "@/components/load/BodyScreen";
import { RegionList } from "@/components/load/RegionList";
import { SessionLoadCard } from "@/components/session/SessionLoadCard";
import { ExplainPanel } from "@/components/load/ExplainPanel";
import { TrendsScreen } from "@/components/load/TrendsScreen";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { explainSession } from "@/lib/load/explain";
import { EXPERT_ESTIMATE_NOTE, NO_SERVES_MESSAGE, SET_HANDEDNESS_MESSAGE, SIDE_SPLIT_HEADING, SURFACE_ADJUSTED_NOTE } from "@/lib/tennis/copy";
import {
  FIXTURE_DROPPED_WEEK_START,
  FIXTURE_SURFACE_REGIONS,
  FIXTURE_SURFACE_WEEK_START,
  me,
  getWeeklyLoad,
  resetFixtureState,
  setFixtureHandedness,
} from "@/test/fixtureEndpoints";
import {
  CLAY_SIDE_TO_SIDE_FACTORS,
  FIXTURE_EMPTY_WEEK_START,
  SERVES_FIXTURE,
  SESSION_LOAD_EXPLANATION_FIXTURE,
  WEEKLY_LOAD_FIXTURE,
} from "@/test/loadFixtures";
import type { SessionLoadExplanation } from "@/lib/api/types";
import { BANNED_WORDING } from "@/test/wording";
import { ServesCard } from "./ServesCard";

describe("ServesCard (AC4.5)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("shows the weekly count as Reported, with confidence, source, the day strip and both comparisons", async () => {
    const { container } = render(
      <main>
        <ServesCard serves={SERVES_FIXTURE} />
      </main>,
    );
    const card = screen.getByRole("region", { name: "Serves" });
    expect(within(card).getByTestId("serves-total")).toHaveTextContent("80 serves");
    expect(card).toHaveTextContent("Reported · A count from your log, not a load estimate.");
    expect(within(card).getByText("High confidence")).toBeInTheDocument();
    expect(within(card).getByText("Reported by you")).toBeInTheDocument();
    expect(within(card).getByTestId("serves-vs-last-week")).toHaveTextContent("+15% vs last week");
    expect(within(card).getByTestId("serves-vs-4-weeks")).toHaveTextContent("About 20% fewer than your average of the last 4 weeks");
    const days = within(within(card).getByRole("list", { name: "Serves by day" })).getAllByTestId("serve-day");
    expect(days).toHaveLength(7);
    expect(days[0]).toHaveTextContent("Mon 5 Oct: 80 serves");
    expect(days[1]).toHaveTextContent("Tue 6 Oct: 0 serves");
    // Never AU, never risk framing, never a "safe" number.
    expect(card.textContent).not.toMatch(/\bAU\b|safe|limit|too many/i);
    expect(card.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("says how serves are counted when there are none, without a confidence or comparisons", async () => {
    setPathname("/trends");
    setSearch(`start=${FIXTURE_EMPTY_WEEK_START}`);
    render(<TrendsScreen />);
    const card = await screen.findByTestId("serves-card");
    expect(within(card).getByTestId("serves-total")).toHaveTextContent("0 serves");
    expect(within(card).getByText(NO_SERVES_MESSAGE)).toBeInTheDocument();
    expect(within(card).queryByText(/confidence/)).not.toBeInTheDocument();
    expect(within(card).queryByTestId("serves-vs-last-week")).not.toBeInTheDocument();
  });
});

describe("Dominant-side split on the region detail (AC4.6)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    setPathname("/body");
  });

  it("shows the split rounded to 5 with its confidence and the expert-estimate flag", async () => {
    setSearch("start=2026-10-05&region=shoulder");
    const { container } = render(
      <main>
        <AthleteProvider>
          <BodyScreen />
        </AthleteProvider>
      </main>,
    );
    const split = await screen.findByTestId("side-split");
    expect(within(split).getByTestId("side-split-text")).toHaveTextContent(
      "About 75% of this estimated tennis load was on your dominant (right) side",
    );
    expect(within(split).getByText("Medium confidence")).toBeInTheDocument();
    expect(within(split).getByText("Expert estimate, not yet reviewed")).toBeInTheDocument();
    expect(split.textContent).not.toMatch(BANNED_WORDING);
    expect(split.textContent).not.toMatch(/better|worse|good|bad|uneven|lopsided|problem/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("links to /you when the dominant hand is not set", async () => {
    setFixtureHandedness(null);
    setSearch("start=2026-10-05&region=shoulder");
    render(
      <AthleteProvider>
        <BodyScreen />
      </AthleteProvider>,
    );
    const split = await screen.findByTestId("side-split");
    expect(within(split).getByRole("link", { name: SET_HANDEDNESS_MESSAGE })).toHaveAttribute("href", "/you");
    expect(within(split).queryByTestId("side-split-text")).not.toBeInTheDocument();
  });

  it("is absent from regions that are not shoulder, elbow or forearm", async () => {
    setSearch("start=2026-10-05&region=quadriceps");
    render(
      <AthleteProvider>
        <BodyScreen />
      </AthleteProvider>,
    );
    await screen.findByRole("heading", { level: 1, name: "Quadriceps" });
    expect(screen.queryByTestId("side-split")).not.toBeInTheDocument();
  });
});

describe("Regions that dropped to zero (engine 0.3.0)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    setPathname("/body");
  });

  it("lists the region with 0 AU estimated and a neutral 'down from last week' line", async () => {
    const user = userEvent.setup();
    setSearch(`start=${FIXTURE_DROPPED_WEEK_START}`);
    render(<BodyScreen />);
    await screen.findByRole("heading", { name: "Estimated exposure by region" });
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const row = document.querySelector<HTMLElement>('[data-region-row="elbow"]');
    expect(row).not.toBeNull();
    expect(row).toHaveTextContent("Elbow");
    expect(row).toHaveTextContent("Estimated 0 AU");
    expect(row).toHaveTextContent("down from last week, no logged load this week");
    expect(row?.textContent).not.toMatch(/100%|recovered|rested|fresh/i);

    await user.click(row!);
    const detail = screen.getByRole("region", { name: "Elbow" });
    expect(within(detail).getByTestId("load-stat-value")).toHaveTextContent("0 AU");
    expect(within(detail).getByTestId("region-delta")).toHaveTextContent("Down from last week, no logged load this week");
    expect(within(detail).queryByTestId("region-four-week")).not.toBeInTheDocument();
  });
});

describe("Surface factor in the explain sheet (AC4.1)", () => {
  it("shows the clay multipliers and the dominant-side share, each flagged as an expert estimate", () => {
    const clay = {
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      activities: SESSION_LOAD_EXPLANATION_FIXTURE.activities.map((activity, index) =>
        index === 0 ? { ...activity, factors: CLAY_SIDE_TO_SIDE_FACTORS } : activity,
      ),
    };
    render(<ExplainPanel open content={explainSession(clay)} onClose={vi.fn()} />);
    const notes = screen.getAllByTestId("explain-estimate-notes");
    expect(within(notes[0]!).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "Clay: impact x0.9, expert estimate, not yet reviewed",
      `Dominant-side share: 60%, ${EXPERT_ESTIMATE_NOTE}`,
    ]);
    // The point-play activity was on a hard court: no adjustment, still flagged.
    expect(within(notes[1]!).getAllByRole("listitem")[0]).toHaveTextContent("Hard: x1 for every load type, expert estimate, not yet reviewed");
  });

  it("shows nothing extra for an estimate from before engine 0.3.0", () => {
    const old = {
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      activities: SESSION_LOAD_EXPLANATION_FIXTURE.activities.map((activity) =>
        activity.factors ? { ...activity, factors: { ...activity.factors, surface: undefined, surface_multipliers: undefined, dominant_side_share: undefined } } : activity,
      ),
    };
    render(<ExplainPanel open content={explainSession(old)} onClose={vi.fn()} />);
    expect(screen.queryByTestId("explain-estimate-notes")).not.toBeInTheDocument();
  });
});

describe("Surface-adjusted note (engine 0.3.1)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("marks the adjusted region rows, and only those, in the Detailed list", async () => {
    const user = userEvent.setup();
    setPathname("/body");
    setSearch(`start=${FIXTURE_SURFACE_WEEK_START}`);
    const { container } = render(
      <main>
        <BodyScreen />
      </main>,
    );
    await screen.findByRole("heading", { name: "Estimated exposure by region" });
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const notes = screen.getAllByTestId("surface-adjusted-note");
    const marked = notes.map((note) => note.closest<HTMLElement>("[data-region-row]")?.dataset.regionRow);
    expect(new Set(marked)).toEqual(new Set(FIXTURE_SURFACE_REGIONS));
    for (const note of notes) expect(note).toHaveTextContent(SURFACE_ADJUSTED_NOTE);
    expect(await runAxe(container)).toHaveNoViolations();

    // The detail of an adjusted region carries it; an unadjusted one does not.
    expect(FIXTURE_SURFACE_REGIONS.has("knee")).toBe(true);
    expect(FIXTURE_SURFACE_REGIONS.has("quadriceps")).toBe(false); // deceleration only: not adjusted on clay
    await user.click(document.querySelector<HTMLElement>('[data-region-row="knee"]')!);
    const detail = screen.getByRole("region", { name: /^Knee/ });
    expect(within(detail).getByTestId("surface-adjusted-note")).toHaveTextContent(SURFACE_ADJUSTED_NOTE);
  });

  it("is absent from the detail of a region without an adjustment", async () => {
    setPathname("/body");
    setSearch(`start=${FIXTURE_SURFACE_WEEK_START}&region=shoulder`);
    render(<BodyScreen />);
    await screen.findByRole("heading", { level: 1, name: "Shoulder" });
    expect(screen.queryByTestId("surface-adjusted-note")).not.toBeInTheDocument();
  });

  it("is left out under a load-type filter, where the region-level flag would not apply", () => {
    const regions = WEEKLY_LOAD_FIXTURE.regions.map((region) => ({ ...region, surface_adjusted: true }));
    const { rerender } = render(<RegionList regions={regions} selectedRegion={null} onSelect={vi.fn()} />);
    expect(screen.getAllByTestId("surface-adjusted-note").length).toBeGreaterThan(0);
    rerender(<RegionList regions={regions} selectedRegion={null} onSelect={vi.fn()} loadType="deceleration" />);
    expect(screen.queryByTestId("surface-adjusted-note")).not.toBeInTheDocument();
  });

  it("shows once on Trends for an adjusted week, and not for a week without one", async () => {
    setPathname("/trends");
    setSearch(`start=${FIXTURE_SURFACE_WEEK_START}`);
    const adjusted = render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");
    expect(screen.getByTestId("surface-adjusted-note")).toHaveTextContent(SURFACE_ADJUSTED_NOTE);
    adjusted.unmount();

    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");
    expect(vi.mocked(getWeeklyLoad)).toHaveBeenCalledWith("2026-10-05");
    expect(screen.queryByTestId("surface-adjusted-note")).not.toBeInTheDocument();
  });
});

describe("Dominant-side split in the session load card (engine 0.3.0, section 8.4)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    setPathname("/sessions/s-1");
  });

  function renderCard(data: SessionLoadExplanation) {
    return render(
      <main>
        <AthleteProvider>
          <SessionLoadCard state={{ data, loading: false, error: null, reload: vi.fn() }} />
        </AthleteProvider>
      </main>,
    );
  }

  it("lists each split region with its descriptor, confidence, expert-estimate badge and unsplit line", async () => {
    const data: SessionLoadExplanation = {
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      side_split: {
        ...SESSION_LOAD_EXPLANATION_FIXTURE.side_split,
        forearm_wrist: { ...SESSION_LOAD_EXPLANATION_FIXTURE.side_split!.forearm_wrist!, unsplit: 12.4 },
      },
    };
    const { container } = renderCard(data);
    const section = screen.getByRole("region", { name: SIDE_SPLIT_HEADING });
    const items = within(section).getAllByRole("listitem");
    expect(items.map((item) => item.dataset.regionId)).toEqual(["shoulder", "forearm_wrist"]);
    expect(items[0]).toHaveTextContent("Shoulder");
    expect(within(items[0]!).getByTestId("side-split-text")).toHaveTextContent(
      "About 70% of this estimated tennis load was on your dominant (right) side",
    );
    expect(within(items[0]!).getByText("Medium confidence")).toBeInTheDocument();
    expect(within(items[0]!).getByText("Expert estimate, not yet reviewed")).toBeInTheDocument();
    expect(within(items[0]!).queryByTestId("side-split-unsplit")).not.toBeInTheDocument();
    expect(within(items[1]!).getByTestId("side-split-text")).toHaveTextContent("About 65% of this estimated tennis load");
    expect(within(items[1]!).getByTestId("side-split-unsplit")).toHaveTextContent(
      "Estimated 12 AU of this region came from activities without a side estimate and is not split.",
    );
    expect(section.textContent).not.toMatch(BANNED_WORDING);
    expect(section.textContent).not.toMatch(/better|worse|good|bad|uneven|lopsided|problem/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows nothing for an empty or missing split when the dominant hand is set", async () => {
    const { unmount } = renderCard({ ...SESSION_LOAD_EXPLANATION_FIXTURE, side_split: {} });
    // Let the profile load, so the dominant hand is known to be set rather than still loading.
    await vi.waitFor(() => expect(vi.mocked(me)).toHaveBeenCalled());
    await act(() => new Promise((resolve) => setTimeout(resolve, 10)));
    expect(screen.queryByTestId("session-side-split")).not.toBeInTheDocument();
    unmount();
    renderCard({ ...SESSION_LOAD_EXPLANATION_FIXTURE, side_split: undefined });
    expect(screen.queryByTestId("session-side-split")).not.toBeInTheDocument();
  });

  it("links to /you when the dominant hand is not set", async () => {
    setFixtureHandedness(null);
    renderCard({ ...SESSION_LOAD_EXPLANATION_FIXTURE, side_split: {} });
    const section = await screen.findByTestId("session-side-split");
    expect(within(section).getByRole("link", { name: SET_HANDEDNESS_MESSAGE })).toHaveAttribute("href", "/you");
    expect(within(section).queryByTestId("side-split-text")).not.toBeInTheDocument();
  });
});
