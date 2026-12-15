import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { BodyAreasResponse } from "@/lib/phase3/types";
import { runAxe } from "@/test/axe";
import { BODY_AREAS_FIXTURE, SAFETY_NOTES_FIXTURE } from "@/test/phase3Fixtures";
import { BANNED_WORDING } from "@/test/wording";
import {
  AREA_LABEL,
  AREA_PLACEHOLDER,
  FLAGS_HINT,
  FLAGS_LEGEND,
  LOG_IT_LABEL,
  PARTICIPATION_LABEL,
  SEVERITY_LABEL,
  SIDE_LABEL,
  SORENESS_INCOMPLETE_MESSAGE,
  SORENESS_KIND_HINT,
  SORENESS_KIND_LABEL,
  SORENESS_SHEET_TITLE,
  SorenessSheet,
} from "./SorenessSheet";

const HEAD_NOTE = SAFETY_NOTES_FIXTURE.items.find((item) => item.shown_when === "area_head")!;
const STANDING_NOTE = SAFETY_NOTES_FIXTURE.items.find((item) => item.shown_when === "always")!;
const TODAY = "2026-10-10";

type SheetProps = Parameters<typeof SorenessSheet>[0];

function renderSheet(props: Partial<SheetProps> = {}) {
  const onSubmit = vi.fn();
  const onClose = vi.fn();
  const all: SheetProps = {
    options: BODY_AREAS_FIXTURE,
    safetyNotes: SAFETY_NOTES_FIXTURE.items,
    defaultDate: TODAY,
    maxDate: TODAY,
    saving: false,
    error: null,
    onClose,
    onSubmit,
    ...props,
  };
  const utils = render(<SorenessSheet {...all} />);
  return { ...utils, onSubmit, onClose, props: all, dialog: screen.getByRole("dialog", { name: SORENESS_SHEET_TITLE }) };
}

function group(name: string) {
  return screen.getByRole("radiogroup", { name });
}

function areaSelect() {
  return screen.getByRole("combobox", { name: AREA_LABEL });
}

describe("SorenessSheet", () => {
  it("offers the 18 body areas with the API's names, and the rest of the form, accessibly", async () => {
    const { container, dialog } = renderSheet();
    expect(AREA_LABEL).toBe("Where?");
    const select = areaSelect();
    expect(select).toHaveAttribute("id", "soreness-area");
    const offered = within(select).getAllByRole("option");
    // The placeholder, then the areas in the API's order.
    expect(offered[0]).toHaveTextContent(AREA_PLACEHOLDER);
    expect(offered[0]).toHaveValue("");
    expect(select).toHaveValue("");
    expect(offered.slice(1).map((option) => [(option as HTMLOptionElement).value, option.textContent])).toEqual(BODY_AREAS_FIXTURE.areas.map((area) => [area.id, area.name]));
    expect(offered.slice(1)).toHaveLength(18);
    expect(offered.slice(1).map((option) => option.textContent)).toEqual([
      "Head",
      "Neck",
      "Shoulder",
      "Upper arm",
      "Elbow",
      "Forearm",
      "Wrist",
      "Hand and fingers",
      "Chest",
      "Upper and middle back",
      "Lower back",
      "Abdomen",
      "Hip and groin",
      "Thigh",
      "Knee",
      "Lower leg",
      "Ankle",
      "Foot and toes",
    ]);

    expect(within(group("Which side?")).getAllByRole("radio").map((radio) => radio.textContent)).toEqual(["Left", "Right", "Both sides", "Centre"]);
    expect(within(group("What is it?")).getAllByRole("radio").map((radio) => radio.textContent)).toEqual(["Soreness", "Pain"]);
    expect(group("What is it?")).toHaveAccessibleDescription(SORENESS_KIND_HINT);
    expect(SORENESS_KIND_HINT).toBe("Choose Pain for anything sharp, unusual, or that isn't easing.");
    const severity = group("How much?");
    expect(within(severity).getAllByRole("radio").map((radio) => radio.textContent)).toEqual(["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]);
    expect(severity).toHaveAccessibleDescription("0 = none · 10 = worst imaginable");
    expect(within(group("Did it change your training?")).getAllByRole("radio").map((radio) => radio.textContent)).toEqual([
      "No",
      "Trained fully but felt it",
      "Did less or changed it",
      "Could not train",
    ]);
    const ticks = screen.getByRole("group", { name: "Anything else?" });
    expect(ticks).toHaveAccessibleDescription(FLAGS_HINT);
    expect(within(ticks).getAllByRole("checkbox").map((box) => box.closest("label")?.textContent)).toEqual([
      "Woke me at night",
      "Hurts to walk on",
      "Swollen",
      "Locks, catches or gives way",
      "Numbness, tingling or weakness",
      "Started with a specific moment",
    ]);
    for (const box of within(ticks).getAllByRole("checkbox")) expect(box).not.toBeChecked();
    // Nothing is chosen for the athlete.
    for (const radio of within(dialog).getAllByRole("radio")) expect(radio).toHaveAttribute("aria-checked", "false");
    expect([SIDE_LABEL, SORENESS_KIND_LABEL, SEVERITY_LABEL, PARTICIPATION_LABEL, FLAGS_LEGEND]).toEqual(["Which side?", "What is it?", "How much?", "Did it change your training?", "Anything else?"]);

    const date = within(dialog).getByLabelText("Date");
    expect(date).toHaveValue(TODAY);
    expect(date).toHaveAttribute("max", TODAY);
    expect(within(dialog).getByLabelText(/^Note/)).toHaveAttribute("maxlength", "500");
    expect(dialog).toHaveTextContent("Private unless you share it.");
    // 44px targets on every chip and tick row.
    for (const radio of within(dialog).getAllByRole("radio")) expect(radio.className).toContain("min-h-11");
    for (const box of within(ticks).getAllByRole("checkbox")) expect(box.closest("label")?.className).toContain("min-h-11");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("takes every option label from the options it is given", () => {
    const relabel = <T extends { label: string }>(items: T[]) => items.map((item) => ({ ...item, label: `${item.label} (API)` }));
    const options: BodyAreasResponse = {
      ...BODY_AREAS_FIXTURE,
      areas: [
        { id: "knee", name: "Knee joint (API)" },
        { id: "new_area", name: "An area added later (API)" },
      ],
      sides: relabel(BODY_AREAS_FIXTURE.sides).slice(0, 2),
      participation: relabel(BODY_AREAS_FIXTURE.participation),
      flags: relabel(BODY_AREAS_FIXTURE.flags).slice(0, 3),
    };
    const { onSubmit } = renderSheet({ options });
    expect(within(areaSelect()).getAllByRole("option").map((option) => option.textContent)).toEqual([AREA_PLACEHOLDER, "Knee joint (API)", "An area added later (API)"]);
    expect(within(group("Which side?")).getAllByRole("radio").map((radio) => radio.textContent)).toEqual(["Left (API)", "Right (API)"]);
    expect(within(group("Did it change your training?")).getAllByRole("radio").map((radio) => radio.textContent)).toEqual([
      "No (API)",
      "Trained fully but felt it (API)",
      "Did less or changed it (API)",
      "Could not train (API)",
    ]);
    expect(screen.getAllByRole("checkbox").map((box) => box.closest("label")?.textContent)).toEqual(["Woke me at night (API)", "Hurts to walk on (API)", "Swollen (API)"]);

    // The ids sent are the API's ids, whatever the labels say.
    fireEvent.change(areaSelect(), { target: { value: "new_area" } });
    fireEvent.click(screen.getByRole("radio", { name: "Right (API)" }));
    fireEvent.click(screen.getByRole("radio", { name: "Soreness" }));
    fireEvent.click(within(group("How much?")).getByRole("radio", { name: "1" }));
    fireEvent.click(screen.getByRole("radio", { name: "Trained fully but felt it (API)" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Swollen (API)" }));
    fireEvent.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    expect(onSubmit).toHaveBeenCalledWith({ date: TODAY, area: "new_area", side: "right", severity: 1, kind: "soreness", participation: "full_with_symptoms", flags: ["swelling"], note: null });
  });

  it("submits the area, side, kind, number, training answer, ticks, date and trimmed note, and no region id", async () => {
    const user = userEvent.setup();
    const { onSubmit, dialog } = renderSheet();
    await user.selectOptions(areaSelect(), "Knee");
    await user.click(within(group("Which side?")).getByRole("radio", { name: "Left" }));
    await user.click(screen.getByRole("radio", { name: "Pain" }));
    await user.click(within(group("How much?")).getByRole("radio", { name: "7" }));
    await user.click(screen.getByRole("radio", { name: "Did less or changed it" }));
    await user.click(screen.getByRole("checkbox", { name: "Woke me at night" }));
    await user.click(screen.getByRole("checkbox", { name: "Swollen" }));
    await user.click(screen.getByRole("checkbox", { name: "Started with a specific moment" }));
    fireEvent.change(within(dialog).getByLabelText("Date"), { target: { value: "2026-10-08" } });
    await user.type(within(dialog).getByLabelText(/^Note/), "  Front of the knee  ");
    expect(screen.getByRole("radio", { name: "Left" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("radio", { name: "Pain" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("checkbox", { name: "Swollen" })).toBeChecked();
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    const body = onSubmit.mock.calls[0]![0];
    expect(body).toEqual({
      date: "2026-10-08",
      area: "knee",
      side: "left",
      severity: 7,
      kind: "pain",
      participation: "reduced",
      flags: ["night_pain", "swelling", "sudden_onset"],
      note: "Front of the knee",
    });
    expect(Object.keys(body).sort()).toEqual(["area", "date", "flags", "kind", "note", "participation", "severity", "side"]);
    expect(body).not.toHaveProperty("region_id");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("sends null for what was left unanswered: side, training answer, note; no ticks is an empty list; 0 is a number", async () => {
    const user = userEvent.setup();
    const { onSubmit, dialog } = renderSheet();
    await user.selectOptions(areaSelect(), "lumbosacral");
    await user.click(screen.getByRole("radio", { name: "Soreness" }));
    await user.click(within(group("How much?")).getByRole("radio", { name: "0" }));
    await user.type(within(dialog).getByLabelText(/^Note/), "   ");
    // A tick taken back is not sent.
    await user.click(screen.getByRole("checkbox", { name: "Swollen" }));
    await user.click(screen.getByRole("checkbox", { name: "Swollen" }));
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    expect(onSubmit).toHaveBeenCalledWith({ date: TODAY, area: "lumbosacral", side: null, severity: 0, kind: "soreness", participation: null, flags: [], note: null });

    // Ticked out of order, taken back and ticked again: each tick is sent once.
    await user.click(screen.getByRole("checkbox", { name: "Started with a specific moment" }));
    await user.click(screen.getByRole("checkbox", { name: "Woke me at night" }));
    await user.click(screen.getByRole("checkbox", { name: "Woke me at night" }));
    await user.click(screen.getByRole("checkbox", { name: "Woke me at night" }));
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    const flags: string[] = onSubmit.mock.calls[1]![0].flags;
    expect([...flags].sort()).toEqual(["night_pain", "sudden_onset"]);
  });

  it("opens on a given area", () => {
    renderSheet({ defaultArea: "ankle" });
    expect(areaSelect()).toHaveValue("ankle");
    expect(areaSelect()).toHaveDisplayValue("Ankle");
  });

  it("on an incomplete form says what is missing and moves focus to the first missing answer", async () => {
    const user = userEvent.setup();
    const { onSubmit } = renderSheet();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(SORENESS_INCOMPLETE_MESSAGE).toBe("Choose a body area, soreness or pain, and a number to log it.");

    // Nothing chosen: the area list.
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    expect(screen.getByRole("alert")).toHaveTextContent(SORENESS_INCOMPLETE_MESSAGE);
    expect(areaSelect()).toHaveFocus();
    // Choosing an area takes the message away until the next attempt.
    await user.selectOptions(areaSelect(), "Knee");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    // Area only: the kind.
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    expect(screen.getByRole("alert")).toHaveTextContent(SORENESS_INCOMPLETE_MESSAGE);
    expect(screen.getByRole("radio", { name: "Soreness" })).toHaveFocus();

    // Area and kind: the number.
    await user.click(screen.getByRole("radio", { name: "Pain" }));
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    expect(screen.getByRole("alert")).toHaveTextContent(SORENESS_INCOMPLETE_MESSAGE);
    expect(within(group("How much?")).getByRole("radio", { name: "0" })).toHaveFocus();
    expect(onSubmit).not.toHaveBeenCalled();

    // A number without a kind is still incomplete: side, training answer and ticks do not stand in for it.
    await user.click(within(group("How much?")).getByRole("radio", { name: "4" }));
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("does not accept a side, a training answer and ticks in place of the three required answers", async () => {
    const user = userEvent.setup();
    const { onSubmit } = renderSheet();
    await user.click(screen.getByRole("radio", { name: "Left" }));
    await user.click(screen.getByRole("radio", { name: "Could not train" }));
    await user.click(screen.getByRole("checkbox", { name: "Swollen" }));
    await user.click(within(group("How much?")).getByRole("radio", { name: "9" }));
    await user.selectOptions(areaSelect(), "Knee");
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(SORENESS_INCOMPLETE_MESSAGE);
    expect(screen.getByRole("radio", { name: "Soreness" })).toHaveFocus();
  });

  it("shows the API's head note, verbatim, as soon as the head is chosen, and for no other area", async () => {
    const user = userEvent.setup();
    const { container } = renderSheet();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.queryByTestId("safety-note-head_knock")).not.toBeInTheDocument();

    await user.selectOptions(areaSelect(), "Head");
    const note = screen.getByRole("note", { name: HEAD_NOTE.title });
    expect(note).toHaveAttribute("data-testid", "safety-note-head_knock");
    expect(within(note).getByTestId("safety-note-text").textContent).toBe(HEAD_NOTE.text);
    expect(note.textContent).toBe(`${HEAD_NOTE.title}${HEAD_NOTE.text}`);
    // Shown at once, in the open, right under the area list: not behind a disclosure.
    expect(note.closest("details")).toBeNull();
    expect(areaSelect().compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(note.compareDocumentPosition(group("Which side?")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(await runAxe(container)).toHaveNoViolations();

    // Every other area: no head note.
    for (const area of BODY_AREAS_FIXTURE.areas.filter((item) => item.id !== "head")) {
      await user.selectOptions(areaSelect(), area.id);
      expect(screen.queryByRole("note")).not.toBeInTheDocument();
    }
    await user.selectOptions(areaSelect(), "");
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    await user.selectOptions(areaSelect(), "head");
    expect(screen.getByRole("note", { name: HEAD_NOTE.title })).toBeInTheDocument();
  });

  it("shows the head note at once when opened on the head, and renders whatever text the API sends", () => {
    const changed = { ...HEAD_NOTE, title: "A changed title", text: "A changed text from the server." };
    const { unmount } = renderSheet({ defaultArea: "head", safetyNotes: [changed, STANDING_NOTE] });
    expect(within(screen.getByRole("note", { name: "A changed title" })).getByTestId("safety-note-text").textContent).toBe("A changed text from the server.");
    unmount();
    // Without the notes (the fetch failed) the form still works and writes no note of its own.
    renderSheet({ defaultArea: "head", safetyNotes: [] });
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.queryByText(/knock to the head/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: LOG_IT_LABEL })).toBeInTheDocument();
  });

  it("keeps the standing note reachable as a disclosure with the API's title and verbatim text", async () => {
    const user = userEvent.setup();
    const { dialog } = renderSheet();
    const details = within(dialog).getByTestId("safety-note-exertion_symptoms");
    expect(details.tagName).toBe("DETAILS");
    expect(details).not.toHaveAttribute("open");
    const summary = details.querySelector("summary")!;
    expect(summary.textContent).toBe(STANDING_NOTE.title);
    expect(within(details).getByTestId("safety-note-text").textContent).toBe(STANDING_NOTE.text);
    // At the foot of the sheet, after the submit button.
    expect(screen.getByRole("button", { name: LOG_IT_LABEL }).compareDocumentPosition(details) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await user.click(summary);
    expect(details).toHaveAttribute("open");
    // The head note is not in the disclosure and is not shown without the head area.
    expect(within(dialog).queryByTestId("safety-note-head_knock")).not.toBeInTheDocument();
    // In the sheet's tab order (its focus trap only knows elements with a `tabindex` besides the form controls).
    expect(summary).toHaveAttribute("tabindex", "0");
  });

  it("while the options are fetched shows a spinner and no form; the standing note stays reachable", () => {
    const { dialog, onSubmit } = renderSheet({ options: null });
    expect(within(dialog).getByRole("status", { name: "Fetching the body areas" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: LOG_IT_LABEL })).not.toBeInTheDocument();
    expect(within(dialog).getByTestId("safety-note-exertion_symptoms")).toBeInTheDocument();
    expect(dialog).toHaveTextContent("Private unless you share it.");
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("when the options cannot be fetched says so with a retry, and shows the form once they arrive", async () => {
    const user = userEvent.setup();
    const onRetryOptions = vi.fn();
    const message = "Couldn't fetch the list of body areas. Please try again.";
    const { dialog, rerender, props, container } = renderSheet({ options: null, optionsError: message, onRetryOptions });
    expect(within(dialog).getByRole("alert")).toHaveTextContent(message);
    expect(within(dialog).queryByRole("status")).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: LOG_IT_LABEL })).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(within(dialog).getByRole("button", { name: "Try again" }));
    expect(onRetryOptions).toHaveBeenCalledTimes(1);

    rerender(<SorenessSheet {...props} options={BODY_AREAS_FIXTURE} optionsError={null} />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(within(areaSelect()).getAllByRole("option")).toHaveLength(19);
    expect(screen.getByRole("button", { name: LOG_IT_LABEL })).toBeInTheDocument();
  });

  it("offers no retry button without a retry handler", () => {
    renderSheet({ options: null, optionsError: "Couldn't fetch the list of body areas. Please try again." });
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("works from the keyboard: one tab stop per radio group, arrows choose, Space ticks, Enter logs", async () => {
    const user = userEvent.setup();
    const { onSubmit, dialog } = renderSheet();
    const select = areaSelect();
    select.focus();
    await user.selectOptions(select, "Knee");
    select.focus();

    // Each radio group is a single tab stop (roving tabindex), the first option while nothing is chosen.
    for (const name of ["Which side?", "What is it?", "How much?", "Did it change your training?"]) {
      expect(within(group(name)).getAllByRole("radio").filter((radio) => radio.tabIndex === 0)).toHaveLength(1);
    }
    await user.tab();
    expect(screen.getByRole("radio", { name: "Left" })).toHaveFocus();
    // Focus alone chooses nothing.
    expect(screen.getByRole("radio", { name: "Left" })).toHaveAttribute("aria-checked", "false");
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("radio", { name: "Right" })).toHaveFocus();
    expect(screen.getByRole("radio", { name: "Right" })).toHaveAttribute("aria-checked", "true");
    await user.keyboard("{ArrowLeft}{ArrowLeft}");
    // Arrows wrap round the sides.
    expect(screen.getByRole("radio", { name: "Centre" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("radio", { name: "Centre" })).toHaveFocus();

    await user.tab();
    expect(screen.getByRole("radio", { name: "Soreness" })).toHaveFocus();
    await user.keyboard(" ");
    expect(screen.getByRole("radio", { name: "Soreness" })).toHaveAttribute("aria-checked", "true");
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("radio", { name: "Pain" })).toHaveAttribute("aria-checked", "true");

    await user.tab();
    const severity = group("How much?");
    expect(within(severity).getByRole("radio", { name: "0" })).toHaveFocus();
    await user.keyboard("{End}");
    expect(within(severity).getByRole("radio", { name: "10" })).toHaveAttribute("aria-checked", "true");
    await user.keyboard("{ArrowLeft}{ArrowLeft}");
    expect(within(severity).getByRole("radio", { name: "8" })).toHaveAttribute("aria-checked", "true");
    expect(within(severity).getByRole("radio", { name: "8" })).toHaveFocus();
    await user.keyboard("{Home}{ArrowLeft}");
    // The scale stops at its ends.
    expect(within(severity).getByRole("radio", { name: "0" })).toHaveAttribute("aria-checked", "true");
    await user.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}");

    await user.tab();
    expect(screen.getByRole("radio", { name: "No" })).toHaveFocus();
    await user.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}");
    expect(screen.getByRole("radio", { name: "Could not train" })).toHaveAttribute("aria-checked", "true");

    // The ticks are native checkboxes: each its own tab stop, Space toggles.
    await user.tab();
    expect(screen.getByRole("checkbox", { name: "Woke me at night" })).toHaveFocus();
    await user.keyboard(" ");
    expect(screen.getByRole("checkbox", { name: "Woke me at night" })).toBeChecked();
    await user.tab();
    await user.tab();
    expect(screen.getByRole("checkbox", { name: "Swollen" })).toHaveFocus();
    await user.keyboard(" ");
    await user.keyboard(" ");
    expect(screen.getByRole("checkbox", { name: "Swollen" })).not.toBeChecked();
    await user.tab();
    await user.tab();
    await user.tab();
    await user.tab();
    expect(within(dialog).getByLabelText("Date")).toHaveFocus();
    await user.tab();
    expect(within(dialog).getByLabelText(/^Note/)).toHaveFocus();
    await user.keyboard("By keyboard");
    await user.tab();
    expect(screen.getByRole("button", { name: LOG_IT_LABEL })).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith({ date: TODAY, area: "knee", side: "centre", severity: 3, kind: "pain", participation: "could_not_train", flags: ["night_pain"], note: "By keyboard" });
    // After the button comes the standing note's disclosure: the sheet's focus trap does not wrap past it.
    await user.tab();
    const summary = within(dialog).getByTestId("safety-note-exertion_symptoms").querySelector("summary")!;
    expect(summary).toHaveFocus();
    // (Enter and Space open a focused summary in a browser; jsdom does not emulate that.)
    // It is the last stop: Tab wraps to the close button, and Shift+Tab comes back to it.
    await user.tab();
    expect(within(dialog).getByRole("button", { name: "Close" })).toHaveFocus();
    await user.tab({ shift: true });
    expect(summary).toHaveFocus();
  });

  it("closes on Escape and on the close button", async () => {
    const user = userEvent.setup();
    const { onClose, dialog } = renderSheet();
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("while saving disables every field, and shows a save error inside the sheet", () => {
    const { dialog, rerender, props } = renderSheet({ saving: true, defaultArea: "knee" });
    expect(areaSelect()).toBeDisabled();
    for (const radio of within(dialog).getAllByRole("radio")) expect(radio).toBeDisabled();
    for (const box of within(dialog).getAllByRole("checkbox")) expect(box).toBeDisabled();
    expect(within(dialog).getByLabelText("Date")).toBeDisabled();
    expect(within(dialog).getByLabelText(/^Note/)).toBeDisabled();
    rerender(<SorenessSheet {...props} defaultArea="knee" saving={false} error="Couldn't save that entry. Please try again." />);
    expect(within(dialog).getByRole("alert")).toHaveTextContent("Couldn't save that entry. Please try again.");
    expect(areaSelect()).not.toBeDisabled();
  });

  it("uses no alarm wording anywhere, with both of the API's notes on screen", async () => {
    const user = userEvent.setup();
    const { dialog } = renderSheet({ defaultArea: "head" });
    await user.click(within(dialog).getByTestId("safety-note-exertion_symptoms").querySelector("summary")!);
    await user.click(screen.getByRole("button", { name: LOG_IT_LABEL }));
    expect(dialog).toHaveTextContent(HEAD_NOTE.text);
    expect(dialog).toHaveTextContent(STANDING_NOTE.text);
    expect(dialog).toHaveTextContent(SORENESS_INCOMPLETE_MESSAGE);
    // The whole sheet, the server's two notes included, passes the client's wording rule unchanged.
    expect(dialog.textContent).not.toMatch(BANNED_WORDING);
    // The sheet's own words, without the server's notes: nothing tells the athlete what to do.
    const own = dialog.textContent.replace(HEAD_NOTE.text, "").replace(STANDING_NOTE.text, "");
    expect(own).not.toMatch(/\b(see a doctor|urgent|medical|stop)\b/i);
  });
});
