import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { ApiError } from "@/lib/api/client";
import { createIllnessNote, deleteIllnessNote, getIllnessOptions, getRecovery, listIllnessNotes, updateIllnessNote } from "@/lib/api/endpoints";
import { resetFixtureState, setFixtureIllnessNotes, setFixtureRecoveryEmpty } from "@/test/fixtureEndpoints";
import { ILLNESS_GUIDANCE_MESSAGE, ILLNESS_IDS, ILLNESS_OPTIONS_FIXTURE, seededIllnessNotes } from "@/test/illnessFixtures";
import { RecoveryScreen } from "./RecoveryScreen";

/** A mark or a guidance line must never be drawn in a colour that reads as good or bad. */
const VERDICT_COLOURS = /\b(?:text|bg|border|fill|stroke)-(?:red|green|emerald|rose|error|amber|orange)\b/;

function renderScreen() {
  return render(
    <main>
      <RecoveryScreen />
    </main>,
  );
}

async function section() {
  return screen.findByRole("region", { name: "Illness notes" });
}

/** Opens the form once the options have arrived. */
async function openForm(user: ReturnType<typeof userEvent.setup>) {
  const add = within(await section()).getByRole("button", { name: "Add an illness note" });
  await waitFor(() => expect(add).toBeEnabled());
  await user.click(add);
  return screen.getByRole("dialog", { name: "Illness note" });
}

describe("Illness notes on the Recovery screen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/recovery");
    resetFixtureState();
  });

  it("shows the section with nothing logged, and asks for the 28 days ending today", async () => {
    const { container } = renderScreen();
    const notes = await section();
    expect(within(notes).getByRole("heading", { level: 2, name: "Illness notes" })).toBeInTheDocument();
    expect(within(notes).getByText("Only you can see these.")).toBeInTheDocument();
    expect(await within(notes).findByText("No illness notes in the last 28 days.")).toBeInTheDocument();
    expect(listIllnessNotes).toHaveBeenCalledWith("2026-09-14", "2026-10-11");
    // No note, so no mark and no line about marks on any card.
    expect(screen.queryByTestId("sparkline-mark")).toBeNull();
    expect(screen.queryByTestId("recovery-illness-days")).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("is there for an athlete with no imported recovery values", async () => {
    setFixtureRecoveryEmpty();
    setFixtureIllnessNotes(seededIllnessNotes());
    renderScreen();
    expect(await screen.findByText("Nothing imported yet")).toBeInTheDocument();
    const notes = await section();
    expect(await within(notes).findAllByTestId("illness-note")).toHaveLength(2);
    expect(within(notes).getByRole("button", { name: "Add an illness note" })).toBeInTheDocument();
  });

  it("is there when the recovery values could not be fetched", async () => {
    vi.mocked(getRecovery).mockRejectedValueOnce(new ApiError({ status: 500, code: "http_error", message: "Couldn't fetch your recovery values. Please try again." }));
    renderScreen();
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't fetch your recovery values");
    expect(await section()).toBeInTheDocument();
  });

  it("lists the notes newest first with the server's labels, and the server's sentence with its reasons only where it sent one", async () => {
    setFixtureIllnessNotes(seededIllnessNotes());
    const { container } = renderScreen();
    const list = await within(await section()).findByRole("list", { name: "Illness notes, last 28 days" });
    const rows = within(list).getAllByTestId("illness-note");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Tue 6 Oct · Fever, Aches");
    expect(rows[0]).toHaveTextContent("Did not train · Stayed in bed.");
    expect(within(rows[0]!).getByTestId("illness-guidance-message")).toHaveTextContent(ILLNESS_GUIDANCE_MESSAGE);
    expect(within(rows[0]!).getAllByTestId("illness-guidance-reason").map((node) => node.textContent)).toEqual(["You ticked: fever."]);
    // A note that was not just saved is not a live region: the sentence is not announced on every visit.
    expect(within(rows[0]!).getByTestId("illness-guidance")).not.toHaveAttribute("role");
    expect(rows[1]).toHaveTextContent("Mon 5 Oct · Sore throat, Cough");
    expect(rows[1]).toHaveTextContent("Did less or changed it");
    expect(within(rows[1]!).queryByTestId("illness-guidance")).toBeNull();
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(container.innerHTML).not.toMatch(VERDICT_COLOURS);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("marks the days with a note on each 28-day line, and says the same in words", async () => {
    setFixtureIllnessNotes(seededIllnessNotes());
    renderScreen();
    const resting = await screen.findByRole("region", { name: "Resting heart rate" });
    const line = await within(resting).findByTestId("recovery-illness-days");
    expect(line).toHaveTextContent("Illness note on 2 days: 5 Oct, 6 Oct");
    const marks = within(resting).getAllByTestId("sparkline-mark");
    expect(marks).toHaveLength(2);
    // Neutral: the line's own colour, dashed; no colour of its own.
    for (const mark of marks) {
      expect(mark).toHaveAttribute("stroke", "currentColor");
      expect(mark).toHaveAttribute("stroke-dasharray");
    }
    // 5 Oct is day 21 of the 28 ending 11 Oct, 6 Oct day 22: left to right in date order.
    expect(Number(marks[0]?.getAttribute("x1"))).toBeLessThan(Number(marks[1]?.getAttribute("x1")));
    expect(within(resting).getByTestId("sparkline")).toHaveAttribute("aria-hidden", "true");
    // The same words on the other card with a line; none on the card without one.
    expect(within(screen.getByRole("region", { name: "Heart rate variability (SDNN)" })).getByTestId("recovery-illness-days")).toHaveTextContent("Illness note on 2 days: 5 Oct, 6 Oct");
    expect(within(screen.getByRole("region", { name: "Sleep time" })).queryByTestId("recovery-illness-days")).toBeNull();
  });

  it("the form has a labelled date (not after today), the server's symptom ticks and training answers, and a note of at most 500 characters", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    const dialog = await openForm(user);
    expect(getIllnessOptions).toHaveBeenCalledTimes(1);
    const date = within(dialog).getByLabelText("Date");
    expect(date).toHaveValue("2026-10-11");
    expect(date).toHaveAttribute("max", "2026-10-11");
    const ticks = within(within(dialog).getByRole("group", { name: "Symptoms" })).getAllByRole("button");
    expect(ticks.map((tick) => tick.textContent)).toEqual(ILLNESS_OPTIONS_FIXTURE.symptoms.map((option) => option.label));
    for (const tick of ticks) expect(tick).toHaveAttribute("aria-pressed", "false");
    const answers = within(within(dialog).getByRole("radiogroup", { name: "Did you train?" })).getAllByRole("radio");
    expect(answers.map((answer) => answer.textContent)).toEqual(["Trained as planned", "Did less or changed it", "Did not train"]);
    expect(within(dialog).getByLabelText(/Note/)).toHaveAttribute("maxlength", "500");
    expect(dialog.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("does not save without a symptom and a training answer, and says what is missing", async () => {
    const user = userEvent.setup();
    renderScreen();
    const dialog = await openForm(user);
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent("Tick at least one symptom and say whether you trained.");
    expect(within(dialog).getByRole("button", { name: "Fever" })).toHaveFocus();
    await user.click(within(dialog).getByRole("button", { name: "Cough" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent("Tick at least one symptom and say whether you trained.");
    expect(within(dialog).getByRole("radio", { name: "Trained as planned" })).toHaveFocus();
    expect(createIllnessNote).not.toHaveBeenCalled();
  });

  it("does not send a date after today", async () => {
    const user = userEvent.setup();
    renderScreen();
    const dialog = await openForm(user);
    const date = within(dialog).getByLabelText("Date");
    await user.clear(date);
    await user.type(date, "2026-10-12");
    await user.click(within(dialog).getByRole("button", { name: "Cough" }));
    await user.click(within(dialog).getByRole("radio", { name: "Did not train" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent("Choose a date up to today.");
    expect(createIllnessNote).not.toHaveBeenCalled();
  });

  it("saves a note with the keyboard alone, lists it, announces the server's guidance once and marks the day", async () => {
    const user = userEvent.setup();
    const { container } = renderScreen();
    const dialog = await openForm(user);
    const fever = within(dialog).getByRole("button", { name: "Fever" });
    fever.focus();
    await user.keyboard(" ");
    expect(fever).toHaveAttribute("aria-pressed", "true");
    within(dialog).getByRole("button", { name: "Cough" }).focus();
    await user.keyboard("{Enter}");
    within(dialog).getByRole("radio", { name: "Trained as planned" }).focus();
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(within(dialog).getByRole("radio", { name: "Did not train" })).toHaveAttribute("aria-checked", "true");
    await user.type(within(dialog).getByLabelText(/Note/), "  Slept most of the day.  ");
    await user.keyboard("{Tab}{Enter}");

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(createIllnessNote).toHaveBeenCalledWith({ date: "2026-10-11", symptoms: ["fever", "cough"], trained: "no", note: "Slept most of the day." });
    const notes = await section();
    const row = await within(notes).findByTestId("illness-note");
    expect(row).toHaveTextContent("Sun 11 Oct · Fever, Cough");
    expect(row).toHaveTextContent("Did not train · Slept most of the day.");
    const guidance = within(row).getByTestId("illness-guidance");
    expect(guidance).toHaveAttribute("role", "status");
    expect(guidance).toHaveTextContent(ILLNESS_GUIDANCE_MESSAGE);
    expect(guidance).toHaveTextContent("You ticked: fever.");
    expect(within(notes).getByTestId("illness-status")).toHaveTextContent("Illness note saved.");
    const resting = screen.getByRole("region", { name: "Resting heart rate" });
    expect(await within(resting).findByTestId("recovery-illness-days")).toHaveTextContent("Illness note on 1 day: 11 Oct");
    expect(container.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("keeps the form open with the server's message when the save is refused", async () => {
    const user = userEvent.setup();
    vi.mocked(createIllnessNote).mockRejectedValueOnce(new ApiError({ status: 422, code: "date_in_future", message: "That date hasn't happened yet." }));
    renderScreen();
    const dialog = await openForm(user);
    await user.click(within(dialog).getByRole("button", { name: "Aches" }));
    await user.click(within(dialog).getByRole("radio", { name: "Trained as planned" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("That date hasn't happened yet.")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Illness note" })).toBeInTheDocument();
    // Nothing was lost: the tick is still there.
    expect(within(dialog).getByRole("button", { name: "Aches" })).toHaveAttribute("aria-pressed", "true");
  });

  it("edits a note: the form opens with its values and replaces it", async () => {
    const user = userEvent.setup();
    setFixtureIllnessNotes(seededIllnessNotes());
    renderScreen();
    const notes = await section();
    const edit = await within(notes).findByRole("button", { name: "Edit illness note for Tue 6 Oct" });
    await waitFor(() => expect(edit).toBeEnabled());
    await user.click(edit);
    const dialog = screen.getByRole("dialog", { name: "Illness note" });
    expect(within(dialog).getByLabelText("Date")).toHaveValue("2026-10-06");
    expect(within(dialog).getByRole("button", { name: "Fever" })).toHaveAttribute("aria-pressed", "true");
    expect(within(dialog).getByRole("button", { name: "Aches" })).toHaveAttribute("aria-pressed", "true");
    expect(within(dialog).getByRole("button", { name: "Cough" })).toHaveAttribute("aria-pressed", "false");
    expect(within(dialog).getByRole("radio", { name: "Did not train" })).toHaveAttribute("aria-checked", "true");
    expect(within(dialog).getByLabelText(/Note/)).toHaveValue("Stayed in bed.");

    await user.click(within(dialog).getByRole("button", { name: "Fever" }));
    await user.click(within(dialog).getByRole("radio", { name: "Did less or changed it" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(updateIllnessNote).toHaveBeenCalledWith(ILLNESS_IDS.fever, { date: "2026-10-06", symptoms: ["aches"], trained: "reduced", note: "Stayed in bed." });
    expect(createIllnessNote).not.toHaveBeenCalled();
    await waitFor(() => expect(within(notes).getAllByTestId("illness-note")[0]).toHaveTextContent("Tue 6 Oct · Aches"));
    // The fever tick is gone, so the server no longer sends the sentence.
    expect(within(notes).queryByTestId("illness-guidance")).toBeNull();
  });

  it("deletes a note, says so, keeps focus in the section and removes its mark", async () => {
    const user = userEvent.setup();
    setFixtureIllnessNotes(seededIllnessNotes());
    renderScreen();
    const notes = await section();
    await user.click(await within(notes).findByRole("button", { name: "Delete illness note for Mon 5 Oct" }));
    await waitFor(() => expect(within(notes).getAllByTestId("illness-note")).toHaveLength(1));
    expect(deleteIllnessNote).toHaveBeenCalledWith(ILLNESS_IDS.cold);
    expect(within(notes).getByTestId("illness-status")).toHaveTextContent("Illness note deleted.");
    expect(within(notes).getByRole("button", { name: "Add an illness note" })).toHaveFocus();
    const resting = screen.getByRole("region", { name: "Resting heart rate" });
    await waitFor(() => expect(within(resting).getByTestId("recovery-illness-days")).toHaveTextContent("Illness note on 1 day: 6 Oct"));
    expect(within(resting).getAllByTestId("sparkline-mark")).toHaveLength(1);
  });

  it("shows an error and keeps the note when the delete fails", async () => {
    const user = userEvent.setup();
    setFixtureIllnessNotes(seededIllnessNotes());
    vi.mocked(deleteIllnessNote).mockRejectedValueOnce(new TypeError("offline"));
    renderScreen();
    const notes = await section();
    await user.click(await within(notes).findByRole("button", { name: "Delete illness note for Mon 5 Oct" }));
    expect(await within(notes).findByRole("alert")).toHaveTextContent("Couldn't delete that note. Please try again.");
    expect(within(notes).getAllByTestId("illness-note")).toHaveLength(2);
  });

  it("shows an error with a retry when the notes can't be fetched", async () => {
    const user = userEvent.setup();
    vi.mocked(listIllnessNotes).mockRejectedValueOnce(new TypeError("offline"));
    renderScreen();
    const notes = await section();
    expect(await within(notes).findByRole("alert")).toHaveTextContent("Couldn't fetch your illness notes. Please try again.");
    await user.click(within(notes).getByRole("button", { name: "Try again" }));
    expect(await within(notes).findByText("No illness notes in the last 28 days.")).toBeInTheDocument();
  });

  it("keeps Add off and offers a retry while the form's options can't be fetched", async () => {
    const user = userEvent.setup();
    vi.mocked(getIllnessOptions).mockRejectedValueOnce(new TypeError("offline"));
    renderScreen();
    const notes = await section();
    expect(await within(notes).findByRole("alert")).toHaveTextContent("Couldn't fetch the illness note form. Please try again.");
    expect(within(notes).getByRole("button", { name: "Add an illness note" })).toBeDisabled();
    await user.click(within(notes).getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(within(notes).getByRole("button", { name: "Add an illness note" })).toBeEnabled());
  });

  it("redirects to /login on a 401 instead of showing an error", async () => {
    vi.mocked(listIllnessNotes).mockRejectedValueOnce(new ApiError({ status: 401, code: "not_authenticated", message: "Please log in." }));
    renderScreen();
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Frecovery"));
    expect(within(await section()).queryByRole("alert")).toBeNull();
  });
});
