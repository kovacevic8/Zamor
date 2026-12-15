import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ParsedSession, SessionCreateRequest, SessionExtras } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { GAMES_PLAYED_ERROR, MATCHES_HEADING, SCORE_ERROR, SCORE_HINT } from "@/lib/tennis/copy";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { ADD_TO_BODY_LOAD, REVIEW_FIX_MESSAGE, SessionReview } from "./SessionReview";

/** "won 6-4 7-6 (5) vs a 4.5 on clay, hot and humid, then 20 min serves" as a confident draft. */
const draft: ParsedSession = {
  sport: "tennis",
  session_date: "2026-10-07",
  duration_min: 110,
  session_rpe: 7,
  surface: "clay",
  activities: [
    {
      name_raw: "match",
      canonical_id: "tennis_match",
      kind: "match",
      duration_min: 90,
      sets: null,
      reps: null,
      load_kg: null,
      count: null,
      count_unit: null,
      intensity: "high",
      rpe: null,
      side: null,
      confidence: 0.9,
      source: "reported",
      assumptions: [],
    },
  ],
  clarification: null,
  overall_confidence: 0.9,
  notes: null,
};

const extras: SessionExtras = {
  matches: [{ score: "6-4, 7-6 (5)", result: "won", opponent_level: "4.5", surface: null, self_rating: null, tournament_id: null }],
  temperature_band: "hot",
  humidity_band: "high",
  indoor: null,
};

function renderReview(props: { extras?: SessionExtras | null; sport?: ParsedSession["sport"] } = {}) {
  const onSave = vi.fn<(request: SessionCreateRequest) => Promise<{ id: string }>>().mockResolvedValue({ id: "s-1" });
  const utils = render(
    <main>
      <SessionReview
        draft={{ ...draft, sport: props.sport ?? "tennis" }}
        text="won 6-4 7-6 (5) vs a 4.5 on clay, hot and humid"
        parseRunId="run-1"
        onSave={onSave}
        onClarify={vi.fn()}
        onBack={vi.fn()}
        extras={props.extras ?? null}
      />
    </main>,
  );
  return { onSave, ...utils };
}

describe("SessionReview: matches and conditions (Phase 4)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("shows the parser's proposed match and weather, and sends what the athlete confirmed as extras", async () => {
    const user = userEvent.setup();
    const { onSave, container } = renderReview({ extras });

    const matches = screen.getByRole("region", { name: MATCHES_HEADING });
    expect(within(matches).getByTestId("match-summary")).toHaveTextContent("Won · 6-4 7-6(5) · vs 4.5 · Clay");
    // The conditions the parser heard are shown open, as chosen chips.
    const conditions = screen.getByTestId("review-conditions");
    expect(conditions).toHaveAttribute("open");
    // The heading stays a heading: it sits outside <summary>, which would hide its semantics.
    const conditionsHeading = screen.getByRole("heading", { level: 2, name: "Conditions" });
    expect(conditionsHeading.closest("summary")).toBeNull();
    expect(screen.getByRole("region", { name: "Conditions" })).toContainElement(conditions);
    expect(within(conditions).getByRole("radio", { name: "Hot" })).toHaveAttribute("aria-checked", "true");
    expect(within(conditions).getByRole("radio", { name: "High humidity" })).toHaveAttribute("aria-checked", "true");

    // The athlete corrects the rating and says it was outdoors.
    await user.click(within(matches).getByRole("button", { name: "Edit match 1" }));
    await user.click(within(within(matches).getByRole("radiogroup", { name: /How you rated your play/ })).getByRole("radio", { name: "8" }));
    await user.click(within(matches).getByRole("button", { name: "Done" }));
    await user.click(within(conditions).getByRole("radio", { name: "Outdoor" }));
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0]?.[0].extras).toEqual({
      matches: [{ score: "6-4 7-6(5)", result: "won", retired_by: null, opponent_level: "4.5", surface: null, self_rating: 8, tournament_id: null }],
      temperature_band: "hot",
      humidity_band: "high",
      indoor: false,
    });
  });

  it("adds a match: the score hint is shown, a malformed score blocks saving, a fixed one is sent", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview();
    expect(screen.getByTestId("review-conditions")).not.toHaveAttribute("open");

    await user.click(screen.getByRole("button", { name: "Add a match" }));
    expect(screen.getByText(SCORE_HINT)).toBeInTheDocument();
    const score = screen.getByLabelText(/^Score/);
    await user.type(score, "six four");
    await user.click(screen.getByRole("radio", { name: "Lost" }));
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave).not.toHaveBeenCalled();
    expect(screen.getByText(REVIEW_FIX_MESSAGE)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Score/)).toHaveAccessibleDescription(`${SCORE_HINT} ${SCORE_ERROR}`);

    await user.clear(screen.getByLabelText(/^Score/));
    await user.type(screen.getByLabelText(/^Score/), "4-6 6-7(3)");
    await user.selectOptions(screen.getByLabelText(/Match surface/), "hard");
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave.mock.calls[0]?.[0].extras).toEqual({
      matches: [{ score: "4-6 6-7(3)", result: "lost", retired_by: null, opponent_level: null, surface: "hard", self_rating: null, tournament_id: null }],
      temperature_band: null,
      humidity_band: null,
      indoor: null,
    });
  });

  it("shows a proposed match without a score and with who retired, and sends them as heard", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview({
      extras: {
        matches: [
          { score: null, result: "lost", opponent_level: "4.5", surface: null, self_rating: null, tournament_id: null },
          { score: "6-3 2-0 ret", result: "won", retired_by: "opponent", opponent_level: null, surface: null, self_rating: null, tournament_id: null },
        ],
        temperature_band: null,
        humidity_band: null,
        indoor: null,
      },
    });
    const matches = screen.getByRole("region", { name: MATCHES_HEADING });
    expect(within(matches).getAllByTestId("match-summary").map((row) => row.textContent)).toEqual([
      "Lost · no score · vs 4.5 · Clay",
      "Won · 6-3 2-0 ret · opponent retired · Clay",
    ]);
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave.mock.calls[0]?.[0].extras?.matches).toEqual([
      { score: null, result: "lost", retired_by: null, opponent_level: "4.5", surface: null, self_rating: null, tournament_id: null },
      { score: "6-3 2-0 ret", result: "won", retired_by: "opponent", opponent_level: null, surface: null, self_rating: null, tournament_id: null },
    ]);
  });

  it("sends no extras when there is no match and nothing about the conditions", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview();
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave.mock.calls[0]?.[0]).not.toHaveProperty("extras");
  });

  it("removes a proposed match, and offers no Matches card for a non-tennis session without matches", async () => {
    const user = userEvent.setup();
    const { onSave, unmount } = renderReview({ extras: { ...extras, temperature_band: null, humidity_band: null } });
    await user.click(screen.getByRole("button", { name: "Remove match 1" }));
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave.mock.calls[0]?.[0]).not.toHaveProperty("extras");
    unmount();

    renderReview({ sport: "strength" });
    expect(screen.queryByRole("region", { name: MATCHES_HEADING })).not.toBeInTheDocument();
  });

  it("sends the start time, a distance and the match detail beside the session, never inside it (2026-12-04)", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview({ extras });
    const startTime = screen.getByLabelText(/^Start time/);
    expect(startTime).toHaveAttribute("type", "time");
    await user.type(startTime, "07:15");
    await user.type(screen.getByLabelText(/^Distance \(km\)/), "5.2");

    const matches = screen.getByRole("region", { name: MATCHES_HEADING });
    await user.click(within(matches).getByRole("button", { name: "Edit match 1" }));
    await user.selectOptions(within(matches).getByLabelText(/^Format/), "best_of_3");
    await user.type(within(matches).getByLabelText(/^Games played/), "23");
    await user.click(within(within(matches).getByRole("radiogroup", { name: /Singles or doubles/ })).getByRole("radio", { name: "Doubles" }));
    await user.click(within(matches).getByRole("button", { name: "Done" }));
    expect(within(matches).getByTestId("match-summary")).toHaveTextContent("Won · 6-4 7-6(5) · Best of 3 · Doubles · 23 games · vs 4.5 · Clay");

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave).toHaveBeenCalledTimes(1);
    const request = onSave.mock.calls[0]?.[0];
    expect(request?.start_time).toBe("07:15");
    expect(request?.activity_distances).toEqual([{ position: 0, reported_distance_m: 5200 }]);
    expect(request?.match_details).toEqual([{ position: 0, format: "best_of_3", games_played: 23, doubles: true }]);
    // `session` stays a ParsedSession and `extras.matches[]` a MatchIn: the API rejects these keys there.
    expect(request?.session).not.toHaveProperty("start_time");
    expect(request?.session.activities[0]).not.toHaveProperty("reported_distance_m");
    expect(request?.session.activities[0]).not.toHaveProperty("distance_km");
    expect(request?.extras?.matches?.[0]).toEqual({ score: "6-4 7-6(5)", result: "won", retired_by: null, opponent_level: "4.5", surface: null, self_rating: null, tournament_id: null });
  });

  it("leaves the three hand-entered keys out of the request when nothing was entered", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview({ extras });
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    const request = onSave.mock.calls[0]?.[0];
    expect(request).not.toHaveProperty("start_time");
    expect(request).not.toHaveProperty("activity_distances");
    expect(request).not.toHaveProperty("match_details");
  });

  it("blocks saving on games that are not a whole number from 0 to 200", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview({ extras });
    const matches = screen.getByRole("region", { name: MATCHES_HEADING });
    await user.click(within(matches).getByRole("button", { name: "Edit match 1" }));
    await user.type(within(matches).getByLabelText(/^Games played/), "250");
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave).not.toHaveBeenCalled();
    expect(screen.getByText(GAMES_PLAYED_ERROR)).toBeInTheDocument();
  });
});
