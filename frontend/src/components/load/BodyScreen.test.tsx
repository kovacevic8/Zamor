import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { dayShort } from "@/lib/load/week";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getWeeklyLoad, patchActivity } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { PICKER_TITLE } from "./ActivityPicker";
import { ALL_REGIONS_HEADING, BODY_TITLE, BodyScreen, PICK_SAVE_ERROR } from "./BodyScreen";
import { EXPLAIN_TITLE } from "./ExplainPanel";
import { LOAD_TYPE_FILTER_LABEL } from "./LoadTypeFilter";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { BACK_TO_REGIONS_LABEL, WHAT_BUILT_IT_HEADING } from "./RegionDetail";
import { NO_PREVIOUS_ESTIMATE } from "./RegionList";
import { STALE_MESSAGE } from "./StaleNotice";
import { ALL_MATCHED_MESSAGE } from "./UnmappedList";

const patch = vi.mocked(patchActivity);
const weekly = vi.mocked(getWeeklyLoad);

async function renderBody(query = "start=2026-10-05") {
  setSearch(query);
  const utils = render(
    <main>
      <BodyScreen />
    </main>,
  );
  await screen.findByRole("heading", { name: "Estimated exposure by region" });
  return utils;
}

describe("BodyScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/body");
    resetFixtureState();
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the title, the filter chips, the map, the stat cards, the whole-body stat and the unmatched activity", async () => {
    await renderBody();

    expect(screen.getByRole("heading", { level: 1, name: BODY_TITLE })).toBeInTheDocument();
    expect(screen.getByText("Mon 5 Oct – Sun 11 Oct 2026")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Previous week" })).toHaveAttribute("href", "/body?start=2026-09-28");
    expect(screen.getByRole("tablist", { name: "View" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: LOAD_TYPE_FILTER_LABEL })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Quadriceps: 412 AU estimated, very high, medium confidence" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Estimated whole body (systemic)")).toBeInTheDocument();
    // Simple: the three stat cards; the full list waits for Detailed.
    const cards = within(screen.getByRole("list", { name: "Regions at a glance" })).getAllByRole("link");
    expect(cards[0]).toHaveAttribute("href", "/body?start=2026-10-05&region=quadriceps");
    expect(screen.queryByRole("heading", { name: ALL_REGIONS_HEADING })).not.toBeInTheDocument();
    expect(screen.getByText("red-ball footwork")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: PICKER_TITLE })).toBeInTheDocument();
    // Both weeks are fetched: the shown one and the one before, for the deltas.
    expect(weekly).toHaveBeenCalledWith("2026-10-05");
    expect(weekly).toHaveBeenCalledWith("2026-09-28");
  });

  it("Detailed shows all 16 regions with deltas vs last week, remembered in localStorage", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(screen.getByRole("heading", { name: ALL_REGIONS_HEADING })).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    expect(within(list).getAllByRole("button")).toHaveLength(16);
    // The week before the fixture week is the empty week: the deltas say there is no baseline.
    expect(within(list).getByRole("button", { name: /^Quadriceps/ })).toHaveTextContent(NO_PREVIOUS_ESTIMATE);
    expect(window.localStorage.getItem("zamor.view.body")).toBe("detailed");
    expect(screen.queryByRole("list", { name: "Regions at a glance" })).not.toBeInTheDocument();
  });

  it("compares with the week before when it has data", async () => {
    const user = userEvent.setup();
    await renderBody("start=2026-10-12");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    // The fixture serves the same numbers for 2026-10-05, so every valued region reads about the same.
    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    expect(within(list).getByRole("button", { name: /^Quadriceps/ })).toHaveTextContent("about the same as last week");
    expect(within(list).getByRole("button", { name: /^Chest/ })).not.toHaveTextContent(/last week/);
    await user.click(within(list).getByRole("button", { name: /^Quadriceps/ }));
    expect(screen.getByTestId("region-delta")).toHaveTextContent("About the same as last week");
  });

  it("filters the map and the list by load type", async () => {
    const user = userEvent.setup();
    await renderBody();
    await user.click(screen.getByRole("tab", { name: "Detailed" }));

    await user.click(within(screen.getByRole("group", { name: LOAD_TYPE_FILTER_LABEL })).getByRole("button", { name: "Rotational" }));
    expect(screen.getByTestId("region-label-trunk_obliques")).toHaveTextContent("190");
    expect(screen.getByTestId("region-label-quadriceps")).toHaveTextContent("0");
    const rows = within(screen.getByRole("list", { name: "Regions by estimated exposure" })).getAllByRole("button");
    expect(rows[0]).toHaveTextContent("Trunk and obliques");
    expect(rows[0]).toHaveTextContent("Estimated 190 AU");
  });

  it("opens the region detail from the map and goes back, keeping the URL in step", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: /^Quadriceps: 412 AU/ }));
    expect(router.push).toHaveBeenCalledWith("/body?start=2026-10-05&region=quadriceps");
    const detail = screen.getByRole("region", { name: "Quadriceps" });
    expect(within(detail).getByRole("heading", { level: 1, name: "Quadriceps" })).toBeInTheDocument();
    expect(within(detail).getByText("Estimated region total")).toBeInTheDocument();
    expect(within(detail).getByText("190 AU · 46%")).toBeInTheDocument();
    expect(within(detail).getByText("Very high")).toHaveAttribute("data-level", "very_high");
    expect(screen.queryByRole("heading", { level: 1, name: BODY_TITLE })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));
    expect(router.push).toHaveBeenLastCalledWith("/body?start=2026-10-05");
    expect(screen.getByRole("heading", { level: 1, name: BODY_TITLE })).toBeInTheDocument();
  });

  it("shows the Last 28 days card on the region detail, fetching the two older weeks only then", async () => {
    const user = userEvent.setup();
    await renderBody();
    expect(weekly).toHaveBeenCalledTimes(2);

    await user.click(screen.getByRole("button", { name: /^Quadriceps: 412 AU/ }));
    const card = await screen.findByRole("region", { name: "Last 28 days" });
    await vi.waitFor(() => expect(within(card).getAllByTestId("history-bar")).toHaveLength(28));
    expect(weekly).toHaveBeenCalledTimes(4);
    expect(weekly).toHaveBeenCalledWith("2026-09-14");
    expect(weekly).toHaveBeenCalledWith("2026-09-21");
    expect(within(card).getByLabelText("Wed 7 Oct, estimated 280 AU")).toBeInTheDocument();
    expect(within(card).getByLabelText(`${dayShort("2026-09-30")}, estimated 0 AU`)).toBeInTheDocument();
    expect(within(card).getByTestId("history-mean")).toHaveTextContent(/Average of the 28 days shown: Estimated \d+ AU/);
    expect(within(card).getByText("daily estimate (AU)")).toBeInTheDocument();
    // The card sits between the delta line / total and "Type of load".
    const detail = screen.getByRole("region", { name: "Quadriceps" });
    const headings = within(detail).getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(headings).toEqual(["Last 28 days", "Type of load", "What built it"]);
  });

  it("opens the region detail from a deep link, also for a region with nothing this week", async () => {
    setSearch("start=2026-10-05&region=chest");
    render(<BodyScreen />);
    const detail = await screen.findByRole("region", { name: "Chest" });
    expect(within(detail).getByText("Rest")).toHaveAttribute("data-level", "rest");
    expect(within(detail).getByText("No matched activities contributed.")).toBeInTheDocument();
    expect(within(detail).getByTestId("load-stat-value")).toHaveTextContent("0 AU");
  });

  it("ignores an unknown or whole-body ?region=", async () => {
    await renderBody("start=2026-10-05&region=whole_body");
    expect(screen.getByRole("heading", { level: 1, name: BODY_TITLE })).toBeInTheDocument();
  });

  it("opens How was this calculated? for a region and for the whole body", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: /^Hamstrings:/ }));
    const detail = screen.getByRole("region", { name: "Hamstrings" });
    expect(within(detail).getByRole("region", { name: WHAT_BUILT_IT_HEADING })).toBeInTheDocument();
    await user.click(within(detail).getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    let dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByText("Hamstrings")).toBeInTheDocument();
    expect(within(dialog).getByText("Romanian deadlift")).toBeInTheDocument();
    expect(within(dialog).getByText("Contributed 72 AU (45% of this region)")).toBeInTheDocument();
    expect(within(dialog).getByTestId("explain-versions")).toHaveTextContent("Knowledge base version 0.1.0");
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));

    const wholeBody = screen.getByText("Estimated whole body (systemic)").closest("[data-region-id]")!;
    await user.click(within(wholeBody as HTMLElement).getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByText("Whole body (systemic)")).toBeInTheDocument();
    expect(within(dialog).getByText("Contributed 216 AU (40% of this region)")).toBeInTheDocument();
  });

  it("maps an unmatched drill through the picker and refreshes the week (AC2.6)", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.type(within(dialog).getByLabelText("Search activities"), "side");
    await user.click(await within(dialog).findByRole("button", { name: /Side-to-side groundstroke drill/ }));

    // Saved as a canonical_id correction on the Wednesday session's third activity.
    expect(patch).toHaveBeenCalledWith("0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02", 2, {
      canonical_id: "tennis_side_to_side_drill",
    });
    expect(await screen.findByText(ALL_MATCHED_MESSAGE)).toBeInTheDocument();
    // The notice names the knowledge-base activity as the athlete saw it in the picker, not its id.
    expect(screen.getByRole("status")).toHaveTextContent(
      'Matched "red-ball footwork" to Side-to-side groundstroke drill. The estimates for that session are being refreshed.',
    );
  });

  it("reports a failed save and keeps the item", async () => {
    const user = userEvent.setup();
    patch.mockRejectedValueOnce(new TypeError("offline"));
    await renderBody();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.click(await within(dialog).findByRole("button", { name: /Serve practice/ }));

    expect(await screen.findByRole("alert")).toHaveTextContent(PICK_SAVE_ERROR);
    expect(screen.getByText("red-ball footwork")).toBeInTheDocument();

    patch.mockRejectedValueOnce(
      new ApiError({ status: 422, code: "validation_error", message: "Unknown activity." }),
    );
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await user.click(await within(screen.getByRole("dialog")).findByRole("button", { name: /Serve practice/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Unknown activity.");
  });

  it("shows the stale notice for a stale week", async () => {
    await renderBody("start=2026-09-21");
    expect(screen.getByText(STALE_MESSAGE)).toBeInTheDocument();
    expect(screen.getByText("2 sessions will be refreshed.")).toBeInTheDocument();
  });

  it("still renders when the previous week fails to load (no deltas, no error)", async () => {
    const user = userEvent.setup();
    // Hook order: the shown week is requested first, the week before second.
    const fixture = weekly.getMockImplementation()!;
    weekly.mockImplementationOnce(fixture).mockRejectedValueOnce(new TypeError("offline"));
    await renderBody("start=2026-10-12");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(weekly).toHaveBeenCalledWith("2026-10-05");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText(/last week/)).not.toBeInTheDocument();
  });

  it("redirects to /login when saving a match returns 401", async () => {
    const user = userEvent.setup();
    patch.mockRejectedValueOnce(
      new ApiError({ status: 401, code: "not_authenticated", message: "Please log in." }),
    );
    await renderBody();
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await user.click(await within(screen.getByRole("dialog")).findByRole("button", { name: /Serve practice/ }));
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fbody"));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("has no axe violations in Simple, Detailed, the region detail and with the picker open", async () => {
    const user = userEvent.setup();
    const { container } = await renderBody();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("button", { name: /^Quadriceps: 412 AU/ }));
    await screen.findByRole("region", { name: "Quadriceps" });
    expect(await runAxe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: BACK_TO_REGIONS_LABEL }));

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await within(screen.getByRole("dialog")).findByRole("list", { name: "Activities" });
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
