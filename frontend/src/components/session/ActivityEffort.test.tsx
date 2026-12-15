/**
 * Effort on every activity (owner, 2026-12-04; docs/DESIGN.md section 16.17): "How hard was it?"
 * as a 0 to 10 radio group with the effort scale's verbal anchors on each activity of the review, asked for and never forced, and
 * "Add effort" on a saved activity without a rating.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ActivityPatch, ParsedSession, SessionCreateRequest, SessionDetail } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import { SESSION_DETAIL_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { EFFORT_ANCHORS, EFFORT_ANCHOR_LEGEND } from "@/lib/session/effort";
import { BANNED_WORDING } from "@/test/wording";

const getSession = vi.fn<() => Promise<SessionDetail>>();
const patchActivity = vi.fn<(id: string, position: number, patch: ActivityPatch) => Promise<unknown>>();

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", async () => ({
  ...(await import("@/test/fixtureEndpoints")),
  getSession: () => getSession(),
  getSessionLoad: () => Promise.resolve(SESSION_LOAD_EXPLANATION_FIXTURE),
  patchActivity: (id: string, position: number, patch: ActivityPatch) => patchActivity(id, position, patch),
}));

import {
  ADD_EFFORT_LABEL,
  EFFORT_LABEL,
  effortChip,
  effortMissingMessage,
  effortRatedText,
  needsEffort,
  rateMissingLabel,
  sessionEffortForAllLabel,
} from "./ActivityEffort";
import { SessionDetailScreen } from "./SessionDetailScreen";
import { ADD_TO_BODY_LOAD, SessionReview } from "./SessionReview";

type DraftActivity = ParsedSession["activities"][number];

function activity(name: string, extra: Partial<DraftActivity> = {}): DraftActivity {
  return {
    name_raw: name,
    canonical_id: null,
    kind: "sport_drill",
    duration_min: 20,
    sets: null,
    reps: null,
    load_kg: null,
    count: null,
    count_unit: null,
    intensity: null,
    rpe: null,
    side: null,
    confidence: 0.8,
    source: "reported",
    assumptions: [],
    ...extra,
  };
}

function draftWith(activities: DraftActivity[], sessionRpe: number | null = null): ParsedSession {
  return {
    sport: "tennis",
    session_date: "2026-12-04",
    duration_min: 80,
    session_rpe: sessionRpe,
    surface: null,
    activities,
    clarification: null,
    overall_confidence: 0.8,
    notes: null,
  };
}

function renderReview(draft: ParsedSession, overrides: Partial<React.ComponentProps<typeof SessionReview>> = {}) {
  const onSave = vi.fn<(request: SessionCreateRequest) => Promise<{ id: string }>>().mockResolvedValue({ id: "s-1" });
  const utils = render(<SessionReview draft={draft} text="x" parseRunId="run-1" onSave={onSave} onClarify={vi.fn()} onBack={vi.fn()} {...overrides} />);
  return { onSave, ...utils };
}

const card = (n: number) => screen.getByRole("listitem", { name: `Activity ${String(n)}` });
const group = (n: number) => within(card(n)).getByRole("radiogroup", { name: EFFORT_LABEL });
const checked = (n: number) => within(group(n)).queryAllByRole("radio", { checked: true }).map((radio) => radio.textContent);

describe("effort copy", () => {
  it("uses the owner's words, with a singular form", () => {
    expect(EFFORT_LABEL).toBe("How hard was it?");
    // One effort scale everywhere: 0 to 10 with the modified Borg CR-10 anchors (Foster 2001); 6, 8 and 9 unlabelled.
    expect(EFFORT_ANCHORS).toEqual({
      0: "Rest",
      1: "Very, very easy",
      2: "Easy",
      3: "Moderate",
      4: "Somewhat hard",
      5: "Hard",
      7: "Very hard",
      10: "Maximal",
    });
    expect(EFFORT_ANCHOR_LEGEND).toBe("0 Rest · 1 Very, very easy · 2 Easy · 3 Moderate · 4 Somewhat hard · 5 Hard · 7 Very hard · 10 Maximal");
    expect(ADD_EFFORT_LABEL).toBe("Add effort");
    expect(effortMissingMessage(3, false)).toBe("3 activities have no effort rating. They are estimated as moderate effort.");
    expect(effortMissingMessage(1, false)).toBe("1 activity has no effort rating. It is estimated as moderate effort.");
    // With a session rating the engine uses that for them, so the line says so instead.
    expect(effortMissingMessage(2, true)).toBe("2 activities have no effort rating. They are estimated from the session's effort rating.");
    expect(effortMissingMessage(1, true)).toBe("1 activity has no effort rating. It is estimated from the session's effort rating.");
    expect(rateMissingLabel(2)).toBe("Rate them");
    expect(rateMissingLabel(1)).toBe("Rate it");
    expect(sessionEffortForAllLabel(7)).toBe("Use 7 for all");
    expect(effortRatedText(7.5)).toBe("Rated 7.5");
  });

  it("selects a chip only for a whole rating from 0 to 10, and asks only when no intensity was stated either", () => {
    expect(effortChip("8")).toBe(8);
    expect(effortChip("7.5")).toBeNull();
    expect(effortChip("0")).toBe(0);
    expect(effortChip("-1")).toBeNull();
    expect(effortChip("")).toBeNull();
    expect(effortChip("11")).toBeNull();
    expect(needsEffort({ rpe: "", intensity: "" })).toBe(true);
    expect(needsEffort({ rpe: "", intensity: "high" })).toBe(false);
    expect(needsEffort({ rpe: "0", intensity: "" })).toBe(false);
  });
});

describe("SessionReview: effort on every activity", () => {
  beforeEach(() => resetNavigation());

  it("asks 'How hard was it?' on every activity, outside Edit, with the parser's rating selected", async () => {
    const { container } = renderReview(draftWith([activity("serves", { rpe: 8 }), activity("rallying", { rpe: 7.5 }), activity("footwork")]));

    for (const n of [1, 2, 3]) {
      const radios = within(group(n)).getAllByRole("radio");
      expect(radios.map((radio) => radio.textContent)).toEqual(["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]);
      // The verbal anchors are on the control: in each anchored chip's name and as a line under the chips.
      expect(radios.map((radio) => radio.getAttribute("aria-label"))).toEqual([
        "0 Rest",
        "1 Very, very easy",
        "2 Easy",
        "3 Moderate",
        "4 Somewhat hard",
        "5 Hard",
        null,
        "7 Very hard",
        null,
        null,
        "10 Maximal",
      ]);
      expect(group(n)).toHaveAccessibleDescription(EFFORT_ANCHOR_LEGEND);
      expect(within(card(n)).getByText(EFFORT_ANCHOR_LEGEND, { selector: `[data-testid$="-anchors"]` })).toBeVisible();
      // Directly on the activity: not inside the "Edit details" disclosure.
      expect(group(n).closest("details")).toBeNull();
    }
    // A whole rating is the selected chip.
    expect(checked(1)).toEqual(["8"]);
    // A half value: the number as text beside the group, nothing selected.
    expect(checked(2)).toEqual([]);
    expect(within(card(2)).getByText("Rated 7.5")).toBeInTheDocument();
    expect(within(card(1)).queryByText(/^Rated /)).toBeNull();
    // Not given: nothing selected, nothing printed.
    expect(checked(3)).toEqual([]);
    expect(within(card(3)).queryByText(/^Rated /)).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("with nothing chosen, the keyboard stop is 5, not 0: Tab then Space never records a zero-load activity by accident", async () => {
    const user = userEvent.setup();
    renderReview(draftWith([activity("footwork")]));
    const radios = within(group(1)).getAllByRole("radio");
    // One tabbable chip, the middle of the scale; nothing selected yet.
    expect(radios.filter((radio) => radio.tabIndex === 0).map((radio) => radio.textContent)).toEqual(["5"]);
    expect(checked(1)).toEqual([]);
    radios[5]!.focus();
    await user.keyboard(" ");
    expect(checked(1)).toEqual(["5"]);
    expect(checked(1)).not.toContain("0");
    // Once chosen, the chosen chip is the stop (roving tabindex), and the arrows still reach 0.
    expect(radios.filter((radio) => radio.tabIndex === 0).map((radio) => radio.textContent)).toEqual(["5"]);
    await user.keyboard("{Home}");
    expect(checked(1)).toEqual(["0"]);
  });

  it("choosing a chip writes rpe on that activity: the number field and the summary stay in step, and a half value is replaced", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview(draftWith([activity("serves", { rpe: 8 }), activity("rallying", { rpe: 7.5 }), activity("footwork")]));

    await user.click(within(group(2)).getByRole("radio", { name: "6" }));
    expect(checked(2)).toEqual(["6"]);
    expect(within(card(2)).queryByText("Rated 7.5")).toBeNull();
    expect(within(card(2)).getByLabelText(/^RPE \(0-10\)/)).toHaveValue(6);
    expect(within(card(2)).getByTestId("activity-summary")).toHaveTextContent("RPE 6");
    // The others are untouched.
    expect(checked(1)).toEqual(["8"]);
    expect(checked(3)).toEqual([]);

    // The number field drives the chips too; 0 (rest) is a chip like the others.
    fireEvent.change(within(card(3)).getByLabelText(/^RPE \(0-10\)/), { target: { value: "9" } });
    expect(checked(3)).toEqual(["9"]);
    fireEvent.change(within(card(3)).getByLabelText(/^RPE \(0-10\)/), { target: { value: "0" } });
    expect(checked(3)).toEqual(["0"]);
    expect(within(card(3)).queryByText("Rated 0")).toBeNull();
    expect(within(group(3)).getByRole("radio", { name: "0 Rest" })).toBeChecked();
    // The number field carries the same anchors.
    expect(within(card(3)).getByLabelText(/^RPE \(0-10\)/)).toHaveAccessibleDescription(EFFORT_ANCHOR_LEGEND);

    await user.click(within(group(3)).getByRole("radio", { name: "4 Somewhat hard" }));
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    expect(onSave.mock.calls[0]![0].session.activities.map((item) => item.rpe)).toEqual([8, 6, 4]);
  });

  it("a rating replaces a stated intensity word on that activity, which would otherwise outrank it in the estimate", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview(draftWith([activity("serves", { intensity: "high" })]));
    // Stated intensity and no rating: not asked for in the line above Save.
    expect(screen.queryByTestId("effort-missing")).toBeNull();
    await user.click(within(group(1)).getByRole("radio", { name: "5 Hard" }));
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    expect(onSave.mock.calls[0]![0].session.activities[0]).toMatchObject({ rpe: 5, intensity: null });
  });

  it("is asked for, not forced: one line above Save counts what is missing, 'Rate them' goes to the first one, Save stays on", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview(draftWith([activity("serves", { rpe: 8 }), activity("rallying"), activity("footwork"), activity("stretching", { intensity: "low" })]));

    const line = screen.getByTestId("effort-missing");
    expect(line).toHaveTextContent("2 activities have no effort rating. They are estimated as moderate effort.");
    const save = screen.getByRole("button", { name: ADD_TO_BODY_LOAD });
    expect(save).toBeEnabled();
    // Above Save in the page.
    expect(line.compareDocumentPosition(save) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // No session rating: nothing to fill from.
    expect(screen.queryByRole("button", { name: /^Use .* for all$/ })).toBeNull();

    await user.click(within(line).getByRole("button", { name: "Rate them" }));
    expect(group(2).contains(document.activeElement)).toBe(true);
    expect(document.activeElement).toHaveAttribute("role", "radio");

    // Singular once one is left.
    await user.click(within(group(2)).getByRole("radio", { name: "6" }));
    expect(screen.getByTestId("effort-missing")).toHaveTextContent("1 activity has no effort rating. It is estimated as moderate effort.");
    await user.click(within(screen.getByTestId("effort-missing")).getByRole("button", { name: "Rate it" }));
    expect(group(3).contains(document.activeElement)).toBe(true);

    // Saving with one still missing works; that activity goes without a rating.
    await user.click(save);
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    expect(onSave.mock.calls[0]![0].session.activities.map((item) => item.rpe)).toEqual([8, 6, null, null]);

    // Nothing missing: no line.
    await user.click(within(group(3)).getByRole("radio", { name: "3 Moderate" }));
    expect(screen.queryByTestId("effort-missing")).toBeNull();
  });

  it("'Use N for all' fills the session's effort rating into the missing ones only", async () => {
    const user = userEvent.setup();
    const { onSave } = renderReview(draftWith([activity("serves", { rpe: 9 }), activity("rallying"), activity("footwork", { rpe: 4.5 }), activity("stretching")], 7));

    expect(screen.getByTestId("effort-missing")).toHaveTextContent("2 activities have no effort rating. They are estimated from the session's effort rating.");
    await user.click(screen.getByRole("button", { name: "Use 7 for all" }));
    expect(checked(1)).toEqual(["9"]);
    expect(checked(2)).toEqual(["7"]);
    expect(within(card(3)).getByText("Rated 4.5")).toBeInTheDocument();
    expect(checked(4)).toEqual(["7"]);
    // All rated: the line and the button go.
    expect(screen.queryByTestId("effort-missing")).toBeNull();
    expect(screen.queryByRole("button", { name: "Use 7 for all" })).toBeNull();

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    expect(onSave.mock.calls[0]![0].session.activities.map((item) => item.rpe)).toEqual([9, 7, 4.5, 7]);
  });

  it("follows the session rating as it is typed: the button's number changes with it", () => {
    renderReview(draftWith([activity("rallying")]));
    expect(screen.queryByRole("button", { name: /^Use .* for all$/ })).toBeNull();
    fireEvent.change(document.getElementById("review-session-session_rpe")!, { target: { value: "6" } });
    expect(screen.getByRole("button", { name: "Use 6 for all" })).toBeInTheDocument();
    expect(screen.getByTestId("effort-missing")).toHaveTextContent("1 activity has no effort rating. It is estimated from the session's effort rating.");
  });

  it("does not ask how hard a planned session was", () => {
    renderReview(draftWith([activity("rallying")]), {
      variant: { kind: "plan", title: "Plan a session", intro: "What you intend to do.", submitLabel: "Save plan", backLabel: "Back" },
    });
    expect(screen.queryByRole("radiogroup", { name: EFFORT_LABEL })).toBeNull();
    expect(screen.queryByTestId("effort-missing")).toBeNull();
  });
});

describe("SessionDetailScreen: Add effort", () => {
  const ID = SESSION_DETAIL_FIXTURE.id;
  const base = SESSION_DETAIL_FIXTURE.activities[0]!;
  const detail = (rpes: Array<number | null>, intensity: SessionDetail["activities"][number]["intensity"] = null): SessionDetail => ({
    ...SESSION_DETAIL_FIXTURE,
    activities: rpes.map((rpe, position) => ({ ...base, id: `act-${String(position)}`, position, name_raw: `drill ${String(position + 1)}`, rpe, intensity })),
  });

  beforeEach(() => {
    resetNavigation();
    setPathname(`/sessions/${ID}`);
    getSession.mockReset();
    patchActivity.mockReset().mockResolvedValue({});
  });

  it("offers 'Add effort' only where an activity has no rating, and saves the chosen rating through the activity PATCH", async () => {
    const user = userEvent.setup();
    getSession.mockResolvedValueOnce(detail([7, null])).mockResolvedValue(detail([7, 6]));
    render(
      <main>
        <SessionDetailScreen id={ID} />
      </main>,
    );
    await screen.findByRole("listitem", { name: "Activity 2" });

    expect(within(card(1)).queryByRole("button", { name: ADD_EFFORT_LABEL })).toBeNull();
    const add = within(card(2)).getByRole("button", { name: ADD_EFFORT_LABEL });
    expect(add).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("radiogroup", { name: EFFORT_LABEL })).toBeNull();

    await user.click(add);
    expect(add).toHaveAttribute("aria-expanded", "true");
    const radios = within(card(2)).getByRole("radiogroup", { name: EFFORT_LABEL });
    expect(radios).toHaveAccessibleDescription(EFFORT_ANCHOR_LEGEND);
    // Focus moves into the group.
    expect(radios.contains(document.activeElement)).toBe(true);

    await user.click(within(radios).getByRole("radio", { name: "6" }));
    await waitFor(() => expect(patchActivity).toHaveBeenCalledTimes(1));
    expect(patchActivity).toHaveBeenCalledWith(ID, 1, { rpe: 6 });
    // Saved: the screen reloads, the rating shows and the action is gone.
    await waitFor(() => expect(screen.queryByRole("button", { name: ADD_EFFORT_LABEL })).toBeNull());
    expect(screen.queryByRole("radiogroup", { name: EFFORT_LABEL })).toBeNull();
    expect(await screen.findByRole("status")).toHaveTextContent(/^Changes saved\./);
  });

  it("replaces a stated intensity word with the rating, and says when the save failed", async () => {
    const user = userEvent.setup();
    getSession.mockResolvedValue(detail([null], "high"));
    patchActivity.mockRejectedValueOnce(new Error("boom"));
    render(
      <main>
        <SessionDetailScreen id={ID} />
      </main>,
    );
    await screen.findByRole("listitem", { name: "Activity 1" });
    await user.click(within(card(1)).getByRole("button", { name: ADD_EFFORT_LABEL }));
    await user.click(within(card(1)).getByRole("radio", { name: "8" }));

    await waitFor(() => expect(patchActivity).toHaveBeenCalledWith(ID, 0, { rpe: 8, intensity: null }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Couldn't save the effort rating. Please try again.");
    expect(alert).not.toHaveTextContent("boom");
    // The control stays open for another try.
    expect(within(card(1)).getByRole("radiogroup", { name: EFFORT_LABEL })).toBeInTheDocument();
  });
});
