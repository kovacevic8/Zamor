import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ParsedSession, SessionCreateRequest } from "@/lib/api/types";
import { REVIEW_FIX_MESSAGE, SessionReview } from "./SessionReview";

/** What the stub parser returns for "45 min rallying, felt good" (backend/app/parser/client.py). */
const stubDraft: ParsedSession = {
  sport: "tennis",
  session_date: "2026-09-28",
  duration_min: 45,
  session_rpe: null,
  surface: null,
  activities: [
    {
      name_raw: "45 min rallying, felt good",
      canonical_id: null,
      kind: "sport_drill",
      duration_min: 45,
      sets: null,
      reps: null,
      load_kg: null,
      count: null,
      count_unit: null,
      intensity: null,
      rpe: null,
      side: null,
      confidence: 0.4,
      source: "reported",
      assumptions: ["Stub parser used: no language model configured. Please check every field."],
    },
  ],
  clarification: {
    question: "What was this mostly?",
    options: ["Hitting", "Fitness", "Mixed"],
    activity_index: 0,
    reason: "The mix decides which movement patterns apply.",
  },
  overall_confidence: 0.4,
  notes: null,
};

function renderReview(overrides: Partial<React.ComponentProps<typeof SessionReview>> = {}) {
  const onSave = vi.fn<(request: SessionCreateRequest) => Promise<void>>().mockResolvedValue();
  const onClarify = vi.fn();
  const onBack = vi.fn();
  render(
    <SessionReview
      draft={stubDraft}
      text="45 min rallying, felt good"
      parseRunId="run-1"
      onSave={onSave}
      onClarify={onClarify}
      onBack={onBack}
      {...overrides}
    />,
  );
  return { onSave, onClarify, onBack };
}

describe("SessionReview", () => {
  it("renders the activity with its confidence, source, assumptions and the clarification chips", () => {
    renderReview();

    const card = screen.getByRole("listitem", { name: "Activity 1" });
    expect(within(card).getByLabelText("Activity name")).toHaveValue("45 min rallying, felt good");
    expect(within(card).getByText("Low confidence")).toBeInTheDocument();
    expect(within(card).getByText("Reported by you")).toBeInTheDocument();
    expect(within(card).getByText("Assumptions the parser made")).toBeInTheDocument();
    expect(within(card).getByText(/Stub parser used/)).toBeInTheDocument();
    expect(within(card).getByText(/Not recognized/)).toBeInTheDocument();
    expect(within(card).getByLabelText(/^Duration \(min\)/)).toHaveValue(45);

    expect(screen.getByRole("heading", { name: "What was this mostly?" })).toBeInTheDocument();
    const answers = screen.getByRole("group", { name: "Your answer" });
    for (const option of ["Hitting", "Fitness", "Mixed"]) {
      expect(within(answers).getByRole("button", { name: option })).toHaveAttribute("aria-pressed", "false");
    }
    // The session as a whole shows confidence and source, like the detail screen does.
    const overall = screen.getByText("Overall parse:").parentElement!;
    expect(within(overall).getByText("Low confidence")).toBeInTheDocument();
    expect(within(overall).getByText("Reported by you")).toBeInTheDocument();
    // One activity: no "Remove activity" so the draft always keeps at least one.
    expect(screen.queryByRole("button", { name: "Remove activity" })).not.toBeInTheDocument();
  });

  it("removing the first of three activities keeps the other cards, in order, with their own state", async () => {
    const user = userEvent.setup();
    const base = stubDraft.activities[0]!;
    const draft: ParsedSession = {
      ...stubDraft,
      clarification: null,
      activities: [
        { ...base, name_raw: "Rallying" },
        { ...base, name_raw: "Squats", kind: "strength", duration_min: null, sets: 3, reps: 8, load_kg: 60 },
        { ...base, name_raw: "Serves", count: 50, count_unit: "serves" },
      ],
    };
    const { onSave } = renderReview({ draft });

    // Cards are the list items named "Activity N"; assumption bullets are list items too.
    const cards = () => screen.getAllByRole("listitem", { name: /^Activity \d+$/ });
    const names = () => cards().map((card) => within(card).getByLabelText("Activity name"));
    expect(names().map((input) => (input as HTMLInputElement).value)).toEqual(["Rallying", "Squats", "Serves"]);
    const detailsOpen = () => cards().map((card) => card.querySelector("details")!.hasAttribute("open"));
    // "More" opens itself for the strength and count cards only.
    expect(detailsOpen()).toEqual([false, true, true]);

    const first = screen.getByRole("listitem", { name: "Activity 1" });
    await user.click(within(first).getByRole("button", { name: "Remove activity" }));

    expect(cards()).toHaveLength(2);
    expect(names().map((input) => (input as HTMLInputElement).value)).toEqual(["Squats", "Serves"]);
    // With stable keys the cards keep their own disclosure state instead of inheriting it by index.
    expect(detailsOpen()).toEqual([true, true]);
    const newFirst = screen.getByRole("listitem", { name: "Activity 1" });
    expect(within(newFirst).getByLabelText("Activity name")).toHaveValue("Squats");
    expect(within(newFirst).getByLabelText(/^Weight lifted \(kg\)/)).toHaveValue(60);

    await user.click(screen.getByRole("button", { name: "Save session" }));
    expect(onSave.mock.calls[0]![0].session.activities.map((a) => a.name_raw)).toEqual(["Squats", "Serves"]);
  });

  it("passes edited fields to onSave with the parsed text and parse run id", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview();

    const name = screen.getByLabelText("Activity name");
    await user.clear(name);
    await user.type(name, "Rallying");
    await user.type(screen.getByLabelText(/^RPE \(0-10\)/), "6");
    await user.click(screen.getByRole("button", { name: "Hard" }));
    await user.type(screen.getByLabelText(/^Session RPE \(0-10\)/), "6.5");
    await user.click(screen.getByRole("button", { name: "Save session" }));

    expect(onSave).toHaveBeenCalledTimes(1);
    const request = onSave.mock.calls[0]![0];
    expect(request.original_text).toBe("45 min rallying, felt good");
    expect(request.parse_run_id).toBe("run-1");
    expect(request.session.clarification).toBeNull();
    expect(request.session.session_rpe).toBe(6.5);
    expect(request.session.activities[0]).toMatchObject({
      name_raw: "Rallying",
      rpe: 6,
      intensity: "high",
      duration_min: 45,
      confidence: 0.4,
      source: "reported",
    });
  });

  it("blocks saving with a field error when sets are given without reps", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview();

    await user.type(screen.getByLabelText(/^Sets/), "3");
    await user.click(screen.getByRole("button", { name: "Save session" }));

    expect(onSave).not.toHaveBeenCalled();
    expect(screen.getByText("Add reps to go with the sets.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(REVIEW_FIX_MESSAGE);
    expect(screen.getByLabelText(/^Reps/)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText(/^Reps/)).toHaveFocus();
  });

  it("reports a clarification answer to the parent and shows it selected while re-parsing", async () => {
    const user = userEvent.setup();
    const { onClarify } = renderReview();

    await user.click(screen.getByRole("button", { name: "Hitting" }));
    expect(onClarify).toHaveBeenCalledWith("Hitting");
  });

  it("marks the chosen answer and shows the re-parsing status", () => {
    renderReview({ clarificationAnswer: "Hitting", reparsing: true });

    expect(screen.getByRole("button", { name: "Hitting" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Fitness" })).toBeDisabled();
    expect(screen.getByText("Re-parsing with your answer…")).toBeInTheDocument();
  });

  it("hides the clarification on Skip but keeps the draft saveable", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview();

    await user.click(screen.getByRole("button", { name: "Skip for now" }));
    expect(screen.queryByRole("heading", { name: "What was this mostly?" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save session" }));
    expect(onSave).toHaveBeenCalledTimes(1);
  });

  it("shows the server's message when saving fails", async () => {
    const user = userEvent.setup();
    const { ApiError } = await import("@/lib/api/client");
    const onSave = vi
      .fn<(request: SessionCreateRequest) => Promise<void>>()
      .mockRejectedValue(new ApiError({ status: 422, code: "invalid_activity", message: "sets and reps must be provided together" }));
    renderReview({ onSave });

    await user.click(screen.getByRole("button", { name: "Save session" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("sets and reps must be provided together");
    expect(screen.getByRole("button", { name: "Save session" })).toBeEnabled();
  });

  it("removes the match when asked and offers Back to text", async () => {
    const user = userEvent.setup();
    const draft: ParsedSession = {
      ...stubDraft,
      activities: [{ ...stubDraft.activities[0]!, canonical_id: "tennis_side_to_side_drill" }],
    };
    const { onBack, onSave } = renderReview({ draft });

    expect(screen.getByText("Tennis side to side drill")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Not this? Remove match" }));
    expect(screen.getByText(/Not recognized/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save session" }));
    expect(onSave.mock.calls[0]![0].session.activities[0]?.canonical_id).toBeNull();

    await user.click(screen.getByRole("button", { name: /Back to text/ }));
    expect(onBack).toHaveBeenCalled();
  });
});
