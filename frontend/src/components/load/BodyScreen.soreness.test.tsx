/**
 * Body screen, log mode (AC3.4 UI): "Log soreness or pain" turns a tap on the map into the
 * sheet; the API's guidance is rendered verbatim in a status box; regions with active guidance
 * carry a text marker; recent entries list with delete.
 */
import { render, screen, within } from "@testing-library/react";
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
import { LOG_IT_LABEL, SORENESS_INCOMPLETE_MESSAGE, SORENESS_SHEET_TITLE } from "@/components/soreness/SorenessSheet";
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
    expect(screen.getByTestId("region-marker-shoulder")).toHaveAttribute("aria-label", GUIDANCE_MARKER);
    expect(screen.getByTestId("region-marker-knee")).toBeInTheDocument();
    expect(screen.queryByTestId("region-marker-quadriceps")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Shoulder:.*guidance available$/ })).toBeInTheDocument();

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
    const box = await screen.findByTestId("guidance-box");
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
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("explains persistent pain with the consecutive-days reason, and never shows guidance for soreness", async () => {
    const user = userEvent.setup();
    await renderBody();
    let dialog = await openSheetFor(user, /^Knee/);
    await user.click(within(dialog).getByRole("radio", { name: "Pain" }));
    await user.click(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "2" }));
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    const box = await screen.findByTestId("guidance-box");
    expect(within(box).getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(within(box).getByTestId("guidance-reasons")).toHaveTextContent("Shown because of pain on 3 or more consecutive days.");

    dialog = await openSheetFor(user, /^Calves/);
    await user.click(within(dialog).getByRole("radio", { name: "Soreness" }));
    await user.click(within(within(dialog).getByRole("radiogroup", { name: "How much?" })).getByRole("radio", { name: "9" }));
    await user.type(within(dialog).getByLabelText(/^Note/), "After hills");
    await user.click(within(dialog).getByRole("button", { name: LOG_IT_LABEL }));
    expect(create).toHaveBeenLastCalledWith({ date: "2026-10-10", region_id: "calves", severity: 9, kind: "soreness", note: "After hills" });
    await screen.findByText("Logged soreness 9 of 10 for Calves.");
    expect(screen.queryByTestId("guidance-box")).not.toBeInTheDocument();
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
