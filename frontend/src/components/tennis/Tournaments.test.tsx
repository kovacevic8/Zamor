import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { HistoryScreen } from "@/components/history/HistoryScreen";
import { createTournament, deleteTournament, getTournament, patchTournament } from "@/lib/api/endpoints";
import { BRIEF_NO_SESSIONS, TOURNAMENT_NO_MATCHES } from "@/lib/tennis/copy";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { TOURNAMENT_IDS } from "@/test/tennisFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { TOURNAMENTS_HREF, TournamentDetailScreen } from "./TournamentDetailScreen";

describe("History: Tournaments tab", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/history");
    resetFixtureState();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => vi.useRealTimers());

  it("lists the tournaments newest first, each linking to its screen", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <HistoryScreen />
      </main>,
    );
    await user.click(screen.getByRole("tab", { name: "Tournaments" }));
    const list = await screen.findByRole("list", { name: "Tournaments" });
    const links = within(list).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "October OpenMon 12 Oct – Sun 18 Oct · Clay · Riverside Club",
      "September OpenTue 1 Sept – Mon 7 Sept · Hard",
    ]);
    expect(links[0]).toHaveAttribute("href", `/tournaments/${TOURNAMENT_IDS.october}`);
    expect(await runAxe(container)).toHaveNoViolations();
    // History stays free of load wording (e2e checkScreen rule), with the tournaments too.
    expect(document.body.textContent).not.toMatch(/\bAU\b|load|risk|injur/i);
  });

  it("validates and creates a tournament, then opens it", async () => {
    const user = userEvent.setup();
    render(<HistoryScreen />);
    await user.click(screen.getByRole("tab", { name: "Tournaments" }));
    await user.click(screen.getByRole("button", { name: "Add a tournament" }));
    // Both dates start on today.
    expect(screen.getByLabelText("First day")).toHaveValue("2026-10-10");
    await user.click(screen.getByRole("button", { name: "Save tournament" }));
    expect(screen.getByLabelText("Name")).toHaveAccessibleDescription("Enter a name (up to 120 characters).");
    expect(createTournament).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Name"), "Club Championship");
    await user.clear(screen.getByLabelText("Last day"));
    await user.type(screen.getByLabelText("Last day"), "2026-10-09");
    await user.click(screen.getByRole("button", { name: "Save tournament" }));
    expect(screen.getByLabelText("Last day")).toHaveAccessibleDescription("The last day can't be before the first day.");

    await user.clear(screen.getByLabelText("Last day"));
    await user.type(screen.getByLabelText("Last day"), "2026-10-11");
    await user.selectOptions(screen.getByLabelText(/Surface/), "grass");
    await user.click(screen.getByRole("button", { name: "Save tournament" }));
    await vi.waitFor(() => expect(router.push).toHaveBeenCalledWith("/tournaments/tournament-0001"));
    expect(createTournament).toHaveBeenCalledWith({
      name: "Club Championship",
      start_date: "2026-10-10",
      end_date: "2026-10-11",
      surface: "grass",
      location: null,
    });
  });
});

describe("TournamentDetailScreen", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("renders the brief as plain facts with the source on the estimate (AC4.3)", async () => {
    setPathname(`/tournaments/${TOURNAMENT_IDS.october}`);
    const { container } = render(
      <main>
        <TournamentDetailScreen id={TOURNAMENT_IDS.october} />
      </main>,
    );
    const brief = await screen.findByTestId("tournament-brief");
    expect(screen.getByRole("heading", { level: 1, name: "October Open" })).toBeInTheDocument();
    expect(screen.getByTestId("tournament-meta")).toHaveTextContent("Mon 12 Oct – Sun 18 Oct · Clay · Riverside Club");
    expect(within(brief).getByTestId("brief-start")).toHaveTextContent("Starts in 2 days");
    // What the brief is and is not, said once above it (restored 2026-12-04).
    expect(within(brief).getByTestId("brief-intro")).toHaveTextContent(/^Facts from your own log\. Nothing here is advice\. Counted up to /);
    const week = within(brief).getByTestId("brief-7");
    expect(week).toHaveTextContent("Last 7 days: 4 sessions, 1,240 AU, 2 matches");
    // A session-RPE window: its source, and no confidence word (the stored one is the regions').
    expect(week).not.toHaveTextContent(/confidence/i);
    expect(within(week).getByText("Reported by you")).toBeInTheDocument();
    expect(within(brief).getByTestId("brief-28")).toHaveTextContent("Last 28 days: 12 sessions, 4,811 AU, 5 matches");
    expect(within(brief).getByTestId("brief-28")).toHaveTextContent("11 of 12 sessions had a duration and a session RPE.");
    const surfaces = within(within(brief).getByTestId("brief-surfaces")).getAllByRole("listitem");
    expect(surfaces.map((item) => item.textContent)).toEqual([
      "Last 28 days on hard: 420 min",
      "Last 28 days on clay: 180 min",
      "Matches on clay in the last 28 days: 1",
    ]);
    expect(within(brief).getByTestId("brief-previous")).toHaveTextContent(
      "Previous tournament: September Open (Tue 1 Sept – Mon 7 Sept): 4 matches: 2 won, 1 lost, 1 walkover",
    );
    expect(within(brief).getByRole("link", { name: "September Open" })).toHaveAttribute("href", `/tournaments/${TOURNAMENT_IDS.september}`);
    // No advice: facts only.
    expect(brief.textContent).not.toMatch(BANNED_WORDING);
    expect(brief.textContent).not.toMatch(/\b(should|consider|recommend|try to|make sure|lighter|rest)\b/i);
    expect(screen.getByText(TOURNAMENT_NO_MATCHES)).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("lists every match in the dates (two on one day) and the sessions, each linking to its session", async () => {
    render(<TournamentDetailScreen id={TOURNAMENT_IDS.september} />);
    await screen.findByTestId("tournament-brief");
    const matches = screen.getAllByTestId("tournament-match");
    expect(matches.map((row) => row.textContent)).toEqual([
      "Tue 1 SeptWon · 6-4 7-6(5) · vs 4.5 · Hard · Your rating 7/10",
      "Tue 1 SeptWon · 6-2 6-1 · vs club · Hard",
      "Thu 3 SeptWalkover · w/o · Hard",
      "Sat 5 SeptLost · 3-6 4-6 · vs UTR 9 · Your rating 6/10",
    ]);
    expect(matches[0]).toHaveAttribute("href", "/sessions/s-0901");
    const sessions = screen.getAllByTestId("tournament-session");
    expect(sessions[0]).toHaveTextContent("Tue 1 SeptTennis · 150 min · Hard · 2 matches");
    expect(screen.getByTestId("brief-start")).toHaveTextContent("Started 39 days ago");
    expect(screen.getByText(BRIEF_NO_SESSIONS)).toBeInTheDocument();
  });

  it("edits the dates (patching only what changed) and deletes back to the tournaments tab", async () => {
    const user = userEvent.setup();
    render(<TournamentDetailScreen id={TOURNAMENT_IDS.october} />);
    await screen.findByTestId("tournament-brief");
    await user.click(screen.getByRole("button", { name: "Edit tournament" }));
    await user.clear(screen.getByLabelText("Last day"));
    await user.type(screen.getByLabelText("Last day"), "2026-11-13");
    await user.click(screen.getByRole("button", { name: "Save tournament" }));
    expect(screen.getByLabelText("Last day")).toHaveAccessibleDescription("The last day can be at most 31 days after the first day.");
    await user.clear(screen.getByLabelText("Last day"));
    await user.type(screen.getByLabelText("Last day"), "2026-10-19");
    await user.click(screen.getByRole("button", { name: "Save tournament" }));
    await vi.waitFor(() => expect(patchTournament).toHaveBeenCalledWith(TOURNAMENT_IDS.october, { end_date: "2026-10-19" }));
    await vi.waitFor(() => expect(getTournament).toHaveBeenCalledTimes(2));
    expect(await screen.findByTestId("tournament-meta")).toHaveTextContent("Mon 12 Oct – Mon 19 Oct");

    await user.click(screen.getByRole("button", { name: "Delete tournament" }));
    expect(screen.getByText("Delete this tournament? Its matches stay with their sessions.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Yes, delete" }));
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith(TOURNAMENTS_HREF));
    expect(deleteTournament).toHaveBeenCalledWith(TOURNAMENT_IDS.october);
  });

  it("says when a tournament can't be found", async () => {
    render(<TournamentDetailScreen id="missing" />);
    expect(await screen.findByText("We couldn't find that tournament")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Back to tournaments/ })).toHaveAttribute("href", TOURNAMENTS_HREF);
  });
});
