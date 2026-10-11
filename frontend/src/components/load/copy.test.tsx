/**
 * docs/SAFETY_AND_LANGUAGE.md: load is never "risk"; no diagnosis, injury prediction or alarm
 * framing, and no weight-loss or calorie wording (minors), anywhere in the Phase 2 and 3 copy.
 * Checked two ways: every string literal in the source files (the load screens, Today and the
 * check-in, the session components, the soreness log, the profile), and the rendered text of
 * the Trends (with the narrative), Body (in log mode, with the guidance), Today, You and
 * session-detail screens with every panel open.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: async () => (await import("@/test/loadFixtures")).SESSION_DETAIL_FIXTURE,
}));

import { SessionDetailScreen } from "@/components/session/SessionDetailScreen";
import { SESSION_LOAD_HEADING } from "@/components/session/SessionLoadCard";
import { LOG_SORENESS_LABEL } from "@/components/soreness/SorenessLogControl";
import { LOG_IT_LABEL, SORENESS_SHEET_TITLE } from "@/components/soreness/SorenessSheet";
import { BodyThisWeek } from "@/components/today/BodyThisWeek";
import { CheckinCard, SAVE_CHECKIN_LABEL } from "@/components/today/CheckinCard";
import { YouScreen } from "@/components/you/YouScreen";
import { SAVED_PHRASES_LABEL } from "@/components/you/VocabularyList";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { FIXTURE_FALLBACK_REPORT_START, FIXTURE_TODAY } from "@/test/phase3Fixtures";
import { BANNED_WORDING, SAFE_FALLBACK, withoutSafeFallback } from "@/test/wording";
import { PICKER_TITLE } from "./ActivityPicker";
import { BodyScreen, SORENESS_RECENT_LABEL } from "./BodyScreen";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { NARRATIVE_HEADING } from "./NarrativeCard";
import { BACK_TO_REGIONS_LABEL } from "./RegionDetail";
import { TrendsScreen } from "./TrendsScreen";
import { HistoryScreen } from "@/components/history/HistoryScreen";
import { TournamentDetailScreen } from "@/components/tennis/TournamentDetailScreen";
import { MatchesCard } from "@/components/tennis/MatchesCard";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { ExplainPanel } from "./ExplainPanel";
import { explainSession } from "@/lib/load/explain";
import { CLAY_SIDE_TO_SIDE_FACTORS, SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { FIXTURE_DROPPED_WEEK_START, FIXTURE_SURFACE_WEEK_START, setFixtureHandedness } from "@/test/fixtureEndpoints";
import { SessionLoadCard } from "@/components/session/SessionLoadCard";
import { SURFACE_ADJUSTED_NOTE } from "@/lib/tennis/copy";
import { TOURNAMENT_IDS } from "@/test/tennisFixtures";


function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((entry) => {
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) return walk(path);
    return /\.(ts|tsx)$/.test(entry) && !entry.endsWith(".test.ts") && !entry.endsWith(".test.tsx") ? [path] : [];
  });
}

const NEW_SOURCE_DIRS = [
  join(__dirname),
  join(__dirname, "..", "..", "lib", "load"),
  join(__dirname, "..", "session"),
  join(__dirname, "..", "..", "lib", "session"),
  join(__dirname, "..", "today"),
  join(__dirname, "..", "ui"),
  join(__dirname, "..", "layout"),
  // Phase 3
  join(__dirname, "..", "soreness"),
  join(__dirname, "..", "you"),
  join(__dirname, "..", "..", "lib", "phase3"),
  // Phase 4
  join(__dirname, "..", "tennis"),
  join(__dirname, "..", "..", "lib", "tennis"),
  join(__dirname, "..", "history"),
  // Phase 5
  join(__dirname, "..", "sharing"),
  join(__dirname, "..", "..", "lib", "sharing"),
  // Phase 5 T4b: planning, coach area, weekly overview
  join(__dirname, "..", "planning"),
  join(__dirname, "..", "..", "lib", "planning"),
  // Phase 6: imports and reconciliation, recovery, analyses, Ask Zamor
  join(__dirname, "..", "integrations"),
  join(__dirname, "..", "..", "lib", "integrations"),
  join(__dirname, "..", "recovery"),
  join(__dirname, "..", "..", "lib", "recovery"),
  join(__dirname, "..", "insights"),
  join(__dirname, "..", "..", "lib", "insights"),
  join(__dirname, "..", "ask"),
  join(__dirname, "..", "..", "lib", "ask"),
];

/** Single files outside those directories (the route that renders the profile). */
const NEW_SOURCE_FILES = [
  join(__dirname, "..", "..", "app", "(app)", "you", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "history", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "tournaments", "[id]", "page.tsx"),
  join(__dirname, "..", "..", "lib", "labels.ts"),
  join(__dirname, "..", "..", "app", "(app)", "you", "sharing", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "you", "sharing", "history", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "guardian", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "shared", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "shared", "[athleteId]", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "you", "connections", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "you", "connections", "workouts", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "recovery", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "insights", "page.tsx"),
  join(__dirname, "..", "..", "app", "(app)", "ask", "page.tsx"),
];

describe("Phase 2, 3, 4 and 5 copy", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    window.localStorage.clear();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("has no banned wording in any string of the new source files", () => {
    const files = [...NEW_SOURCE_DIRS.flatMap(walk), ...NEW_SOURCE_FILES];
    expect(files.length).toBeGreaterThan(20);
    for (const file of NEW_SOURCE_FILES) expect(statSync(file).isFile(), file).toBe(true);
    for (const file of files) {
      const source = readFileSync(file, "utf8");
      // Everything except comments: string literals, template literals and JSX text alike.
      const withoutComments = source.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
      expect(withoutComments, file).not.toMatch(BANNED_WORDING);
    }
  });

  it("renders the Trends screen (Simple and Detailed, with the narrative) and its explanations without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/trends");
    setSearch("start=2026-10-05");
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    await within(screen.getByRole("region", { name: NARRATIVE_HEADING })).findByTestId("narrative-paragraphs");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    const buttons = screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL });
    expect(buttons.length).toBeGreaterThanOrEqual(5);
    for (const button of buttons) {
      await user.click(button);
      expect(document.body.textContent).not.toMatch(BANNED_WORDING);
      await user.click(screen.getByRole("button", { name: "Done" }));
    }
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    // Every load number is labelled as an estimate with its unit.
    expect(document.body.textContent).toContain("Estimated");
    expect(document.body.textContent).toMatch(/\d AU\b/);
  });

  it("renders the fallback narrative without banned wording once the exact SAFE_FALLBACK string is exempted", async () => {
    const user = userEvent.setup();
    setPathname("/trends");
    setSearch(`start=${FIXTURE_FALLBACK_REPORT_START}`);
    render(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const fallback = await within(screen.getByRole("region", { name: NARRATIVE_HEADING })).findByTestId("narrative-fallback");
    // The API's text is rendered verbatim, and it is the only thing the exemption removes.
    expect(fallback).toHaveTextContent(SAFE_FALLBACK);
    expect(withoutSafeFallback(document.body.textContent ?? "")).not.toMatch(BANNED_WORDING);
  });

  it("renders the Body screen, a region detail, its explanation and the picker without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/body");
    setSearch("start=2026-10-05");
    render(<BodyScreen />);
    await screen.findByRole("heading", { name: "Estimated exposure by region" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);

    await user.click(screen.getByRole("button", { name: /^Shoulder:/ }));
    const detail = screen.getByRole("region", { name: "Shoulder" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(within(detail).getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(screen.getByRole("button", { name: "Done" }));
    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await within(screen.getByRole("dialog")).findByRole("list", { name: "Activities" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close" }));

    // Log mode, the sheet and the guidance for severe pain (Phase 3).
    await screen.findByRole("list", { name: SORENESS_RECENT_LABEL });
    await user.click(screen.getByRole("button", { name: LOG_SORENESS_LABEL }));
    await user.click(screen.getByRole("button", { name: /^Quadriceps:/ }));
    const sheet = screen.getByRole("dialog", { name: SORENESS_SHEET_TITLE });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(within(sheet).getByRole("radio", { name: "Pain" }));
    await user.click(within(within(sheet).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "9" }));
    await user.click(within(sheet).getByRole("button", { name: LOG_IT_LABEL }));
    await within(screen.getByTestId("soreness-log-control")).findByTestId("guidance-box");
    // The persistent guidance in "Soreness and pain" as well.
    await within(screen.getByTestId("soreness-guidance")).findByText("Quadriceps");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("renders the check-in card, before and after saving, without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/today");
    render(<CheckinCard date={FIXTURE_TODAY} />);
    await screen.findByRole("radiogroup", { name: "Sleep quality" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    for (const name of ["Sleep quality", "Fatigue", "Stress", "Soreness"]) {
      await user.click(within(screen.getByRole("radiogroup", { name })).getByRole("radio", { name: "4" }));
    }
    await user.click(screen.getByRole("button", { name: SAVE_CHECKIN_LABEL }));
    await screen.findByTestId("checkin-collapsed");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.textContent).not.toMatch(/\b(good|bad)\b/i);
  });

  it("renders the profile without banned wording", async () => {
    setPathname("/you");
    render(<YouScreen />);
    await screen.findByRole("list", { name: SAVED_PHRASES_LABEL });
    await screen.findByTestId("wellness-table");
    await screen.findByTestId("soreness-guidance");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("renders Today's body section in both modes without banned wording", async () => {
    setPathname("/today");
    const { rerender } = render(<BodyThisWeek start="2026-10-05" mode="simple" panelId="p" />);
    await screen.findByText("Estimated weekly total");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    rerender(<BodyThisWeek start="2026-10-05" mode="detailed" panelId="p" />);
    await screen.findByRole("list", { name: "Regions by estimated exposure" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.textContent).toMatch(/\d AU\b/);
  });

  it("renders the session detail with its load card, explanation and edit form without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02");
    render(<SessionDetailScreen id="0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02" />);
    await screen.findByRole("heading", { name: SESSION_LOAD_HEADING });
    await screen.findByText("Estimated session load");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(document.body.textContent).toMatch(/\d AU\b/);

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    await screen.findByRole("dialog");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    await user.click(screen.getByRole("button", { name: "Done" }));

    await user.click(screen.getByRole("button", { name: "Edit session" }));
    expect(screen.getByLabelText(/^Session RPE \(0-10\)/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("renders History's tournaments, a tournament with its brief and edit form, and the matches card without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/history");
    const { unmount } = render(<HistoryScreen />);
    await user.click(screen.getByRole("tab", { name: "Tournaments" }));
    await screen.findByRole("list", { name: "Tournaments" });
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    unmount();

    for (const id of [TOURNAMENT_IDS.october, TOURNAMENT_IDS.september]) {
      setPathname(`/tournaments/${id}`);
      const view = render(<TournamentDetailScreen id={id} />);
      await screen.findByTestId("tournament-brief");
      expect(document.body.textContent).not.toMatch(BANNED_WORDING);
      await user.click(screen.getByRole("button", { name: "Edit tournament" }));
      await user.click(screen.getByRole("button", { name: "Delete tournament" }));
      expect(document.body.textContent).not.toMatch(BANNED_WORDING);
      view.unmount();
    }

    render(<MatchesCard sessionId="s-1" matches={[]} sessionSurface="clay" onChanged={() => undefined} />);
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("renders the serves card, the dominant-side split, its prompt, a dropped region and the surface factor without banned wording", async () => {
    const user = userEvent.setup();
    setPathname("/trends");
    setSearch("start=2026-10-05");
    const trends = render(<TrendsScreen />);
    await screen.findByTestId("serves-card");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    trends.unmount();

    for (const handedness of ["right", null] as const) {
      setFixtureHandedness(handedness);
      setPathname("/body");
      setSearch("start=2026-10-05&region=shoulder");
      const body = render(
        <AthleteProvider>
          <BodyScreen />
        </AthleteProvider>,
      );
      await screen.findByTestId("side-split");
      expect(document.body.textContent).not.toMatch(BANNED_WORDING);
      body.unmount();
    }

    setPathname("/body");
    setSearch(`start=${FIXTURE_DROPPED_WEEK_START}`);
    const dropped = render(<BodyScreen />);
    await screen.findByRole("heading", { name: "Estimated exposure by region" });
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(document.body.textContent).toContain("down from last week");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    dropped.unmount();

    const clay = {
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      activities: SESSION_LOAD_EXPLANATION_FIXTURE.activities.map((activity, index) =>
        index === 0 ? { ...activity, factors: CLAY_SIDE_TO_SIDE_FACTORS } : activity,
      ),
    };
    const explain = render(<ExplainPanel open content={explainSession(clay)} onClose={() => undefined} />);
    expect(screen.getByText("Clay: impact x0.9, expert estimate, not yet reviewed")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    explain.unmount();

    // Engine 0.3.1: the surface-adjusted note on the Body rows and detail, and on Trends.
    setPathname("/body");
    setSearch(`start=${FIXTURE_SURFACE_WEEK_START}`);
    const surfaceBody = render(<BodyScreen />);
    await screen.findByRole("heading", { name: "Estimated exposure by region" });
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(screen.getAllByText(SURFACE_ADJUSTED_NOTE).length).toBeGreaterThan(0);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    // Engine 0.3.2: clay adjusts impact only, so the knee (impact) carries the note.
    await user.click(screen.getByRole("button", { name: /^Knee \(incl\. patellar tendon\):/ }));
    await screen.findByRole("heading", { level: 1, name: /^Knee/ });
    expect(screen.getByText(SURFACE_ADJUSTED_NOTE)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    surfaceBody.unmount();
    setPathname("/trends");
    setSearch(`start=${FIXTURE_SURFACE_WEEK_START}`);
    const surfaceTrends = render(<TrendsScreen />);
    await screen.findByText(SURFACE_ADJUSTED_NOTE);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    surfaceTrends.unmount();

    // The session load card with its split, and with the prompt to set the dominant hand.
    for (const [handedness, testId] of [["right", "side-split-text"], [null, "session-side-split"]] as const) {
      setFixtureHandedness(handedness);
      const card = render(
        <AthleteProvider>
          <SessionLoadCard
            state={{
              data: handedness === null ? { ...SESSION_LOAD_EXPLANATION_FIXTURE, side_split: {} } : SESSION_LOAD_EXPLANATION_FIXTURE,
              loading: false,
              error: null,
              reload: () => undefined,
            }}
          />
        </AthleteProvider>,
      );
      expect((await screen.findAllByTestId(testId)).length).toBeGreaterThan(0);
      expect(document.body.textContent).not.toMatch(BANNED_WORDING);
      card.unmount();
    }
  });
});
