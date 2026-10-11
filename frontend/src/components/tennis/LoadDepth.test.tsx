/**
 * Phase 4 additions to the load screens: the serves card on Trends, the dominant-side split on
 * the shoulder/elbow/forearm detail (and its "set your dominant hand" prompt), regions that
 * dropped to zero, and the surface factor in the explain sheet.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { BodyScreen } from "@/components/load/BodyScreen";
import { ExplainPanel } from "@/components/load/ExplainPanel";
import { TrendsScreen } from "@/components/load/TrendsScreen";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { explainSession } from "@/lib/load/explain";
import { EXPERT_ESTIMATE_NOTE, NO_SERVES_MESSAGE, SET_HANDEDNESS_MESSAGE } from "@/lib/tennis/copy";
import { FIXTURE_DROPPED_WEEK_START, resetFixtureState, setFixtureHandedness } from "@/test/fixtureEndpoints";
import { CLAY_SIDE_TO_SIDE_FACTORS, FIXTURE_EMPTY_WEEK_START, SERVES_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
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
    expect(card).toHaveTextContent("Reported · A count you reported, not an estimate.");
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
      "Clay: impact x0.9, deceleration x1.1, expert estimate, not yet reviewed",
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
