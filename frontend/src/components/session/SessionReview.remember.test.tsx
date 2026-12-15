/**
 * "Remember this" on the Decode screen (AC3.1c): mapping an unrecognised activity through the
 * picker offers a toggle (on by default); saving the session then saves the phrase, after the
 * session and without blocking it.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ParsedSession, SessionCreateRequest } from "@/lib/api/types";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { PICKER_TITLE } from "@/components/load/ActivityPicker";
import { ApiError } from "@/lib/api/client";
import { createVocabulary } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { rememberLabel } from "./RememberPhraseToggle";
import { ADD_TO_BODY_LOAD, OPEN_SESSION_LABEL, PARSE_PATH_MESSAGES, SessionReview } from "./SessionReview";

const remember = vi.mocked(createVocabulary);

const draft: ParsedSession = {
  sport: "tennis",
  session_date: "2026-10-10",
  duration_min: 45,
  session_rpe: null,
  surface: null,
  activities: [
    {
      name_raw: "red-ball footwork",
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
      assumptions: [],
    },
  ],
  clarification: null,
  overall_confidence: 0.4,
  notes: null,
};

const TOGGLE_NAME = rememberLabel("red-ball footwork", "Tennis footwork drill");

function renderReview(overrides: Partial<React.ComponentProps<typeof SessionReview>> = {}) {
  const onSave = vi.fn<(request: SessionCreateRequest) => Promise<{ id: string }>>().mockResolvedValue({ id: "s1" });
  const onSaved = vi.fn();
  const utils = render(
    <SessionReview draft={draft} text="red-ball footwork 45 min" parseRunId="run-1" onSave={onSave} onSaved={onSaved} onClarify={vi.fn()} onBack={vi.fn()} {...overrides} />,
  );
  return { ...utils, onSave, onSaved };
}

async function pickFootwork(user: ReturnType<typeof userEvent.setup>) {
  const card = screen.getByRole("listitem", { name: "Activity 1" });
  await user.click(within(card).getByRole("button", { name: PICKER_TITLE }));
  const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
  await user.type(within(dialog).getByLabelText("Search activities"), "footwork");
  await user.click(await within(dialog).findByRole("button", { name: /Tennis footwork drill/ }));
  return card;
}

describe("SessionReview: Remember this", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("offers the toggle after a pick, on by default, and saves the phrase after the session", async () => {
    const user = userEvent.setup();
    const { container, onSave, onSaved } = renderReview();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();

    const card = await pickFootwork(user);
    const toggle = within(card).getByRole("checkbox", { name: TOGGLE_NAME });
    expect(toggle).toBeChecked();
    // The label says what it does; no helper sentence under it (trim of 2026-12-03).
    expect(within(card).queryByText("Next time you write it, it's matched straight away.")).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    await vi.waitFor(() => expect(onSaved).toHaveBeenCalledWith("s1"));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0]![0].session.activities[0]?.canonical_id).toBe("tennis_footwork_drill");
    expect(remember).toHaveBeenCalledWith({ phrase: "red-ball footwork", canonical_id: "tennis_footwork_drill" });
    // The phrase is saved after the session, never before.
    expect(remember.mock.invocationCallOrder[0]!).toBeGreaterThan(onSave.mock.invocationCallOrder[0]!);
  });

  it("does not save the phrase when the toggle is off", async () => {
    const user = userEvent.setup();
    const { onSaved } = renderReview();
    const card = await pickFootwork(user);
    await user.click(within(card).getByRole("checkbox", { name: TOGGLE_NAME }));
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    await vi.waitFor(() => expect(onSaved).toHaveBeenCalledWith("s1"));
    expect(remember).not.toHaveBeenCalled();
  });

  it("offers no toggle for a match the parser made, and one again after the athlete changes it", async () => {
    const user = userEvent.setup();
    renderReview({ draft: { ...draft, activities: [{ ...draft.activities[0]!, canonical_id: "tennis_side_to_side_drill", confidence: 0.9 }] } });
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Not this? Remove match" }));
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    await pickFootwork(user);
    expect(screen.getByRole("checkbox", { name: TOGGLE_NAME })).toBeChecked();
  });

  it("keeps the saved session when the phrase fails: a notice and Open session instead of saving twice", async () => {
    const user = userEvent.setup();
    remember.mockRejectedValueOnce(new TypeError("offline"));
    const { onSave, onSaved } = renderReview();
    await pickFootwork(user);
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

    const notice = await screen.findByTestId("phrases-failed");
    expect(notice).toHaveTextContent("Session saved, but the phrase “red-ball footwork” couldn't be saved for next time.");
    expect(onSaved).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: ADD_TO_BODY_LOAD })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: OPEN_SESSION_LABEL }));
    expect(onSaved).toHaveBeenCalledWith("s1");
    expect(onSave).toHaveBeenCalledTimes(1);
  });

  it("shows the API's message for a reserved phrase instead of the generic copy", async () => {
    const user = userEvent.setup();
    remember.mockRejectedValueOnce(new ApiError({ status: 422, code: "reserved_phrase", message: "That phrase is used for repeating a session, so it can\'t be saved." }));
    const { onSave, onSaved } = renderReview();
    await pickFootwork(user);
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));

    const notice = await screen.findByTestId("phrases-failed");
    expect(notice).toHaveTextContent("Session saved. “red-ball footwork”: That phrase is used for repeating a session, so it can\'t be saved.");
    expect(notice).not.toHaveTextContent("couldn't be saved for next time");
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSaved).not.toHaveBeenCalled();
  });

  it("saves no phrase when the save resolves void (a 401 that redirected to /login)", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn<(request: SessionCreateRequest) => Promise<{ id: string } | void>>().mockResolvedValue(undefined);
    const { onSaved } = renderReview({ onSave });
    await pickFootwork(user);
    await user.click(screen.getByRole("button", { name: ADD_TO_BODY_LOAD }));
    await vi.waitFor(() => expect(onSave).toHaveBeenCalledTimes(1));
    await vi.waitFor(() => expect(screen.getByRole("button", { name: ADD_TO_BODY_LOAD })).toBeEnabled());
    expect(remember).not.toHaveBeenCalled();
    expect(onSaved).not.toHaveBeenCalled();
    expect(screen.queryByTestId("phrases-failed")).not.toBeInTheDocument();
  });

  it("says how the draft was produced", () => {
    const { rerender } = render(
      <SessionReview draft={draft} text="s2s" parseRunId="run-1" path="vocabulary" onSave={vi.fn()} onClarify={vi.fn()} onBack={vi.fn()} />,
    );
    expect(screen.getByTestId("parse-path")).toHaveTextContent(PARSE_PATH_MESSAGES.vocabulary!);
    rerender(<SessionReview draft={draft} text="same as last time" parseRunId="run-1" path="repeat" onSave={vi.fn()} onClarify={vi.fn()} onBack={vi.fn()} />);
    expect(screen.getByTestId("parse-path")).toHaveTextContent(PARSE_PATH_MESSAGES.repeat!);
    rerender(<SessionReview draft={draft} text="45 min" parseRunId="run-1" path="llm" onSave={vi.fn()} onClarify={vi.fn()} onBack={vi.fn()} />);
    expect(screen.queryByTestId("parse-path")).not.toBeInTheDocument();
  });
});
