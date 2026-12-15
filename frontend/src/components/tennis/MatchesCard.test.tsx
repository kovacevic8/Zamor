import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { MatchOut, SessionPatch } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  patchSession: vi.fn((id: string, patch: SessionPatch) => Promise.resolve({ id, ...patch })),
}));

import { createMatch, deleteMatch, patchMatch, patchSession } from "@/lib/api/endpoints";
import {
  CONDITIONS_HEADING,
  GAMES_PLAYED_ERROR,
  GAMES_PLAYED_HINT,
  MATCHES_HEADING,
  NO_CONDITIONS_MESSAGE,
  NO_MATCHES_MESSAGE,
  TOO_MANY_MATCHES_MESSAGE,
} from "@/lib/tennis/copy";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { SEPTEMBER_MATCHES } from "@/test/tennisFixtures";
import { MatchesCard } from "./MatchesCard";
import { WeatherCard } from "./WeatherCard";

const stored: MatchOut[] = SEPTEMBER_MATCHES.slice(0, 2).map((match) => ({ ...match, session_id: "s-1" }));

describe("MatchesCard (session detail)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("lists the matches and shows the empty state", () => {
    const { unmount } = render(<MatchesCard sessionId="s-1" matches={stored} sessionSurface="hard" onChanged={vi.fn()} />);
    const rows = within(screen.getByRole("list", { name: MATCHES_HEADING })).getAllByTestId("match-summary");
    expect(rows.map((row) => row.textContent)).toEqual([
      "Won · 6-4 7-6(5) · vs 4.5 · Hard · Your rating 7/10",
      "Won · 6-2 6-1 · vs club · Hard",
    ]);
    unmount();
    render(<MatchesCard sessionId="s-1" matches={[]} sessionSurface={null} onChanged={vi.fn()} />);
    expect(screen.getByText(NO_MATCHES_MESSAGE)).toBeInTheDocument();
  });

  it("adds a match with the normalised score, then refreshes the session", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    const { container } = render(
      <main>
        <MatchesCard sessionId="s-1" matches={[]} sessionSurface="clay" onChanged={onChanged} />
      </main>,
    );
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    expect(screen.getByRole("option", { name: "Same as the session (Clay)" })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
    await user.type(screen.getByLabelText(/^Score/), "6–3, 6 - 4");
    await user.click(screen.getByRole("radio", { name: "Won" }));
    await user.type(screen.getByLabelText(/Opponent level/), "UTR 8");
    await user.click(screen.getByRole("button", { name: "Save match" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(createMatch).toHaveBeenCalledWith("s-1", {
      score: "6-3 6-4",
      result: "won",
      retired_by: null,
      opponent_level: "UTR 8",
      surface: null,
      self_rating: null,
      tournament_id: null,
    });
  });

  it("saves a match with a result and no score, shown as 'no score'", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    render(<MatchesCard sessionId="s-1" matches={[]} sessionSurface={null} onChanged={onChanged} />);
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    expect(screen.getByLabelText(/^Score/)).not.toBeRequired();
    await user.click(screen.getByRole("radio", { name: "Lost" }));
    await user.type(screen.getByLabelText(/Opponent level/), "4.5");
    await user.click(screen.getByRole("button", { name: "Save match" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(createMatch).toHaveBeenCalledWith("s-1", expect.objectContaining({ score: null, result: "lost", retired_by: null }));
  });

  it("shows 'who retired' chips only for a retirement, and sends the choice", async () => {
    const user = userEvent.setup();
    render(<MatchesCard sessionId="s-1" matches={[]} sessionSurface={null} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    expect(screen.queryByRole("radiogroup", { name: /Who retired/ })).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Score/), "6-4 2-1 ret");
    const chips = screen.getByRole("radiogroup", { name: /Who retired/ });
    expect(within(chips).getAllByRole("radio").map((chip) => chip.textContent)).toEqual(["I retired", "Opponent retired"]);
    await user.click(within(chips).getByRole("radio", { name: "Opponent retired" }));
    await user.click(screen.getByRole("radio", { name: "Won" }));
    // Removing "ret" hides the chips; the result Retired shows them again with the choice kept.
    await user.clear(screen.getByLabelText(/^Score/));
    expect(screen.queryByRole("radiogroup", { name: /Who retired/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Retired" }));
    expect(within(screen.getByRole("radiogroup", { name: /Who retired/ })).getByRole("radio", { name: "Opponent retired" })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Save match" }));
    await vi.waitFor(() => expect(createMatch).toHaveBeenCalledWith("s-1", expect.objectContaining({ score: null, result: "retired", retired_by: "opponent" })));
  });

  it("does not send a hidden 'who retired' choice", async () => {
    const user = userEvent.setup();
    render(<MatchesCard sessionId="s-1" matches={[]} sessionSurface={null} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    await user.click(screen.getByRole("radio", { name: "Retired" }));
    await user.click(screen.getByRole("radio", { name: "I retired" }));
    await user.click(screen.getByRole("radio", { name: "Lost" }));
    await user.click(screen.getByRole("button", { name: "Save match" }));
    await vi.waitFor(() => expect(createMatch).toHaveBeenCalledWith("s-1", expect.objectContaining({ result: "lost", retired_by: null })));
  });

  it("lists a match without a score and with who retired", () => {
    const rows: MatchOut[] = [
      { ...stored[0]!, score: null, result: "lost", self_rating: null },
      { ...stored[1]!, score: "6-4 2-1 ret", result: "won", retired_by: "opponent", opponent_level: null },
    ];
    render(<MatchesCard sessionId="s-1" matches={rows} sessionSurface={null} onChanged={vi.fn()} />);
    const summaries = within(screen.getByRole("list", { name: MATCHES_HEADING })).getAllByTestId("match-summary");
    expect(summaries.map((row) => row.textContent)).toEqual(["Lost · no score · vs 4.5", "Won · 6-4 2-1 ret · opponent retired"]);
  });

  it("edits only what changed, and deletes after a confirmation", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    vi.mocked(patchMatch).mockResolvedValueOnce(stored[0]!);
    vi.mocked(deleteMatch).mockResolvedValueOnce(undefined);
    render(<MatchesCard sessionId="s-1" matches={stored} sessionSurface="hard" onChanged={onChanged} />);

    await user.click(screen.getByRole("button", { name: "Edit match 1" }));
    await user.click(screen.getByRole("button", { name: "Clear rating" }));
    await user.click(screen.getByRole("button", { name: "Save match" }));
    await vi.waitFor(() => expect(patchMatch).toHaveBeenCalledWith(stored[0]!.id, { self_rating: null }));

    await user.click(await screen.findByRole("button", { name: "Delete match 2" }));
    expect(screen.getByText("Delete this match?")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Yes, delete" }));
    await vi.waitFor(() => expect(deleteMatch).toHaveBeenCalledWith(stored[1]!.id));
    expect(onChanged).toHaveBeenCalledTimes(2);
  });

  it("explains the 10-match limit in plain words", async () => {
    const user = userEvent.setup();
    vi.mocked(createMatch).mockRejectedValueOnce(new ApiError({ status: 422, code: "too_many_matches", message: "too_many_matches" }));
    render(<MatchesCard sessionId="s-1" matches={[]} sessionSurface={null} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    await user.type(screen.getByLabelText(/^Score/), "ret");
    await user.click(screen.getByRole("radio", { name: "Retired" }));
    await user.click(screen.getByRole("button", { name: "Save match" }));
    expect(await screen.findByText(TOO_MANY_MATCHES_MESSAGE)).toBeInTheDocument();
  });

  it("adds a match with its format, games played and singles or doubles (2026-12-04)", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    const { container } = render(
      <main>
        <MatchesCard sessionId="s-1" matches={[]} sessionSurface={null} onChanged={onChanged} />
      </main>,
    );
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    expect(within(screen.getByLabelText(/^Format/)).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Not said",
      "Best of 3",
      "Best of 5",
      "Pro set",
      "Tiebreak sets",
      "Other",
    ]);
    const doubles = screen.getByRole("radiogroup", { name: /Singles or doubles/ });
    expect(within(doubles).getAllByRole("radio").map((chip) => chip.textContent)).toEqual(["Singles", "Doubles", "Not said"]);
    expect(within(doubles).getByRole("radio", { name: "Not said" })).toBeChecked();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("radio", { name: "Won" }));
    await user.selectOptions(screen.getByLabelText(/^Format/), "pro_set");
    await user.type(screen.getByLabelText(/^Games played/), "14");
    await user.click(within(doubles).getByRole("radio", { name: "Singles" }));
    await user.click(screen.getByRole("button", { name: "Save match" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(createMatch).toHaveBeenCalledWith("s-1", expect.objectContaining({ result: "won", format: "pro_set", games_played: 14, doubles: false }));
  });

  it("does not save games that are not a whole number from 0 to 200", async () => {
    const user = userEvent.setup();
    vi.mocked(createMatch).mockClear();
    render(<MatchesCard sessionId="s-1" matches={[]} sessionSurface={null} onChanged={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Add a match" }));
    await user.click(screen.getByRole("radio", { name: "Won" }));
    await user.type(screen.getByLabelText(/^Games played/), "12.5");
    await user.click(screen.getByRole("button", { name: "Save match" }));
    expect(screen.getByLabelText(/^Games played/)).toHaveAccessibleDescription(`${GAMES_PLAYED_HINT} ${GAMES_PLAYED_ERROR}`);
    expect(createMatch).not.toHaveBeenCalled();
  });

  it("shows the detail in the summary and patches only the detail that changed", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    const detailed: MatchOut[] = [{ ...stored[0]!, format: "best_of_3", games_played: 23, doubles: false }];
    vi.mocked(patchMatch).mockClear();
    vi.mocked(patchMatch).mockResolvedValueOnce(detailed[0]!);
    render(<MatchesCard sessionId="s-1" matches={detailed} sessionSurface="hard" onChanged={onChanged} />);
    expect(screen.getByTestId("match-summary")).toHaveTextContent("Won · 6-4 7-6(5) · Best of 3 · Singles · 23 games · vs 4.5 · Hard · Your rating 7/10");
    await user.click(screen.getByRole("button", { name: "Edit match 1" }));
    expect(screen.getByLabelText(/^Format/)).toHaveValue("best_of_3");
    expect(screen.getByLabelText(/^Games played/)).toHaveValue(23);
    await user.click(within(screen.getByRole("radiogroup", { name: /Singles or doubles/ })).getByRole("radio", { name: "Not said" }));
    await user.clear(screen.getByLabelText(/^Games played/));
    await user.type(screen.getByLabelText(/^Games played/), "24");
    await user.click(screen.getByRole("button", { name: "Save match" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(patchMatch).toHaveBeenCalledWith(detailed[0]!.id, { games_played: 24, doubles: null });
  });
});

describe("WeatherCard (session detail)", () => {
  beforeEach(() => resetFixtureState());

  it("shows the conditions as chips and patches only the changed fields", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    const { container } = render(
      <main>
        <WeatherCard sessionId="s-1" weather={{ temperature_band: "warm", humidity_band: null, indoor: true }} onChanged={onChanged} />
      </main>,
    );
    const chips = within(screen.getByRole("list", { name: CONDITIONS_HEADING })).getAllByRole("listitem");
    expect(chips.map((chip) => chip.textContent)).toEqual(["Warm", "Indoor"]);

    await user.click(screen.getByRole("button", { name: "Edit conditions" }));
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(screen.getByRole("radiogroup", { name: "Humidity" })).getByRole("radio", { name: "Low humidity" }));
    await user.click(within(screen.getByRole("radiogroup", { name: "Indoor or outdoor" })).getByRole("radio", { name: "Not said" }));
    await user.click(screen.getByRole("button", { name: "Save conditions" }));
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(patchSession).toHaveBeenCalledWith("s-1", { humidity_band: "low", indoor: null });
  });

  it("says when nothing was noted, and saves nothing when nothing changed", async () => {
    const user = userEvent.setup();
    render(<WeatherCard sessionId="s-1" weather={{ temperature_band: null, humidity_band: null, indoor: null }} onChanged={vi.fn()} />);
    expect(screen.getByText(NO_CONDITIONS_MESSAGE)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edit conditions" }));
    await user.click(screen.getByRole("button", { name: "Save conditions" }));
    expect(patchSession).not.toHaveBeenCalled();
  });
});
