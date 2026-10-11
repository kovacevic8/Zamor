import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { addWorkoutAsSession, deleteWorkout, ignoreWorkout, linkWorkout, listWorkouts, restoreWorkout, unlinkWorkout } from "@/lib/api/endpoints";
import { DONE_ADDED, DONE_IGNORED, DONE_LINKED, NOT_COUNTED_LINE, RPE_REQUIRED, SESSION_GONE } from "@/lib/integrations/copy";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { PHASE6_IDS } from "@/test/phase6Fixtures";
import { WorkoutsReviewScreen } from "./WorkoutsReviewScreen";

function renderScreen() {
  return render(
    <main>
      <WorkoutsReviewScreen />
    </main>,
  );
}

async function cards() {
  const list = await screen.findByRole("list", { name: /To review|Linked|Added|Ignored/ });
  return within(list).getAllByTestId("workout-card");
}

function cardTitled(title: RegExp): HTMLElement {
  return screen.getAllByTestId("workout-card").find((card) => title.test(within(card).getByRole("heading").textContent ?? ""))!;
}

describe("WorkoutsReviewScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/connections/workouts");
    resetFixtureState();
  });

  it("lists workouts to review with the suggestion, source and confidence, and says nothing counts yet", async () => {
    const { container } = renderScreen();
    expect(screen.getByTestId("not-counted-line")).toHaveTextContent(NOT_COUNTED_LINE);
    const list = await cards();
    expect(list).toHaveLength(2);
    expect(vi.mocked(listWorkouts)).toHaveBeenCalledWith("unreviewed", 50, 0);

    const tennis = cardTitled(/^Tennis · 90 min$/);
    expect(tennis).toHaveTextContent("Mon, 5 Oct 2026");
    expect(tennis).toHaveTextContent("Heart rate: average 142 bpm, highest 178 bpm");
    expect(within(tennis).getByText("From Apple Health")).toBeInTheDocument();
    expect(within(tennis).getByText("Confidence 90% (High)")).toBeInTheDocument();
    const suggestion = within(tennis).getByTestId("workout-suggestion");
    expect(suggestion).toHaveTextContent("Looks like your Monday tennis session");
    expect(suggestion).toHaveTextContent("Mon, 5 Oct 2026 · Side-to-side groundstroke drill · 80 min");
    // Energy is never shown.
    expect(container.textContent).not.toMatch(/kcal|612/);

    const strength = cardTitled(/^Strength training · 45 min$/);
    expect(strength).toHaveTextContent("No logged session on this day matches it.");
    expect(within(strength).queryByRole("button", { name: "Link to this session" })).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("links to the suggested session keeping the athlete's duration by default", async () => {
    const user = userEvent.setup();
    renderScreen();
    await cards();
    const tennis = cardTitled(/^Tennis/);
    await user.click(within(tennis).getByRole("button", { name: "Link to this session" }));
    const box = within(tennis).getByRole("checkbox", { name: "Use the watch's duration (90 min) instead of yours (80 min)" });
    expect(box).not.toBeChecked();
    await user.click(within(tennis).getByRole("button", { name: "Confirm link" }));
    await waitFor(() => expect(screen.getByTestId("workout-status")).toHaveTextContent(DONE_LINKED));
    expect(linkWorkout).toHaveBeenCalledWith(PHASE6_IDS.tennisWorkout, { session_id: PHASE6_IDS.tennisSession, use_wearable_duration: false });
    await waitFor(() => expect(screen.getByTestId("workout-status")).toHaveFocus());
    expect(await cards()).toHaveLength(1);
  });

  it("links using the watch's duration when the athlete ticks the box", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    await cards();
    const tennis = cardTitled(/^Tennis/);
    await user.click(within(tennis).getByRole("button", { name: "Link to this session" }));
    await user.click(within(tennis).getByRole("checkbox"));
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(tennis).getByRole("button", { name: "Confirm link" }));
    await waitFor(() => expect(linkWorkout).toHaveBeenCalledWith(PHASE6_IDS.tennisWorkout, { session_id: PHASE6_IDS.tennisSession, use_wearable_duration: true }));
  });

  it("adds a workout as a session only once an RPE is picked, then links to the new session", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    await cards();
    const strength = cardTitled(/^Strength training/);
    await user.click(within(strength).getByRole("button", { name: "Add as session" }));
    expect(strength).toHaveTextContent(NOT_COUNTED_LINE);
    expect(strength).toHaveTextContent("watch's duration (45 min)");
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(strength).getByRole("button", { name: "Add session" }));
    expect(within(strength).getByRole("alert")).toHaveTextContent(RPE_REQUIRED);
    expect(addWorkoutAsSession).not.toHaveBeenCalled();

    const rpe = within(strength).getByRole("radiogroup", { name: "Session RPE (0-10)" });
    expect(within(rpe).getAllByRole("radio")).toHaveLength(11);
    await user.click(within(rpe).getByRole("radio", { name: "6" }));
    await user.click(within(strength).getByRole("button", { name: "Add session" }));
    await waitFor(() => expect(screen.getByTestId("workout-status")).toHaveTextContent(DONE_ADDED));
    expect(addWorkoutAsSession).toHaveBeenCalledWith(PHASE6_IDS.strengthWorkout, { session_rpe: 6 });
    expect(within(screen.getByTestId("workout-status")).getByRole("link", { name: "Open the session" })).toHaveAttribute(
      "href",
      `/sessions/${PHASE6_IDS.newSession}`,
    );
  });

  it("ignores a workout and restores it from the Ignored tab", async () => {
    const user = userEvent.setup();
    renderScreen();
    await cards();
    await user.click(within(cardTitled(/^Strength training/)).getByRole("button", { name: "Ignore" }));
    await waitFor(() => expect(screen.getByTestId("workout-status")).toHaveTextContent(DONE_IGNORED));
    expect(ignoreWorkout).toHaveBeenCalledWith(PHASE6_IDS.strengthWorkout);

    await user.click(screen.getByRole("tab", { name: "Ignored" }));
    await waitFor(async () => expect(await cards()).toHaveLength(2));
    await user.click(within(cardTitled(/^Strength training/)).getByRole("button", { name: "Move back to review" }));
    await waitFor(() => expect(restoreWorkout).toHaveBeenCalledWith(PHASE6_IDS.strengthWorkout));
  });

  it("deletes an ignored workout after a confirmation", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    await user.click(screen.getByRole("tab", { name: "Ignored" }));
    await waitFor(async () => expect(await cards()).toHaveLength(1));
    const other = cardTitled(/^Other workout/);
    await user.click(within(other).getByRole("button", { name: "Delete" }));
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(other).getByRole("button", { name: "Yes, delete" }));
    await waitFor(() => expect(deleteWorkout).toHaveBeenCalledWith(PHASE6_IDS.ignoredWorkout));
    expect(await screen.findByText("No ignored workouts")).toBeInTheDocument();
  });

  it("shows linked workouts with their session and Unlink; a deleted session offers restore and delete", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    await user.click(screen.getByRole("tab", { name: "Linked" }));
    await waitFor(async () => expect(await cards()).toHaveLength(2));
    const linked = screen.getAllByTestId("workout-card").find((card) => card.textContent?.includes("7.2 km"))!;
    expect(linked).toHaveTextContent("The session uses the watch's duration.");
    expect(within(linked).getByRole("link", { name: "Open the session" })).toHaveAttribute("href", `/sessions/${PHASE6_IDS.runningSession}`);
    expect(within(linked).queryByRole("button", { name: "Delete" })).toBeNull();
    const orphan = screen.getAllByTestId("workout-card").find((card) => card.textContent?.includes(SESSION_GONE))!;
    expect(within(orphan).getByRole("button", { name: "Move back to review" })).toBeInTheDocument();
    expect(within(orphan).getByRole("button", { name: "Delete" })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(linked).getByRole("button", { name: "Unlink" }));
    await waitFor(() => expect(unlinkWorkout).toHaveBeenCalledWith(PHASE6_IDS.linkedWorkout));
  });

  it("shows added workouts with their session and how to undo", async () => {
    const user = userEvent.setup();
    renderScreen();
    await user.click(screen.getByRole("tab", { name: "Added" }));
    await waitFor(async () => expect(await cards()).toHaveLength(1));
    const added = screen.getAllByTestId("workout-card")[0]!;
    expect(added).toHaveTextContent("Added as a session");
    expect(added).toHaveTextContent("To undo, delete the session itself.");
    expect(within(added).queryByRole("button")).toBeNull();
  });

  it("shows the API's message when an action is refused", async () => {
    const user = userEvent.setup();
    vi.mocked(ignoreWorkout).mockRejectedValueOnce(
      new (await import("@/lib/api/client")).ApiError({ status: 409, code: "invalid_workout_state", message: "This workout has already been reviewed. Undo that first to change it." }),
    );
    renderScreen();
    await cards();
    await user.click(within(cardTitled(/^Tennis/)).getByRole("button", { name: "Ignore" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This workout has already been reviewed.");
  });

  it("shows an empty state with the way to import", async () => {
    const user = userEvent.setup();
    renderScreen();
    await cards();
    await user.click(within(cardTitled(/^Tennis/)).getByRole("button", { name: "Ignore" }));
    await waitFor(() => expect(ignoreWorkout).toHaveBeenCalledTimes(1));
    await waitFor(async () => expect(await cards()).toHaveLength(1));
    await user.click(within(cardTitled(/^Strength/)).getByRole("button", { name: "Ignore" }));
    expect(await screen.findByText("Nothing to review")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Import from Apple Health" })).toHaveAttribute("href", "/you/connections");
  });
});
