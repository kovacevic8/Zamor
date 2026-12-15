/**
 * Body screen, pain log (docs/DESIGN.md 16.20): "Log soreness or pain" opens the sheet directly
 * and an area is chosen from the API's list of 18; nothing is tapped on the muscle figure and
 * nothing about pain is drawn on it. The API's guidance is rendered verbatim with its reasons
 * in a status box after the save and stays under "Soreness and pain" per body area and side;
 * recent entries list with delete.
 */
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EXPOSURE_HEADING } from "@/lib/load/method";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { GUIDANCE_MESSAGE_FIXTURE, SAFETY_NOTES_FIXTURE } from "@/test/phase3Fixtures";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { createSoreness, deleteSoreness, getSafetyInfo, getSoreness, getSorenessAreas } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { LOG_SORENESS_LABEL } from "@/components/soreness/SorenessLogControl";
import { AREA_LABEL, LOG_IT_LABEL, SORENESS_INCOMPLETE_MESSAGE, SORENESS_KIND_HINT, SORENESS_SHEET_TITLE } from "@/components/soreness/SorenessSheet";
import * as bodyScreen from "./BodyScreen";
import { BodyScreen, SORENESS_RECENT_LABEL } from "./BodyScreen";

const create = vi.mocked(createSoreness);
const remove = vi.mocked(deleteSoreness);

async function renderBody() {
  setSearch("start=2026-10-05");
  const utils = render(
    <main>
      <BodyScreen />
    </main>,
  );
  await screen.findByRole("heading", { name: EXPOSURE_HEADING });
  await screen.findByRole("list", { name: SORENESS_RECENT_LABEL });
  return utils;
}

/** Opens the sheet with the one button and waits for the API's list of areas. */
async function openSheet(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: LOG_SORENESS_LABEL }));
  const dialog = screen.getByRole("dialog", { name: SORENESS_SHEET_TITLE });
  await within(dialog).findByRole("combobox", { name: AREA_LABEL });
  return dialog;
}

type Answers = { area: string; side?: string; kind: "Soreness" | "Pain"; severity: number; training?: string; ticks?: string[]; date?: string; note?: string };

async function fillAndLog(user: ReturnType<typeof userEvent.setup>, dialog: HTMLElement, answers: Answers) {
  await user.selectOptions(within(dialog).getByRole("combobox", { name: AREA_LABEL }), answers.area);
  if (answers.side) await user.click(within(within(dialog).getByRole("radiogroup", { name: "Which side?" })).getByRole("radio", { name: answers.side }));
  await user.click(within(dialog).getByRole("radio", { name: answers.kind }));
  await user.click(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: String(answers.severity) }));
  if (answers.training) await user.click(within(dialog).getByRole("radio", { name: answers.training }));
  for (const tick of answers.ticks ?? []) await user.click(within(dialog).getByRole("checkbox", { name: tick }));
  if (answers.date) fireEvent.change(within(dialog).getByLabelText("Date"), { target: { value: answers.date } });
  if (answers.note) await user.type(within(dialog).getByLabelText(/^Note/), answers.note);
  await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
}

function section() {
  return screen.getByRole("region", { name: "Soreness and pain" });
}

function entryRows() {
  return within(screen.getByRole("list", { name: SORENESS_RECENT_LABEL })).getAllByRole("listitem");
}

function reasonsOf(box: HTMLElement) {
  return within(within(box).getByTestId("guidance-reasons")).getAllByRole("listitem").map((item) => item.textContent);
}

describe("BodyScreen soreness and pain log", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/body");
    resetFixtureState();
    window.localStorage.clear();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 10, 12, 0, 0));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("draws nothing about pain on the muscle figure, and lists the last 14 days of entries by body area", async () => {
    await renderBody();
    // Shoulder and knee have guidance to show, yet no region carries a marker, in a picture or in a name.
    expect(within(section()).getAllByTestId("guidance-box")).toHaveLength(2);
    expect(document.querySelector('[data-testid^="region-marker-"]')).toBeNull();
    const regionButtons = screen.getAllByRole("button", { name: /^[A-Z][^:]*: / });
    expect(regionButtons.length).toBeGreaterThanOrEqual(21);
    for (const button of regionButtons) expect(button).not.toHaveAccessibleName(/see note|note below|pain|sore/i);
    expect(screen.getByRole("button", { name: /^Shoulder: / })).toBeInTheDocument();
    // The marker's wording is gone from the module too.
    expect(bodyScreen).not.toHaveProperty("GUIDANCE_MARKER");
    expect(screen.getByTestId("muscle-caption")).not.toHaveTextContent(/pain|sore/i);

    const rows = entryRows();
    expect(rows).toHaveLength(7);
    // Seeded rows were logged against a load region: they show under the body area it maps to.
    expect(rows[0]).toHaveTextContent("Sat 10 Oct · Thigh");
    expect(rows[0]).toHaveTextContent("Soreness · 5 of 10");
    expect(rows[0]).toHaveAttribute("data-area-id", "thigh");
    expect(rows[1]).toHaveTextContent("Fri 9 Oct · Shoulder");
    expect(rows[1]).toHaveTextContent("Pain · 8 of 10 · During serves");
    // Nothing on the page names a condition or an alarm (the API's guidance included).
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("opens the sheet from the button alone: the figure's region buttons never open it", async () => {
    const user = userEvent.setup();
    await renderBody();
    // A region button opens that region's detail, as it always did.
    await user.click(screen.getByRole("button", { name: /^Hamstrings:/ }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(router.push).toHaveBeenCalledWith("/body?start=2026-10-05&region=hamstrings");
    await user.click(screen.getByRole("button", { name: "Back to all regions" }));
    await screen.findByRole("list", { name: SORENESS_RECENT_LABEL });

    // The button opens the sheet at once: no "tap a region" step, no area chosen for the athlete.
    await user.click(screen.getByRole("button", { name: LOG_SORENESS_LABEL }));
    const dialog = screen.getByRole("dialog", { name: SORENESS_SHEET_TITLE });
    const select = await within(dialog).findByRole("combobox", { name: AREA_LABEL });
    expect(select).toHaveValue("");
    expect(within(select).getAllByRole("option")).toHaveLength(19);
    expect(screen.queryByText(/tap/i)).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    // After the sheet was opened and closed there is no log mode left behind either.
    vi.mocked(router.push).mockClear();
    for (const name of [/^Quadriceps:/, /^Knee[^:]*:/, /^Shoulder:/]) {
      await user.click(screen.getByRole("button", { name }));
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Back to all regions" }));
      await screen.findByRole("list", { name: SORENESS_RECENT_LABEL });
    }
    expect(router.push).toHaveBeenCalledWith("/body?start=2026-10-05&region=quadriceps");
    expect(create).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: LOG_SORENESS_LABEL })).toBeInTheDocument();
  }, 15_000);

  it("logs pain rated 8 through the sheet and shows the API's guidance and reason verbatim as a status", async () => {
    const user = userEvent.setup();
    const { container } = await renderBody();
    const dialog = await openSheet(user);
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(within(dialog).getByText(SORENESS_INCOMPLETE_MESSAGE)).toBeInTheDocument();
    expect(create).not.toHaveBeenCalled();

    const severity = within(dialog).getByRole("radiogroup", { name: "How much?" });
    expect(within(severity).getAllByRole("radio")).toHaveLength(11);
    expect(severity).toHaveAccessibleDescription("0 = none · 10 = worst imaginable");
    expect(within(dialog).getByLabelText("Date")).toHaveValue("2026-10-10");
    expect(within(dialog).getByLabelText("Date")).toHaveAttribute("max", "2026-10-10");
    await fillAndLog(user, dialog, { area: "Thigh", side: "Left", kind: "Pain", severity: 8 });

    expect(create).toHaveBeenCalledWith({ date: "2026-10-10", area: "thigh", side: "left", severity: 8, kind: "pain", participation: null, flags: [], note: null });
    const box = await within(screen.getByTestId("soreness-log-control")).findByTestId("guidance-box");
    expect(box).toHaveAttribute("role", "status");
    expect(within(box).getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
    expect(within(box).getByTestId("guidance-reasons")).toHaveTextContent("Shown because:");
    expect(reasonsOf(box)).toEqual(["You rated it 7 or more."]);
    expect(box.className).toContain("bg-primary-soft");
    // The confirmation names the area and the side.
    expect(screen.getByTestId("soreness-logged").textContent).toBe("Logged pain 8 of 10 for Thigh, left.");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await vi.waitFor(() => expect(entryRows()).toHaveLength(8));
    expect(entryRows()[0]).toHaveTextContent("Sat 10 Oct · Thigh, left");
    // "Soreness and pain" keeps the guidance for the area and side once the notice is gone;
    // the seeded thigh rows (no side) are another row of the API's and show nothing.
    await vi.waitFor(() => expect(within(section()).getAllByTestId("guidance-box")).toHaveLength(3));
    const titles = within(section()).getAllByTestId("guidance-box").map((item) => item.querySelector("p")?.textContent);
    expect(titles).toEqual(["Shoulder", "Thigh, left", "Knee"]);
    // Still nothing on the figure.
    expect(document.querySelector('[data-testid^="region-marker-"]')).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  }, 15_000);

  it("explains pain on several days with the API's sentence; soreness alone shows nothing, a tick does", async () => {
    const user = userEvent.setup();
    await renderBody();
    // The knee has pain on 6, 7 and 8 Oct (no side); today's entry, rated 2, is a fourth day.
    let dialog = await openSheet(user);
    await fillAndLog(user, dialog, { area: "Knee", kind: "Pain", severity: 2 });
    const box = await within(screen.getByTestId("soreness-log-control")).findByTestId("guidance-box");
    expect(within(box).getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
    expect(reasonsOf(box)).toEqual(["Logged on 3 or more days this week."]);
    expect(box.querySelector("p")?.textContent).toBe("Knee");

    // Soreness, however high, with nothing ticked: no guidance.
    dialog = await openSheet(user);
    await fillAndLog(user, dialog, { area: "Lower leg", side: "Both sides", kind: "Soreness", severity: 9, note: "After hills" });
    expect(create).toHaveBeenLastCalledWith({ date: "2026-10-10", area: "lower_leg", side: "both", severity: 9, kind: "soreness", participation: null, flags: [], note: "After hills" });
    await screen.findByText("Logged soreness 9 of 10 for Lower leg, both sides.");
    expect(within(screen.getByTestId("soreness-log-control")).queryByTestId("guidance-box")).not.toBeInTheDocument();
    await vi.waitFor(() => expect(entryRows()).toHaveLength(9));
    expect(within(section()).getAllByTestId("guidance-box").map((item) => item.querySelector("p")?.textContent)).toEqual(["Shoulder", "Knee"]);

    // A tick and "could not train" are the athlete's own statements: each is repeated as a reason.
    dialog = await openSheet(user);
    await fillAndLog(user, dialog, { area: "Ankle", side: "Right", kind: "Soreness", severity: 3, training: "Could not train", ticks: ["Swollen"] });
    expect(create).toHaveBeenLastCalledWith({ date: "2026-10-10", area: "ankle", side: "right", severity: 3, kind: "soreness", participation: "could_not_train", flags: ["swelling"], note: null });
    await screen.findByText("Logged soreness 3 of 10 for Ankle, right.");
    const ankle = await within(screen.getByTestId("soreness-log-control")).findByTestId("guidance-box");
    expect(reasonsOf(ankle)).toEqual(["You said it stopped or changed your training.", "You ticked: swollen."]);
    // The list repeats the answers in the API's labels.
    await vi.waitFor(() => expect(entryRows()).toHaveLength(10));
    const row = entryRows().find((item) => item.getAttribute("data-area-id") === "ankle")!;
    expect(row).toHaveTextContent("Sat 10 Oct · Ankle, right");
    expect(row).toHaveTextContent("Soreness · 3 of 10 · Changed training: Could not train · Swollen");
  }, 15_000);

  it("keeps left and right apart: pain on the left knee does not add to the knee entries without a side", async () => {
    const user = userEvent.setup();
    await renderBody();
    const dialog = await openSheet(user);
    await fillAndLog(user, dialog, { area: "Knee", side: "Left", kind: "Pain", severity: 2 });
    await screen.findByText("Logged pain 2 of 10 for Knee, left.");
    expect(within(screen.getByTestId("soreness-log-control")).queryByTestId("guidance-box")).not.toBeInTheDocument();
    await vi.waitFor(() => expect(entryRows()).toHaveLength(8));
    expect(within(section()).getAllByTestId("guidance-box").map((item) => item.querySelector("p")?.textContent)).toEqual(["Shoulder", "Knee"]);
  });

  it("shows the guidance as of today after a back-filled save, even when the entry's own date had none", async () => {
    const user = userEvent.setup();
    await renderBody();
    const dialog = await openSheet(user);
    await fillAndLog(user, dialog, { area: "Knee", kind: "Pain", severity: 2, date: "2026-10-05" });

    expect(create).toHaveBeenCalledWith({ date: "2026-10-05", area: "knee", side: null, severity: 2, kind: "pain", participation: null, flags: [], note: null });
    const response = await create.mock.results[0]!.value;
    // As of 5 Oct the knee had one pain day; as of today (10 Oct) the week has three.
    expect(response.guidance.show).toBe(false);
    expect(response.guidance_today).toEqual({
      show: true,
      reasons: ["several_days"],
      reason_details: [{ code: "several_days", text: "Logged on 3 or more days this week." }],
      message: GUIDANCE_MESSAGE_FIXTURE,
    });
    const box = await within(screen.getByTestId("soreness-log-control")).findByTestId("guidance-box");
    expect(box).toHaveAttribute("role", "status");
    expect(within(box).getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
    expect(reasonsOf(box)).toEqual(["Logged on 3 or more days this week."]);
    expect(screen.getByTestId("soreness-logged").textContent).toBe("Logged pain 2 of 10 for Knee.");
  });

  it("keeps the API's guidance under Soreness and pain for each area where it shows, with its reasons, without a save", async () => {
    const { container } = await renderBody();
    expect(within(screen.getByTestId("soreness-log-control")).queryByTestId("guidance-box")).not.toBeInTheDocument();
    const boxes = within(within(section()).getByTestId("soreness-guidance")).getAllByTestId("guidance-box");
    // In the API's order (the areas' display order); the thigh and lower-leg rows show nothing.
    expect(boxes).toHaveLength(2);
    expect(boxes[0]!.querySelector("p")?.textContent).toBe("Shoulder");
    expect(reasonsOf(boxes[0]!)).toEqual(["You rated it 7 or more."]);
    expect(boxes[1]!.querySelector("p")?.textContent).toBe("Knee");
    expect(reasonsOf(boxes[1]!)).toEqual(["Logged on 3 or more days this week."]);
    for (const box of boxes) {
      expect(within(box).getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
      // Persistent content, not a live region: no second announcement after a save.
      expect(box).not.toHaveAttribute("role");
    }
    // The guidance sits above the entries, inside the section, and nowhere else on the page.
    expect(screen.getAllByTestId("guidance-box")).toHaveLength(2);
    expect(within(section()).getByTestId("soreness-guidance").compareDocumentPosition(screen.getByRole("list", { name: SORENESS_RECENT_LABEL })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows no guidance inside a region's detail: the muscle estimate and the pain log are never mixed", async () => {
    setSearch("start=2026-10-05&region=shoulder");
    render(
      <main>
        <BodyScreen />
      </main>,
    );
    await screen.findByRole("button", { name: "Back to all regions" });
    // The shoulder has guidance to show (see above), but not here.
    // Wait until the entries and their guidance have arrived, so the absence below means something.
    await vi.waitFor(() => expect(vi.mocked(getSoreness)).toHaveBeenCalled());
    const range = await vi.mocked(getSoreness).mock.results[0]!.value;
    expect(range.guidance_by_area?.find((row: { area: string }) => row.area === "shoulder")?.show).toBe(true);
    await screen.findByRole("button", { name: "Back to all regions" });
    expect(screen.queryByTestId("soreness-guidance")).not.toBeInTheDocument();
    expect(screen.queryByTestId("guidance-box")).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(screen.queryByRole("button", { name: LOG_SORENESS_LABEL })).not.toBeInTheDocument();
  });

  it("says when to choose Pain, and on an incomplete form announces the hint and focuses the first missing answer", async () => {
    const user = userEvent.setup();
    await renderBody();
    const dialog = await openSheet(user);
    const kindGroup = within(dialog).getByRole("radiogroup", { name: "What is it?" });
    expect(kindGroup).toHaveAccessibleDescription(SORENESS_KIND_HINT);
    expect(SORENESS_KIND_HINT).toBe("Choose Pain for anything sharp, unusual, or that isn't easing.");

    // Nothing chosen: the list of areas comes first.
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent(SORENESS_INCOMPLETE_MESSAGE);
    expect(within(dialog).getByRole("combobox", { name: AREA_LABEL })).toHaveFocus();

    await user.selectOptions(within(dialog).getByRole("combobox", { name: AREA_LABEL }), "Thigh");
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent(SORENESS_INCOMPLETE_MESSAGE);
    expect(within(kindGroup).getByRole("radio", { name: "Soreness" })).toHaveFocus();

    await user.click(within(kindGroup).getByRole("radio", { name: "Pain" }));
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "0" })).toHaveFocus();
    expect(create).not.toHaveBeenCalled();
  });

  it("shows the API's head note when the head is chosen, and keeps the standing note in the sheet", async () => {
    const user = userEvent.setup();
    await renderBody();
    const dialog = await openSheet(user);
    const head = SAFETY_NOTES_FIXTURE.items.find((item) => item.shown_when === "area_head")!;
    const standing = SAFETY_NOTES_FIXTURE.items.find((item) => item.shown_when === "always")!;
    expect(vi.mocked(getSafetyInfo)).toHaveBeenCalled();
    expect(within(dialog).queryByRole("note")).not.toBeInTheDocument();
    const details = await within(dialog).findByTestId("safety-note-exertion_symptoms");
    expect(details.querySelector("summary")?.textContent).toBe(standing.title);
    expect(within(details).getByTestId("safety-note-text").textContent).toBe(standing.text);

    await user.selectOptions(within(dialog).getByRole("combobox", { name: AREA_LABEL }), "Head");
    const note = within(dialog).getByRole("note", { name: head.title });
    expect(within(note).getByTestId("safety-note-text").textContent).toBe(head.text);
    await user.selectOptions(within(dialog).getByRole("combobox", { name: AREA_LABEL }), "Neck");
    expect(within(dialog).queryByRole("note")).not.toBeInTheDocument();
    // The notes are the sheet's: nothing of them is on the page behind it.
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(document.body).not.toHaveTextContent(head.text);
    expect(document.body).not.toHaveTextContent(standing.text);
  });

  it("says so in the sheet when the list of body areas cannot be fetched, and shows the form after a retry", async () => {
    const user = userEvent.setup();
    vi.mocked(getSorenessAreas).mockRejectedValueOnce(new TypeError("offline"));
    await renderBody();
    await user.click(screen.getByRole("button", { name: LOG_SORENESS_LABEL }));
    const dialog = screen.getByRole("dialog", { name: SORENESS_SHEET_TITLE });
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Couldn't fetch the list of body areas. Please try again.");
    expect(within(dialog).queryByRole("combobox")).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: LOG_IT_LABEL })).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Try again" }));
    const select = await within(dialog).findByRole("combobox", { name: AREA_LABEL });
    expect(within(select).getAllByRole("option")).toHaveLength(19);
    expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("still logs when the static notes cannot be fetched: the notes are extra, never a blocker", async () => {
    const user = userEvent.setup();
    vi.mocked(getSafetyInfo).mockRejectedValueOnce(new TypeError("offline"));
    await renderBody();
    const dialog = await openSheet(user);
    expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
    expect(within(dialog).queryByTestId("safety-note-exertion_symptoms")).not.toBeInTheDocument();
    await fillAndLog(user, dialog, { area: "Head", kind: "Soreness", severity: 1 });
    expect(create).toHaveBeenCalledWith({ date: "2026-10-10", area: "head", side: null, severity: 1, kind: "soreness", participation: null, flags: [], note: null });
    await screen.findByText("Logged soreness 1 of 10 for Head.");
  });

  it("deletes entries, and the area's guidance goes with the entry that caused it", async () => {
    const user = userEvent.setup();
    await renderBody();
    const list = screen.getByRole("list", { name: SORENESS_RECENT_LABEL });
    await user.click(within(list).getByRole("button", { name: "Delete pain for Shoulder on Fri 9 Oct" }));
    expect(remove).toHaveBeenCalledWith("c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c06");
    await vi.waitFor(() => expect(entryRows()).toHaveLength(6));
    await vi.waitFor(() => expect(within(section()).getAllByTestId("guidance-box").map((item) => item.querySelector("p")?.textContent)).toEqual(["Knee"]));
  });

  it("drops the save notice when the entry just logged is deleted", async () => {
    const user = userEvent.setup();
    await renderBody();
    const dialog = await openSheet(user);
    await fillAndLog(user, dialog, { area: "Elbow", side: "Right", kind: "Pain", severity: 9 });
    await screen.findByText("Logged pain 9 of 10 for Elbow, right.");
    await vi.waitFor(() => expect(entryRows()).toHaveLength(8));
    await user.click(screen.getByRole("button", { name: "Delete pain for Elbow, right on Sat 10 Oct" }));
    await vi.waitFor(() => expect(entryRows()).toHaveLength(7));
    expect(screen.queryByTestId("soreness-logged")).not.toBeInTheDocument();
    expect(within(screen.getByTestId("soreness-log-control")).queryByTestId("guidance-box")).not.toBeInTheDocument();
  });

  it("shows the save error inside the sheet and keeps it open", async () => {
    const user = userEvent.setup();
    create.mockRejectedValueOnce(new TypeError("offline"));
    await renderBody();
    const dialog = await openSheet(user);
    await fillAndLog(user, dialog, { area: "Thigh", kind: "Pain", severity: 3 });
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Couldn't save that entry. Please try again.");
    expect(screen.getByRole("dialog", { name: SORENESS_SHEET_TITLE })).toBeInTheDocument();
    // What was entered is still there.
    expect(within(dialog).getByRole("combobox", { name: AREA_LABEL })).toHaveValue("thigh");
    expect(screen.queryByTestId("soreness-logged")).not.toBeInTheDocument();
  });
});
