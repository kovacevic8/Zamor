import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ParsedSession, SessionCreateRequest } from "@/lib/api/types";
import { activityToForm } from "@/lib/session/activityForm";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { PICKER_TITLE } from "@/components/load/ActivityPicker";
import { NOT_RECOGNISED_YET } from "./KbChips";
import { NOT_COUNTED_NOTE } from "./SessionFields";
import { ADD_TO_BODY_LOAD, DECODE_TITLE, EDIT_DETAILS_LABEL, REVIEW_FIX_MESSAGE, SessionReview, startsExpanded } from "./SessionReview";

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
  beforeEach(() => resetNavigation());

  it("is titled Decode session, quotes the athlete's text and renders the activity with its source, what was assumed and the clarification chips", async () => {
    const { container } = render(
      <SessionReview
        draft={stubDraft}
        text="45 min rallying, felt good"
        parseRunId="run-1"
        onSave={vi.fn()}
        onClarify={vi.fn()}
        onBack={vi.fn()}
      />,
    );

    expect(screen.getByRole("heading", { level: 1, name: DECODE_TITLE })).toBeInTheDocument();
    expect(screen.getByTestId("decode-bubble")).toHaveTextContent("45 min rallying, felt good");
    // Trim of 2026-12-03: no pipeline legend, a short lead, one short promise by the save action.
    expect(screen.queryByText("Activity → Movements → Body parts → Load")).toBeNull();
    expect(screen.getByText("What Zamor understood")).toBeInTheDocument();
    expect(screen.getByText("Nothing is saved until you confirm")).toBeInTheDocument();
    expect(screen.queryByText(/Everything is editable/)).toBeNull();

    const card = screen.getByRole("listitem", { name: "Activity 1" });
    expect(within(card).getByRole("heading", { level: 3, name: "45 min rallying, felt good" })).toBeInTheDocument();
    expect(within(card).getByTestId("activity-summary")).toHaveTextContent("45 min");
    expect(within(card).getByLabelText("Activity name")).toHaveValue("45 min rallying, felt good");
    // 2026-12-02: facts in place of the confidence badge (docs/DESIGN.md 16.10).
    expect(within(card).queryByText(/confidence/i)).not.toBeInTheDocument();
    expect(within(card).getByTestId("activity-assumed")).toHaveTextContent("1 assumed");
    expect(within(card).getByText("Reported by you")).toBeInTheDocument();
    expect(within(card).getByText("Assumed, not stated")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: /Stub parser used.*Tap to change\./ })).toBeInTheDocument();
    expect(within(card).queryByText(/Your words are kept as written/)).toBeNull();
    expect(within(card).getByLabelText(/^Duration \(min\)/)).toHaveValue(45);
    // Flagged by the parser (low confidence, assumption, no match): the fields start open.
    expect(within(card).getByTestId("activity-details")).toHaveAttribute("open");
    // Unmatched: "Not recognised yet" with the knowledge-base picker instead of chips.
    expect(within(card).getByText(NOT_RECOGNISED_YET)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: PICKER_TITLE })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: ADD_TO_BODY_LOAD })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    expect(screen.getByRole("heading", { name: "What was this mostly?" })).toBeInTheDocument();
    const answers = screen.getByRole("group", { name: "Your answer" });
    for (const option of ["Hitting", "Fitness", "Mixed"]) {
      expect(within(answers).getByRole("button", { name: option })).toHaveAttribute("aria-pressed", "false");
    }
    // The session as a whole says what was stated, what is missing, what was assumed and what
    // is not recognised, with its source, like the detail screen does.
    const overall = screen.getByTestId("session-basis");
    expect(overall).toHaveTextContent(
      "Stated: duration. Not given: effort rating. Assumed: 1 detail, listed with the activity. Not recognised: 1 of 1 activity.",
    );
    expect(within(overall.parentElement!).getByText("Reported by you")).toBeInTheDocument();
    expect(screen.queryByText(/Overall parse/)).not.toBeInTheDocument();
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
    const detailsOpen = () =>
      cards().map((card) => within(card).getByTestId("more-fields").hasAttribute("open"));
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

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave.mock.calls[0]![0].session.activities.map((a) => a.name_raw)).toEqual(["Squats", "Serves"]);
  });

  it("folds the fields of a confident, matched activity and shows its quantities; Edit details opens them", async () => {
    const user = userEvent.setup();
    const base = stubDraft.activities[0]!;
    const draft: ParsedSession = {
      ...stubDraft,
      clarification: null,
      activities: [
        { ...base, name_raw: "Squats", canonical_id: "back_squat", kind: "strength", duration_min: null, sets: 4, reps: 5, load_kg: 100, confidence: 0.92, assumptions: [] },
        { ...base, name_raw: "Serves", canonical_id: "tennis_serve_practice", count: 80, count_unit: "serves", rpe: 8, duration_min: 120, intensity: "high", confidence: 0.9, assumptions: ["Took 'hard' as the intensity."] },
      ],
    };
    renderReview({ draft });

    const squats = screen.getByRole("listitem", { name: "Activity 1" });
    expect(within(squats).getByTestId("activity-summary")).toHaveTextContent("4 × 5 · 100 kg");
    expect(within(squats).getByTestId("activity-details")).not.toHaveAttribute("open");
    expect(startsExpanded(activityToForm(draft.activities[0]!))).toBe(false);
    expect(startsExpanded(activityToForm(draft.activities[1]!))).toBe(true);
    expect(startsExpanded(activityToForm({ ...draft.activities[0]!, confidence: 0.5 }))).toBe(true);
    expect(startsExpanded(activityToForm({ ...draft.activities[0]!, canonical_id: null }))).toBe(true);

    const serves = screen.getByRole("listitem", { name: "Activity 2" });
    expect(within(serves).getByTestId("activity-summary")).toHaveTextContent("120 min · RPE 8 · 80 serves · Hard");
    // An assumption keeps the fields open for checking.
    expect(within(serves).getByTestId("activity-details")).toHaveAttribute("open");

    await user.click(within(squats).getByText(EDIT_DETAILS_LABEL));
    expect(within(squats).getByTestId("activity-details")).toHaveAttribute("open");
    expect(within(squats).getByLabelText(/^Sets/)).toHaveValue(4);
  });

  it("shows movement and body-part chips from the knowledge base for a matched activity, after the list loads", async () => {
    const base = stubDraft.activities[0]!;
    const draft: ParsedSession = {
      ...stubDraft,
      clarification: null,
      activities: [{ ...base, name_raw: "serves", canonical_id: "tennis_serve_practice", confidence: 0.9, assumptions: [] }],
    };
    renderReview({ draft });
    const card = screen.getByRole("listitem", { name: "Activity 1" });
    // One reserved row while the list loads, no "Not recognised yet".
    expect(within(card).getByTestId("kb-chips")).toHaveAttribute("aria-busy", "true");
    expect(within(card).queryByText(NOT_RECOGNISED_YET)).not.toBeInTheDocument();

    const movements = await within(card).findByRole("list", { name: "Serve practice: movements" });
    expect(movements).toHaveTextContent("Overhead serve / throw");
    const parts = within(card).getByRole("list", { name: "Serve practice: body parts" });
    expect(within(parts).getAllByRole("listitem")[0]).toHaveTextContent("Shoulder (primary)");
    expect(within(parts).queryByText(/Whole body/)).not.toBeInTheDocument();
    expect(within(card).queryByText(/Body parts come from the knowledge-base entry/)).toBeNull();
  });

  it("lets the athlete match an unrecognised activity through the picker, which sets its canonical id", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview({ draft: { ...stubDraft, clarification: null } });
    const card = screen.getByRole("listitem", { name: "Activity 1" });

    await user.click(within(card).getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.type(within(dialog).getByLabelText("Search activities"), "rally");
    await user.click(await within(dialog).findByRole("button", { name: /Groundstroke rallying/ }));

    expect(within(card).getByText("Tennis groundstroke rally")).toBeInTheDocument();
    expect(await within(card).findByRole("list", { name: "Groundstroke rallying: movements" })).toBeInTheDocument();
    expect(within(card).queryByText(NOT_RECOGNISED_YET)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave.mock.calls[0]![0].session.activities[0]?.canonical_id).toBe("tennis_groundstroke_rally");
  });

  it("'Tap to change' on an assumption opens the fields and focuses the field it is about", async () => {
    const user = userEvent.setup();
    const base = stubDraft.activities[0]!;
    const draft: ParsedSession = {
      ...stubDraft,
      clarification: null,
      activities: [
        {
          ...base,
          name_raw: "Points",
          canonical_id: "tennis_point_play",
          confidence: 0.9,
          duration_min: 45,
          assumptions: ["Used the session RPE (7) as the intensity.", "Read '45' as 45 minutes."],
        },
      ],
    };
    renderReview({ draft });
    const card = screen.getByRole("listitem", { name: "Activity 1" });

    await user.click(within(card).getByRole("button", { name: /Used the session RPE/ }));
    expect(within(card).getByTestId("activity-details")).toHaveAttribute("open");
    expect(within(card).getByRole("button", { name: "Very easy" })).toHaveFocus();

    await user.click(within(card).getByRole("button", { name: /Read '45' as 45 minutes/ }));
    expect(within(card).getByLabelText(/^Duration \(min\)/)).toHaveFocus();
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
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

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

  it("says a session without an effort rating or a duration will be saved but not counted in load, without blocking the save (audit B1)", async () => {
    const user = userEvent.setup();
    // The stub draft has a duration and no session RPE.
    const { onSave } = renderReview();
    expect(screen.getByTestId("not-counted-hint")).toHaveTextContent(NOT_COUNTED_NOTE);

    // Filling in the effort rating removes the note; clearing the duration brings it back.
    await user.type(screen.getByLabelText(/^Session RPE \(0-10\)/), "6");
    expect(screen.queryByTestId("not-counted-hint")).not.toBeInTheDocument();
    await user.clear(screen.getByLabelText(/^Total duration/));
    expect(screen.getByTestId("not-counted-hint")).toHaveTextContent(NOT_COUNTED_NOTE);

    // Saving is never blocked by it.
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0]![0].session.duration_min).toBeNull();
    expect(onSave.mock.calls[0]![0].session.session_rpe).toBe(6);
  });

  it("blocks saving with a field error when sets are given without reps", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview();

    await user.type(screen.getByLabelText(/^Sets/), "3");
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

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
    expect(screen.getByText("Reading your text again with your answer…")).toBeInTheDocument();
  });

  it("hides the clarification on Skip but keeps the draft saveable", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview();

    await user.click(screen.getByRole("button", { name: "Skip for now" }));
    expect(screen.queryByRole("heading", { name: "What was this mostly?" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave).toHaveBeenCalledTimes(1);
  });

  it("shows the server's message when saving fails", async () => {
    const user = userEvent.setup();
    const { ApiError } = await import("@/lib/api/client");
    const onSave = vi
      .fn<(request: SessionCreateRequest) => Promise<void>>()
      .mockRejectedValue(new ApiError({ status: 422, code: "invalid_activity", message: "sets and reps must be provided together" }));
    renderReview({ onSave });

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

    expect(await screen.findByRole("alert")).toHaveTextContent("sets and reps must be provided together");
    expect(screen.getByRole("button", { name: ADD_TO_BODY_LOAD })).toBeEnabled();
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
    expect(screen.getByText("Not recognised yet")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    expect(onSave.mock.calls[0]![0].session.activities[0]?.canonical_id).toBeNull();

    await user.click(screen.getByRole("button", { name: /Back to text/ }));
    expect(onBack).toHaveBeenCalled();
  });
});
