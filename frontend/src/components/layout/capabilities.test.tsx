/**
 * AC7.2 (docs/ROADMAP.md Phase 7): a non-tennis athlete sees no tennis-specific navigation,
 * panels, prompts or examples; a tennis athlete sees everything they saw before Phase 7. Every
 * gate reads `athlete.capabilities` through `useAthleteCapabilities`, so each screen is rendered
 * inside `<AthleteProvider>` with the fixture athlete's sports set to a swimmer (every flag off)
 * and to tennis (every flag on).
 */
import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";
import type { ParsedSession, SessionDetail, Sport } from "@/lib/api/types";
import { SPORT_EXAMPLES } from "@/lib/sport/examples";
import { EQUIPMENT_HEADING, HANDEDNESS_HEADING, MATCHES_HEADING, SERVES_HEADING, SET_HANDEDNESS_MESSAGE } from "@/lib/tennis/copy";
import { SESSION_DETAIL_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { navigationMock, resetNavigation, setPathname, setSearch } from "@/test/navigation";

const getSession = vi.fn<() => Promise<SessionDetail>>();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: () => getSession(),
  getSessionLoad: () => Promise.resolve(SESSION_LOAD_EXPLANATION_FIXTURE),
}));

import { AthleteProvider, useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { HistoryScreen, HISTORY_TABS } from "@/components/history/HistoryScreen";
import { ActivityPicker, SEARCH_PLACEHOLDER_GENERIC, SEARCH_PLACEHOLDER_SERVES } from "@/components/load/ActivityPicker";
import { BodyScreen } from "@/components/load/BodyScreen";
import { TrendsScreen } from "@/components/load/TrendsScreen";
import { ActivityFields, COUNT_UNIT_HINT_GENERIC, COUNT_UNIT_HINT_SERVES } from "@/components/session/ActivityFields";
import { SessionDetailScreen } from "@/components/session/SessionDetailScreen";
import { SessionFields } from "@/components/session/SessionFields";
import { SessionLoadCard } from "@/components/session/SessionLoadCard";
import { SessionReview } from "@/components/session/SessionReview";
import { LOG_LABEL } from "@/components/today/LogComposer";
import { TodayScreen } from "@/components/today/TodayScreen";
import { YouScreen } from "@/components/you/YouScreen";
import { DataScreen } from "@/components/account/DataScreen";
import { PlansScreen } from "@/components/planning/PlansScreen";
import { GrantForm } from "@/components/sharing/GrantForm";
import { loggedDataLine } from "@/lib/account/copy";
import { PLAN_A_SESSION, PLANS_TITLE, planTitleHint } from "@/lib/planning/copy";
import { CATEGORIES_LABEL, categoryLabel } from "@/lib/sharing/copy";
import { SPORTS_HEADING } from "@/lib/sport/copy";
import { ALL_CAPABILITIES, CAPABILITY_KEYS, NO_CAPABILITIES } from "@/lib/sport/capabilities";
import { activityToForm, sessionToForm } from "@/lib/session/activityForm";
import { resetFixtureState, setFixtureHandedness, setFixtureSports } from "@/test/fixtureEndpoints";

const TENNIS_DRAFT: ParsedSession = {
  sport: "tennis",
  session_date: "2026-10-07",
  duration_min: 90,
  session_rpe: 7,
  surface: null,
  activities: [
    { name_raw: "rallying", canonical_id: "tennis_groundstroke_rally", kind: "sport_drill", duration_min: 90, confidence: 0.8, source: "reported", assumptions: [] },
  ],
  clarification: null,
  overall_confidence: 0.8,
  notes: null,
};

function Flags() {
  const capabilities = useAthleteCapabilities();
  return <output data-testid="flags">{JSON.stringify(capabilities)}</output>;
}

/** Waits until the provider has the API's flags (all on for a tennis athlete, all off otherwise). */
async function waitForFlags(tennis: boolean): Promise<void> {
  const expected = JSON.stringify(tennis ? ALL_CAPABILITIES : NO_CAPABILITIES);
  await vi.waitFor(() => expect(screen.getByTestId("flags")).toHaveTextContent(expected));
}

function inProvider(children: React.ReactNode) {
  return render(
    <AthleteProvider>
      <main>{children}</main>
    </AthleteProvider>,
  );
}

const CASES: ReadonlyArray<{ name: string; primary: Sport; secondary: Sport[]; tennis: boolean }> = [
  { name: "a swimmer (every flag off)", primary: "swimming", secondary: [], tennis: false },
  { name: "a runner who also plays tennis (every flag on)", primary: "running", secondary: ["tennis"], tennis: true },
  { name: "a tennis player (every flag on)", primary: "tennis", secondary: [], tennis: true },
];

describe("useAthleteCapabilities", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("is every flag on outside the provider, nothing while loading, then the API's flags", async () => {
    render(<Flags />);
    expect(screen.getByTestId("flags")).toHaveTextContent(JSON.stringify(ALL_CAPABILITIES));

    setFixtureSports("swimming");
    inProvider(<Flags />);
    const inside = screen.getAllByTestId("flags")[1]!;
    expect(inside).toHaveTextContent(JSON.stringify(NO_CAPABILITIES));
    await vi.waitFor(() => expect(inside).toHaveTextContent(JSON.stringify(NO_CAPABILITIES)));
  });

  it.each(CASES)("reports the API's flags for $name", async ({ primary, secondary, tennis }) => {
    setFixtureSports(primary, secondary);
    inProvider(<Flags />);
    await vi.waitFor(() => expect(screen.getByTestId("flags")).toHaveTextContent(JSON.stringify(tennis ? ALL_CAPABILITIES : NO_CAPABILITIES)));
    expect(CAPABILITY_KEYS).toHaveLength(6);
  });
});

describe.each(CASES)("capability gating for $name", ({ primary, secondary, tennis }) => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
    setFixtureSports(primary, secondary);
    window.localStorage.clear();
    getSession.mockReset().mockResolvedValue(SESSION_DETAIL_FIXTURE);
  });

  it("History: the Tournaments tab only with the tournaments capability", async () => {
    setPathname("/history");
    inProvider(<HistoryScreen />);
    await screen.findByRole("heading", { level: 1, name: "History" });
    if (tennis) {
      const tabs = await screen.findByRole("tablist", { name: "History" });
      expect(within(tabs).getByRole("tab", { name: HISTORY_TABS[1]!.label })).toBeInTheDocument();
    } else {
      await screen.findByText("No sessions yet");
      expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
      expect(screen.queryByText("Tournaments")).not.toBeInTheDocument();
    }
  });

  it("You: the sports section always; dominant hand and equipment only with their capabilities", async () => {
    // The seeded check-ins sit on FIXTURE_TODAY; the wellness table shows the last 14 days, so
    // pin the clock there (as YouScreen.test.tsx does) or the table vanishes once real time moves on.
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
    onTestFinished(() => {
      vi.useRealTimers();
    });
    setPathname("/you");
    inProvider(<YouScreen />);
    expect(await screen.findByRole("heading", { level: 2, name: SPORTS_HEADING })).toBeInTheDocument();
    await screen.findByTestId("wellness-table");
    if (tennis) {
      expect(await screen.findByRole("heading", { name: HANDEDNESS_HEADING })).toBeInTheDocument();
      expect(await screen.findByRole("heading", { name: EQUIPMENT_HEADING })).toBeInTheDocument();
    } else {
      expect(screen.queryByRole("heading", { name: HANDEDNESS_HEADING })).not.toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: EQUIPMENT_HEADING })).not.toBeInTheDocument();
      // No tennis UI copy; a soreness note the athlete typed ("During serves") is their own data.
      const tennisCopy = screen.queryAllByText(/racket|serve/i).filter((el) => el.closest('[data-testid="soreness-entry"]') === null);
      expect(tennisCopy).toEqual([]);
    }
  });

  it("Trends: the serves card only with the serve_counts capability", async () => {
    setPathname("/trends");
    setSearch("start=2026-10-05");
    inProvider(<TrendsScreen />);
    await screen.findByText("Estimated weekly total");
    if (tennis) expect(await screen.findByRole("heading", { name: SERVES_HEADING })).toBeInTheDocument();
    else {
      expect(screen.queryByTestId("serves-card")).not.toBeInTheDocument();
      expect(screen.queryByText(/serve/i)).not.toBeInTheDocument();
    }
  });

  it("Body region detail: the 'set your dominant hand' prompt only with the asymmetry capability", async () => {
    setFixtureHandedness(null);
    setPathname("/body");
    setSearch("start=2026-10-05&region=shoulder");
    inProvider(<BodyScreen />);
    await screen.findByRole("heading", { level: 1, name: "Shoulder" });
    if (tennis) expect(within(await screen.findByTestId("side-split")).getByRole("link", { name: SET_HANDEDNESS_MESSAGE })).toBeInTheDocument();
    else expect(screen.queryByText(SET_HANDEDNESS_MESSAGE)).not.toBeInTheDocument();
  });

  it("Session load card: the same prompt gate on the asymmetry capability", async () => {
    setFixtureHandedness(null);
    setPathname("/sessions/s-1");
    inProvider(
      <>
        <Flags />
        <SessionLoadCard state={{ data: { ...SESSION_LOAD_EXPLANATION_FIXTURE, side_split: {} }, loading: false, error: null, reload: vi.fn() }} />
      </>,
    );
    await vi.waitFor(() => expect(screen.getByTestId("flags")).toHaveTextContent(JSON.stringify(tennis ? ALL_CAPABILITIES : NO_CAPABILITIES)));
    if (tennis) expect(screen.getByRole("link", { name: SET_HANDEDNESS_MESSAGE })).toBeInTheDocument();
    else expect(screen.queryByText(SET_HANDEDNESS_MESSAGE)).not.toBeInTheDocument();
  });

  it("Session load card: a split the API did send is shown as data whatever the capability", async () => {
    setPathname("/sessions/s-1");
    inProvider(<SessionLoadCard state={{ data: SESSION_LOAD_EXPLANATION_FIXTURE, loading: false, error: null, reload: vi.fn() }} />);
    expect(await screen.findByTestId("session-side-split")).toBeInTheDocument();
  });

  it("Session fields: the court surface picker only with the surface capability, unless the session has one", async () => {
    const onChange = vi.fn();
    inProvider(<SessionFields idPrefix="f" form={{ ...sessionToForm(TENNIS_DRAFT), surface: "" }} errors={{}} onChange={onChange} />);
    await screen.findByLabelText(/Total duration/);
    if (tennis) expect(await screen.findByLabelText(/Surface/)).toBeInTheDocument();
    else expect(screen.queryByLabelText(/Surface/)).not.toBeInTheDocument();
    // A stored surface is never hidden.
    inProvider(<SessionFields idPrefix="g" form={{ ...sessionToForm(TENNIS_DRAFT), surface: "clay" }} errors={{}} onChange={onChange} />);
    expect(await screen.findByDisplayValue("Clay")).toBeInTheDocument();
  });

  it("Decode session: the matches editor for a tennis draft only with the matches capability", async () => {
    inProvider(<SessionReview draft={TENNIS_DRAFT} text="90 min rallying" parseRunId="run-1" onSave={vi.fn()} onClarify={vi.fn()} onBack={vi.fn()} />);
    await screen.findByRole("heading", { level: 2, name: "Session" });
    if (tennis) expect(await screen.findByRole("region", { name: MATCHES_HEADING })).toBeInTheDocument();
    else {
      await screen.findByLabelText(/Total duration/);
      expect(screen.queryByRole("region", { name: MATCHES_HEADING })).not.toBeInTheDocument();
    }
  });

  it("Session detail: the matches card for a tennis session only with the matches capability; the surface row with its capability", async () => {
    setPathname(`/sessions/${SESSION_DETAIL_FIXTURE.id}`);
    getSession.mockResolvedValue({ ...SESSION_DETAIL_FIXTURE, surface: null, matches: [] });
    inProvider(<SessionDetailScreen id={SESSION_DETAIL_FIXTURE.id} />);
    await screen.findByText("Activities");
    if (tennis) {
      expect(await screen.findByRole("heading", { name: MATCHES_HEADING })).toBeInTheDocument();
      expect(screen.getByText("Surface")).toBeInTheDocument();
    } else {
      expect(screen.queryByRole("heading", { name: MATCHES_HEADING })).not.toBeInTheDocument();
      expect(screen.queryByText("Surface")).not.toBeInTheDocument();
    }
  });

  it("Activity fields and picker: the 'serves' hints only with the serve_counts capability", async () => {
    inProvider(
      <>
        <ActivityFields idPrefix="a" form={{ ...activityToForm(TENNIS_DRAFT.activities[0]!), count: "40" }} errors={{}} onChange={vi.fn()} />
        <ActivityPicker open nameRaw="x" onPick={vi.fn()} onClose={vi.fn()} />
      </>,
    );
    const countUnit = await screen.findByLabelText(/Counted as/);
    await vi.waitFor(() => expect(countUnit).toHaveAccessibleDescription(tennis ? COUNT_UNIT_HINT_SERVES : COUNT_UNIT_HINT_GENERIC));
    expect(screen.getByPlaceholderText(tennis ? SEARCH_PLACEHOLDER_SERVES : SEARCH_PLACEHOLDER_GENERIC)).toBeInTheDocument();
  });

  it("Today: the composer's examples come from the athlete's sports", async () => {
    setPathname("/today");
    inProvider(<TodayScreen />);
    const box = await screen.findByRole("textbox", { name: LOG_LABEL });
    const expected = `e.g. ${SPORT_EXAMPLES[primary][0]}`;
    await vi.waitFor(() => expect(box.getAttribute("placeholder")).toContain(expected));
    if (!tennis) expect(box.getAttribute("placeholder")).not.toMatch(/tennis|clay|serve|racket/i);
    if (secondary.length > 0) expect(box.getAttribute("placeholder")).toContain(SPORT_EXAMPLES[secondary[0]!][0]);
  });

  it("Sharing: the 'Matches' opt-in only with the matches capability", async () => {
    inProvider(
      <>
        <Flags />
        <GrantForm today="2026-10-07" isMinor={false} onCreated={() => undefined} onCancel={() => undefined} />
      </>,
    );
    await waitForFlags(tennis);
    const group = await screen.findByRole("group", { name: CATEGORIES_LABEL });
    expect(within(group).getByRole("checkbox", { name: /^Training/ })).toBeInTheDocument();
    const matches = within(group).queryByRole("checkbox", { name: new RegExp(`^${categoryLabel("matches")}`) });
    if (tennis) expect(matches).toBeInTheDocument();
    else expect(matches).not.toBeInTheDocument();
  });

  it("Plans: the title hint's example is a tennis one only with the serve_counts capability", async () => {
    setPathname("/plans");
    inProvider(
      <>
        <Flags />
        <PlansScreen />
      </>,
    );
    await screen.findByRole("heading", { level: 1, name: PLANS_TITLE });
    await waitForFlags(tennis);
    (await screen.findByRole("button", { name: PLAN_A_SESSION })).click();
    const hint = await screen.findByText(/Up to 60 characters, for example/);
    expect(hint).toHaveTextContent(planTitleHint(tennis));
    if (!tennis) expect(hint).not.toHaveTextContent(/serve/i);
  });

  it("Account: the export and deletion lists name matches, tournaments and equipment only with their capabilities", async () => {
    setPathname("/you/data");
    inProvider(
      <>
        <Flags />
        <DataScreen />
      </>,
    );
    await waitForFlags(tennis);
    const includes = await screen.findByTestId("export-includes");
    const first = within(includes).getAllByRole("listitem")[0]!;
    expect(first).toHaveTextContent(loggedDataLine(tennis ? ALL_CAPABILITIES : NO_CAPABILITIES));
    if (tennis) expect(first).toHaveTextContent(/matches, tournaments, equipment/);
    else expect(first).not.toHaveTextContent(/matches|tournaments|equipment/);
  });
});
