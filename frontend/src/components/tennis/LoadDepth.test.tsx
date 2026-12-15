/**
 * Phase 4 additions to the load screens: the serves card on Trends, regions that dropped to
 * zero, the surface factor in the explain sheet. Since the medical-biomechanics review (4.2,
 * 2026-12-04) the dominant-side percentage (region detail, session load card), its "set your
 * dominant hand" prompt and the surface-adjusted note are no longer shown; these tests assert so.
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
import {
  FIXTURE_DROPPED_WEEK_START,
  FIXTURE_SURFACE_REGIONS,
  FIXTURE_SURFACE_WEEK_START,
  me,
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
import { NO_SERVES_SHORT, ServesCard } from "./ServesCard";

describe("ServesCard (AC4.5)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("shows the weekly count as Reported, with its source, the day strip and both comparisons", async () => {
    const { container } = render(
      <main>
        <ServesCard serves={SERVES_FIXTURE} />
      </main>,
    );
    const card = screen.getByRole("region", { name: "Serves" });
    expect(within(card).getByTestId("serves-total")).toHaveTextContent("80 serves");
    expect(card).toHaveTextContent("Reported · A count from your log, not a load estimate.");
    expect(card).not.toHaveTextContent(/confidence/i);
    expect(within(card).getByText("Reported by you")).toBeInTheDocument();
    expect(within(card).getByTestId("serves-vs-last-week")).toHaveTextContent("+15% vs last week");
    expect(within(card).getByTestId("serves-vs-4-weeks")).toHaveTextContent("About 20% fewer than your average of the last 4 weeks");
    const days = within(within(card).getByRole("list", { name: "Serves by day" })).getAllByTestId("serve-day");
    expect(days).toHaveLength(7);
    expect(days[0]).toHaveTextContent("Mon 5 Oct: 80 serves");
    expect(days[1]).toHaveTextContent("Tue 6 Oct: 0 serves");
    // The number under each bar carries its unit (review 2.1), never a bare figure.
    expect(within(card).getAllByTestId("serve-day-value").map((el) => el.textContent).slice(0, 2)).toEqual(["80 serves", "0 serves"]);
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
    expect(within(card).getByText(NO_SERVES_SHORT)).toBeInTheDocument();
    expect(within(card).queryByText(/confidence/)).not.toBeInTheDocument();
    expect(within(card).queryByTestId("serves-vs-last-week")).not.toBeInTheDocument();
  });
});

describe("No dominant-side percentage on the region detail (medical-biomechanics review 4.2)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    setPathname("/body");
  });

  it("shows no split card on the shoulder, though the API sends a split", async () => {
    setSearch("start=2026-10-05&region=shoulder");
    const { container } = render(
      <main>
        <AthleteProvider>
          <BodyScreen />
        </AthleteProvider>
      </main>,
    );
    const detail = await screen.findByRole("region", { name: "Shoulder" });
    expect(screen.queryByTestId("side-split")).not.toBeInTheDocument();
    expect(detail).not.toHaveTextContent(/dominant/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows no 'set your dominant hand' prompt either when the hand is not set", async () => {
    setFixtureHandedness(null);
    setSearch("start=2026-10-05&region=shoulder");
    render(
      <AthleteProvider>
        <BodyScreen />
      </AthleteProvider>,
    );
    await screen.findByRole("heading", { level: 1, name: "Shoulder" });
    expect(screen.queryByTestId("side-split")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /dominant hand/i })).not.toBeInTheDocument();
  });
});

describe("Regions that dropped to zero (engine 0.3.0)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    setPathname("/body");
  });

  it("lists the region at 0% with no line about last week (review 4.2)", async () => {
    const user = userEvent.setup();
    setSearch(`start=${FIXTURE_DROPPED_WEEK_START}`);
    render(<BodyScreen />);
    await screen.findByRole("heading", { name: "Muscle groups, estimated" });
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const row = document.querySelector<HTMLElement>('[data-region-row="elbow"]');
    expect(row).not.toBeNull();
    expect(row).toHaveTextContent("Elbow");
    expect(row).toHaveTextContent("0%");
    expect(row).not.toHaveTextContent(/last week/);
    expect(row?.textContent).not.toMatch(/100%|recovered|rested|fresh/i);

    await user.click(row!);
    const detail = screen.getByRole("region", { name: "Elbow" });
    expect(within(detail).getByTestId("load-stat-value")).toHaveTextContent("0%");
    expect(within(detail).queryByTestId("region-delta")).not.toBeInTheDocument();
    expect(within(detail).queryByTestId("region-four-week")).not.toBeInTheDocument();
  });
});

describe("No surface factor or dominant-side share in the explain sheet (medical-biomechanics review 4.2)", () => {
  it("lists neither the clay multipliers nor the dominant-side share, though the estimate stores them", () => {
    const clay = {
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      activities: SESSION_LOAD_EXPLANATION_FIXTURE.activities.map((activity, index) =>
        index === 0 ? { ...activity, factors: CLAY_SIDE_TO_SIDE_FACTORS } : activity,
      ),
    };
    render(<ExplainPanel open content={explainSession(clay)} onClose={vi.fn()} />);
    const sheet = screen.getByRole("dialog");
    expect(screen.queryByTestId("explain-estimate-notes")).not.toBeInTheDocument();
    expect(sheet).not.toHaveTextContent(/impact x0\.9/);
    expect(sheet).not.toHaveTextContent(/Dominant-side share/i);
    expect(sheet).not.toHaveTextContent(/x1 for every load type/);
    // The rest of the breakdown is still there.
    expect(sheet).toHaveTextContent(/Unit scale for this activity/);
  });
});

describe("No surface-adjustment note (medical-biomechanics review 4.2)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("is not on the Body rows or an adjusted region's detail, though the API flags them", async () => {
    const user = userEvent.setup();
    setPathname("/body");
    setSearch(`start=${FIXTURE_SURFACE_WEEK_START}`);
    const { container } = render(
      <main>
        <BodyScreen />
      </main>,
    );
    await screen.findByRole("heading", { name: "Muscle groups, estimated" });
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(FIXTURE_SURFACE_REGIONS.has("knee")).toBe(true);
    expect(screen.queryByTestId("surface-adjusted-note")).not.toBeInTheDocument();
    expect(container).not.toHaveTextContent(/surface adjustment/i);
    await user.click(document.querySelector<HTMLElement>('[data-region-row="knee"]')!);
    const detail = screen.getByRole("region", { name: /^Knee/ });
    expect(detail).not.toHaveTextContent(/surface adjustment/i);
  });

  it("is not on a RegionList whose regions are all flagged", () => {
    const regions = WEEKLY_LOAD_FIXTURE.regions.map((region) => ({ ...region, surface_adjusted: true }));
    render(<RegionList regions={regions} selectedRegion={null} onSelect={vi.fn()} />);
    expect(screen.queryByTestId("surface-adjusted-note")).not.toBeInTheDocument();
  });

  it("is not on Trends for an adjusted week", async () => {
    setPathname("/trends");
    setSearch(`start=${FIXTURE_SURFACE_WEEK_START}`);
    const { container } = render(<TrendsScreen />);
    await screen.findByText("Weekly total");
    expect(screen.queryByTestId("surface-adjusted-note")).not.toBeInTheDocument();
    expect(container).not.toHaveTextContent(/surface adjustment/i);
  });
});

describe("No dominant-side percentage in the session load card (medical-biomechanics review 4.2)", () => {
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

  it("shows no split, though the API sends one", async () => {
    const { container } = renderCard(SESSION_LOAD_EXPLANATION_FIXTURE);
    await vi.waitFor(() => expect(vi.mocked(me)).toHaveBeenCalled());
    await act(() => new Promise((resolve) => setTimeout(resolve, 10)));
    expect(screen.queryByTestId("session-side-split")).not.toBeInTheDocument();
    expect(container).not.toHaveTextContent(/of this tennis load was on your dominant/i);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows no 'set your dominant hand' prompt when the hand is not set", async () => {
    setFixtureHandedness(null);
    renderCard({ ...SESSION_LOAD_EXPLANATION_FIXTURE, side_split: {} });
    await vi.waitFor(() => expect(vi.mocked(me)).toHaveBeenCalled());
    await act(() => new Promise((resolve) => setTimeout(resolve, 10)));
    expect(screen.queryByTestId("session-side-split")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /dominant hand/i })).not.toBeInTheDocument();
  });
});

describe("ServesCard: match play counts (2026-12-02)", () => {
  const TENNIS = {
    sets: 5,
    matches: 3,
    matches_without_score: 1,
    match_minutes: 180,
    match_activities_without_minutes: 1,
    match_minutes_source: "reported" as const,
    games_played: 41,
    matches_without_games: 2,
    previous_week_games_played: 18,
    serves_estimated_from_sets: 120,
    sets_behind_serve_estimate: 3,
    serves_per_set_assumed: 40,
    serves_estimate_confidence: 0.5,
    serves_estimate_source: "reported" as const,
    previous_week_sets: 2,
    previous_week_match_minutes: 50,
    serves_estimate_label: "Estimated",
    serves_estimate_note: "Assumes about 40 serves per set. Counts per set vary a lot between players and are usually lower in women's matches.",
    label: "Reported",
  };

  it("shows sets and match minutes as stated counts, and the serve estimate as an estimate with its assumption", async () => {
    const { container } = render(
      <main>
        <ServesCard serves={SERVES_FIXTURE} tennis={TENNIS} />
      </main>,
    );
    const block = screen.getByRole("region", { name: "Match play this week" });
    // Said once, on the card's own label, not again under this heading (2026-12-03).
    expect(block).not.toHaveTextContent("Counts from your log, not load estimates.");
    const sets = within(block).getByTestId("match-sets");
    expect(sets).toHaveTextContent("Sets played");
    expect(sets).toHaveTextContent("5 sets");
    expect(sets).toHaveTextContent("Stated · from the scores of your matches");
    expect(sets).toHaveTextContent("1 match without a score is not counted.");
    const minutes = within(block).getByTestId("match-minutes");
    expect(minutes).toHaveTextContent("180 min");
    expect(minutes).toHaveTextContent("Stated · from the duration of your match activities");
    expect(minutes).toHaveTextContent("1 match without a duration is not counted.");
    const estimate = within(block).getByTestId("match-serves-estimate");
    expect(estimate).toHaveTextContent("Match serves, estimated");
    expect(estimate).toHaveTextContent("about 120 serves");
    expect(estimate).toHaveTextContent("Estimate · from the 3 sets of matches with no serve count");
    // The API's fixed note on the assumption (engine 0.8.0), verbatim.
    expect(estimate).toHaveTextContent(TENNIS.serves_estimate_note);
    // The assumption is printed once (2026-12-04): the card used to add its own "Assumes about 40
    // serves per set for the 3 sets..." line above the API's note, which says the same.
    expect(estimate.textContent?.match(/Assumes about 40 serves per set/g)).toHaveLength(1);
    expect(estimate).toHaveTextContent("Not added to the serve count above");
    // The stated total is untouched by the estimate.
    expect(screen.getByTestId("serves-total")).toHaveTextContent("80 serves");
    expect(within(block).getByTestId("match-play-last-week")).toHaveTextContent("Last week: 2 sets, 50 min of match play.");
    // Plain counts: never AU, no limit or target, no banned wording.
    expect(block.textContent).not.toMatch(/\bAU\b|safe|limit|too many|target|threshold/i);
    expect(block.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows the week's games played as a stated count, with last week beside it and the matches without games", () => {
    render(<ServesCard serves={SERVES_FIXTURE} tennis={TENNIS} />);
    const games = within(screen.getByRole("region", { name: "Match play this week" })).getByTestId("match-games");
    expect(games).toHaveTextContent("Games played");
    expect(games).toHaveTextContent("41 games");
    expect(games).toHaveTextContent("Stated · as entered on your matches");
    expect(games).toHaveTextContent("Last week: 18 games");
    expect(games).toHaveTextContent("2 matches without games entered");
    expect(games.textContent).not.toMatch(/\bAU\b|safe|limit|too many|target|threshold/i);
    expect(games.textContent).not.toMatch(BANNED_WORDING);
  });

  it("words one game and one match in the singular, and says nothing when every match has games", () => {
    const { unmount } = render(<ServesCard serves={SERVES_FIXTURE} tennis={{ ...TENNIS, games_played: 1, matches_without_games: 1, previous_week_games_played: 0 }} />);
    expect(screen.getByTestId("match-games")).toHaveTextContent("1 game");
    expect(screen.getByTestId("match-games")).toHaveTextContent("1 match without games entered");
    // Last week had a session and no games: a real 0, shown.
    expect(screen.getByTestId("match-games")).toHaveTextContent("Last week: 0 games");
    unmount();
    render(<ServesCard serves={SERVES_FIXTURE} tennis={{ ...TENNIS, matches_without_games: 0 }} />);
    expect(screen.getByTestId("match-games")).not.toHaveTextContent(/without games/);
  });

  it("leaves last week's games out when the API has none (null) or the week is still in progress", () => {
    const { unmount } = render(<ServesCard serves={SERVES_FIXTURE} tennis={{ ...TENNIS, previous_week_games_played: null }} />);
    expect(screen.getByTestId("match-games")).toHaveTextContent("41 games");
    expect(screen.getByTestId("match-games")).not.toHaveTextContent(/Last week/);
    unmount();
    render(<ServesCard serves={SERVES_FIXTURE} inProgress tennis={TENNIS} />);
    expect(screen.getByTestId("match-games")).not.toHaveTextContent(/Last week/);
  });

  it("shows no games row until games are entered on a match", () => {
    render(<ServesCard serves={SERVES_FIXTURE} tennis={{ ...TENNIS, games_played: 0, matches_without_games: 3, previous_week_games_played: null }} />);
    expect(screen.getByTestId("match-sets")).toBeInTheDocument();
    expect(screen.queryByTestId("match-games")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Match play this week" })).not.toHaveTextContent(/without games/);
  });

  it("falls back to its own assumption sentence, once, when the API sends no note", () => {
    render(<ServesCard serves={SERVES_FIXTURE} tennis={{ ...TENNIS, serves_estimate_note: "" }} />);
    const estimate = screen.getByTestId("match-serves-estimate");
    expect(estimate).toHaveTextContent("Estimate · Assumes about 40 serves per set for the 3 sets of matches with no serve count.");
    expect(estimate.textContent?.match(/Assumes about 40 serves per set/g)).toHaveLength(1);
  });

  it("shows no estimate when every match has a stated serve count, and no last week while the week is in progress", () => {
    render(<ServesCard serves={SERVES_FIXTURE} inProgress tennis={{ ...TENNIS, serves_estimated_from_sets: 0, sets_behind_serve_estimate: 0, serves_estimate_confidence: null, serves_estimate_source: null }} />);
    expect(screen.queryByTestId("match-serves-estimate")).not.toBeInTheDocument();
    expect(screen.queryByTestId("match-play-last-week")).not.toBeInTheDocument();
    expect(screen.getByTestId("match-sets")).toHaveTextContent("5 sets");
  });

  it("says when a match duration was not stated by the athlete", () => {
    render(<ServesCard serves={SERVES_FIXTURE} tennis={{ ...TENNIS, match_minutes_source: "ai_estimated" }} />);
    expect(screen.getByTestId("match-minutes")).toHaveTextContent("Not all stated: a duration was assumed or imported · from the duration of your match activities");
  });

  it("renders no match play block in a week without a match, or without the counts (a shared view)", () => {
    const none = { ...TENNIS, sets: 0, matches: 0, matches_without_score: 0, match_minutes: 0, match_activities_without_minutes: 0, serves_estimated_from_sets: 0 };
    const { rerender } = render(<ServesCard serves={SERVES_FIXTURE} tennis={none} />);
    expect(screen.queryByTestId("match-play")).not.toBeInTheDocument();
    rerender(<ServesCard serves={SERVES_FIXTURE} />);
    expect(screen.queryByTestId("match-play")).not.toBeInTheDocument();
  });
});
