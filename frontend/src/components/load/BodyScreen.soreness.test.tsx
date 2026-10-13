/**
 * Body screen, log mode (AC3.4 UI): "Log soreness or pain" turns a tap on the map into the
 * sheet; the API's guidance is rendered verbatim in a status box after the save and stays in
 * "Soreness and pain" (and the region detail) for every region where the API says to show it;
 * regions with active guidance carry a neutral text marker; recent entries list with delete.
 */
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { GUIDANCE_MESSAGE_FIXTURE } from "@/test/phase3Fixtures";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { createSoreness, deleteSoreness } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { CANCEL_LOG_MODE_LABEL, LOG_MODE_HINT, LOG_SORENESS_LABEL } from "@/components/soreness/SorenessLogControl";
import { LOG_IT_LABEL, SORENESS_INCOMPLETE_MESSAGE, SORENESS_KIND_HINT, SORENESS_SHEET_TITLE } from "@/components/soreness/SorenessSheet";
import { BodyScreen, GUIDANCE_MARKER, SORENESS_RECENT_LABEL } from "./BodyScreen";

const create = vi.mocked(createSoreness);
const remove = vi.mocked(deleteSoreness);

async function renderBody() {
  setSearch("start=2026-10-05");
  const utils = render(
    <main>
      <BodyScreen />
    </main>,
  );
  await screen.findByRole("heading", { name: "Estimated exposure by region" });
  await screen.findByRole("list", { name: SORENESS_RECENT_LABEL });
  return utils;
}

async function openSheetFor(user: ReturnType<typeof userEvent.setup>, regionPattern: RegExp) {
  await user.click(screen.getByRole("button", { name: LOG_SORENESS_LABEL }));
  expect(screen.getByText(LOG_MODE_HINT)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: regionPattern }));
  const dialog = screen.getByRole("dialog", { name: SORENESS_SHEET_TITLE });
  expect(router.push).not.toHaveBeenCalled();
  return dialog;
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

  it("marks regions with active guidance in text and lists the last 14 days of entries", async () => {
    await renderBody();
    // The marker's words are part of the region button's name (the drawing itself is aria-hidden).
    expect(screen.getByTestId("region-marker-shoulder")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByRole("button", { name: new RegExp(`^Shoulder: .*, ${GUIDANCE_MARKER}$`) })).toBeInTheDocument();
    expect(screen.getByTestId("region-marker-knee")).toBeInTheDocument();
    expect(screen.queryByTestId("region-marker-quadriceps")).not.toBeInTheDocument();
    expect(GUIDANCE_MARKER).toBe("see note below");
    expect(screen.getByTestId("region-marker-shoulder")).toHaveTextContent("i");
    expect(screen.getByRole("button", { name: /^Shoulder:.*see note below$/ })).toBeInTheDocument();

    const list = screen.getByRole("list", { name: SORENESS_RECENT_LABEL });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(7);
    expect(rows[0]).toHaveTextContent("Sat 10 Oct · Quadriceps");
    expect(rows[0]).toHaveTextContent("Soreness · 5 of 10");
    expect(rows[1]).toHaveTextContent("Fri 9 Oct · Shoulder");
    expect(rows[1]).toHaveTextContent("Pain · 8 of 10 · During serves");
    // Nothing on the page names a condition or an alarm.
    expect(document.body.textContent).not.toMatch(/risk|injur|danger|diagnos/i);
  });

  it("logs severe pain through the sheet and shows the API's guidance verbatim as a status", async () => {
    const user = userEvent.setup();
    const { container } = await renderBody();
    const dialog = await openSheetFor(user, /^Quadriceps:/);
    expect(dialog).toHaveTextContent("For your quadriceps.");
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(within(dialog).getByText(SORENESS_INCOMPLETE_MESSAGE)).toBeInTheDocument();
    expect(create).not.toHaveBeenCalled();

    await user.click(within(dialog).getByRole("radio", { name: "Pain" }));
    const severity = within(dialog).getByRole("radiogroup", { name: "How much?" });
    expect(within(severity).getAllByRole("radio")).toHaveLength(11);
    expect(severity).toHaveAccessibleDescription("0 = none · 10 = very intense");
    await user.click(within(severity).getByRole("radio", { name: "8" }));
    expect(within(dialog).getByLabelText("Date")).toHaveValue("2026-10-10");
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));

    expect(create).toHaveBeenCalledWith({ date: "2026-10-10", region_id: "quadriceps", severity: 8, kind: "pain", note: null });
    const box = await within(screen.getByTestId("soreness-log-control")).findByTestId("guidance-box");
    expect(box).toHaveAttribute("role", "status");
    expect(within(box).getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(within(box).getByTestId("guidance-reasons")).toHaveTextContent("Shown because of severe pain.");
    expect(box.className).toContain("bg-primary-soft");
    expect(screen.getByTestId("soreness-logged")).toHaveTextContent("Logged pain 8 of 10 for Quadriceps.");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    // Log mode is off again, the list and the map reflect the new entry.
    expect(screen.getByRole("button", { name: LOG_SORENESS_LABEL })).toBeInTheDocument();
    await vi.waitFor(() => expect(within(screen.getByRole("list", { name: SORENESS_RECENT_LABEL })).getAllByRole("listitem")).toHaveLength(8));
    await vi.waitFor(() => expect(screen.getByTestId("region-marker-quadriceps")).toBeInTheDocument());
    // ...and "Soreness and pain" keeps the guidance for the region once the notice is gone.
    const section = screen.getByRole("region", { name: "Soreness and pain" });
    await vi.waitFor(() => expect(within(within(section).getByTestId("soreness-guidance")).getByText("Quadriceps")).toBeInTheDocument());
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("explains persistent pain with the consecutive-days reason, and never shows guidance for soreness", async () => {
    const user = userEvent.setup();
    await renderBody();
    let dialog = await openSheetFor(user, /^Knee/);
    await user.click(within(dialog).getByRole("radio", { name: "Pain" }));
    await user.click(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "2" }));
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    const box = await within(screen.getByTestId("soreness-log-control")).findByTestId("guidance-box");
    expect(within(box).getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(within(box).getByTestId("guidance-reasons")).toHaveTextContent("Shown because of pain on 3 or more consecutive days.");

    dialog = await openSheetFor(user, /^Calves/);
    await user.click(within(dialog).getByRole("radio", { name: "Soreness" }));
    await user.click(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "9" }));
    await user.type(within(dialog).getByLabelText(/^Note/), "After hills");
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(create).toHaveBeenLastCalledWith({ date: "2026-10-10", region_id: "calves", severity: 9, kind: "soreness", note: "After hills" });
    await screen.findByText("Logged soreness 9 of 10 for Calves.");
    expect(within(screen.getByTestId("soreness-log-control")).queryByTestId("guidance-box")).not.toBeInTheDocument();
    // The section shows no guidance for calves (soreness never triggers it).
    const section = screen.getByRole("region", { name: "Soreness and pain" });
    expect(within(section).queryByText("Calves")).toBeNull();
  });

  it("shows the guidance as of today after a back-filled save, even when the entry's own date had none", async () => {
    const user = userEvent.setup();
    await renderBody();
    const dialog = await openSheetFor(user, /^Knee/);
    await user.click(within(dialog).getByRole("radio", { name: "Pain" }));
    await user.click(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "2" }));
    fireEvent.change(within(dialog).getByLabelText("Date"), { target: { value: "2026-10-05" } });
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));

    expect(create).toHaveBeenCalledWith({ date: "2026-10-05", region_id: "knee", severity: 2, kind: "pain", note: null });
    const response = await create.mock.results[0]!.value;
    // As of 5 Oct the knee had no guidance; as of today (10 Oct) it has the persistent one.
    expect(response.guidance.show).toBe(false);
    expect(response.guidance_today).toEqual({ show: true, reasons: ["persistent"], message: GUIDANCE_MESSAGE_FIXTURE });
    const box = await within(screen.getByTestId("soreness-log-control")).findByTestId("guidance-box");
    expect(box).toHaveAttribute("role", "status");
    expect(within(box).getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(within(box).getByTestId("guidance-reasons")).toHaveTextContent("Shown because of pain on 3 or more consecutive days.");
  });

  it("keeps the API's guidance reachable in Soreness and pain for each region where it shows, without a save", async () => {
    const { container } = await renderBody();
    expect(within(screen.getByTestId("soreness-log-control")).queryByTestId("guidance-box")).not.toBeInTheDocument();
    const section = screen.getByRole("region", { name: "Soreness and pain" });
    const boxes = within(within(section).getByTestId("soreness-guidance")).getAllByTestId("guidance-box");
    expect(boxes).toHaveLength(2);
    expect(boxes[0]).toHaveTextContent("Knee (incl. patellar tendon)");
    expect(within(boxes[0]!).getByTestId("guidance-reasons")).toHaveTextContent("Shown because of pain on 3 or more consecutive days.");
    expect(boxes[1]).toHaveTextContent("Shoulder");
    expect(within(boxes[1]!).getByTestId("guidance-reasons")).toHaveTextContent("Shown because of severe pain.");
    for (const box of boxes) {
      expect(within(box).getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
      // Persistent content, not a live region: no second announcement after a save.
      expect(box).not.toHaveAttribute("role");
    }
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows the region's guidance in its detail, and none for a region without it", async () => {
    setSearch("start=2026-10-05&region=shoulder");
    const { rerender } = render(
      <main>
        <BodyScreen />
      </main>,
    );
    await screen.findByRole("button", { name: "Back to all regions" });
    const guidance = await screen.findByTestId("soreness-guidance");
    expect(within(guidance).getAllByTestId("guidance-box")).toHaveLength(1);
    expect(guidance).toHaveTextContent("Shoulder");
    expect(within(guidance).getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(guidance).not.toHaveTextContent("Knee");

    setSearch("start=2026-10-05&region=quadriceps");
    rerender(
      <main>
        <BodyScreen />
      </main>,
    );
    await screen.findByRole("region", { name: "Quadriceps" });
    expect(screen.queryByTestId("soreness-guidance")).not.toBeInTheDocument();
  });

  it("says when to choose Pain, and on an incomplete form announces the hint and focuses the first missing group", async () => {
    const user = userEvent.setup();
    await renderBody();
    const dialog = await openSheetFor(user, /^Quadriceps:/);
    const kindGroup = within(dialog).getByRole("radiogroup", { name: "What is it?" });
    expect(kindGroup).toHaveAccessibleDescription(SORENESS_KIND_HINT);
    expect(SORENESS_KIND_HINT).toBe("Choose Pain for anything sharp, unusual, or that isn't easing.");

    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent(SORENESS_INCOMPLETE_MESSAGE);
    expect(within(kindGroup).getByRole("radio", { name: "Soreness" })).toHaveFocus();

    await user.click(within(kindGroup).getByRole("radio", { name: "Pain" }));
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "0" })).toHaveFocus();
    expect(create).not.toHaveBeenCalled();
  });

  it("leaves log mode on Cancel so a tap opens the region detail again, and deletes entries", async () => {
    const user = userEvent.setup();
    await renderBody();
    await user.click(screen.getByRole("button", { name: LOG_SORENESS_LABEL }));
    await user.click(screen.getByRole("button", { name: CANCEL_LOG_MODE_LABEL }));
    await user.click(screen.getByRole("button", { name: /^Hamstrings:/ }));
    expect(router.push).toHaveBeenCalledWith("/body?start=2026-10-05&region=hamstrings");
    await user.click(screen.getByRole("button", { name: "Back to all regions" }));

    const list = await screen.findByRole("list", { name: SORENESS_RECENT_LABEL });
    await user.click(within(list).getByRole("button", { name: "Delete pain for Shoulder on Fri 9 Oct" }));
    expect(remove).toHaveBeenCalledWith("c2b8f1d3-2e4a-4f6b-8c7d-9e0f1a2b3c06");
    await vi.waitFor(() => expect(within(screen.getByRole("list", { name: SORENESS_RECENT_LABEL })).getAllByRole("listitem")).toHaveLength(6));
    await vi.waitFor(() => expect(screen.queryByTestId("region-marker-shoulder")).not.toBeInTheDocument());
  });

  it("shows the save error inside the sheet and keeps it open", async () => {
    const user = userEvent.setup();
    create.mockRejectedValueOnce(new TypeError("offline"));
    await renderBody();
    const dialog = await openSheetFor(user, /^Quadriceps:/);
    await user.click(within(dialog).getByRole("radio", { name: "Pain" }));
    await user.click(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "3" }));
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Couldn't save that entry. Please try again.");
    expect(screen.getByRole("dialog", { name: SORENESS_SHEET_TITLE })).toBeInTheDocument();
  });
});
