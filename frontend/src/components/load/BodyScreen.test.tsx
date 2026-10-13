import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { validationFailure } from "@/test/validationFixtures";
import { dayShort } from "@/lib/load/week";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { createVocabulary, getWeeklyLoad, listVocabulary, patchActivity } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { PICKER_TITLE, pickerRememberLabel } from "./ActivityPicker";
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
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("renders the title, the filter chips, the map, the stat cards, the whole-body stat and the unmatched activity", async () => {
    // Pinned inside the shown week: from the next week on, the week navigator repeats the range
    // label, and this test was written for the current-week view.
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 9, 7, 12, 0, 0));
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
    // Only the shown week is fetched: the "vs last week" deltas come from the engine (0.2.4).
    expect(weekly).toHaveBeenCalledWith("2026-10-05");
    expect(weekly).not.toHaveBeenCalledWith("2026-09-28");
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
    // The previous week (the empty fixture week) has no logged day: no per-type change is shown.
    expect(rows[0]).not.toHaveTextContent(/last week/);
  });

  it("shows the filtered load type's change vs last week when the previous week was logged", async () => {
    const user = userEvent.setup();
    await renderBody("start=2026-10-12");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    await user.click(within(screen.getByRole("group", { name: LOAD_TYPE_FILTER_LABEL })).getByRole("button", { name: "Rotational" }));
    const rows = within(screen.getByRole("list", { name: "Regions by estimated exposure" })).getAllByRole("button");
    expect(rows[0]).toHaveTextContent("Trunk and obliques");
    expect(rows[0]).toHaveTextContent("about the same as last week");
    // A region without rotational load either week says nothing about last week.
    expect(within(screen.getByRole("list", { name: "Regions by estimated exposure" })).getByRole("button", { name: /^Quadriceps/ })).not.toHaveTextContent(/last week/);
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

  it("shows the Last 28 days card on the region detail, fetching the three older weeks only then", async () => {
    const user = userEvent.setup();
    await renderBody();
    expect(weekly).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: /^Quadriceps: 412 AU/ }));
    const card = await screen.findByRole("region", { name: "Last 28 days" });
    await vi.waitFor(() => expect(within(card).getAllByTestId("history-bar")).toHaveLength(28));
    expect(weekly).toHaveBeenCalledTimes(4);
    expect(weekly).toHaveBeenCalledWith("2026-09-28");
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
    const built = within(detail).getByRole("region", { name: WHAT_BUILT_IT_HEADING });
    // The week's session refs reach "What built it": the Romanian deadlift came from Saturday's session.
    expect(within(within(built).getByRole("list", { name: "Sessions with Romanian deadlift" })).getByRole("link")).toHaveAttribute(
      "href",
      expect.stringMatching(/^\/sessions\//),
    );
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

  it("offers Remember this in the picker, on by default, and saves the phrase after the match (decision 2026-10-10)", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    const remember = within(dialog).getByRole("checkbox", { name: pickerRememberLabel("red-ball footwork") });
    expect(remember).toBeChecked();
    await user.click(await within(dialog).findByRole("button", { name: /Side-to-side groundstroke drill/ }));

    await vi.waitFor(() =>
      expect(createVocabulary).toHaveBeenCalledWith({ phrase: "red-ball footwork", canonical_id: "tennis_side_to_side_drill" }),
    );
    // The match is saved first; the phrase never blocks it.
    expect(patch.mock.invocationCallOrder[0]).toBeLessThan(vi.mocked(createVocabulary).mock.invocationCallOrder[0]!);
    expect(await screen.findByText(/Saved to your phrases, so next time it's matched straight away\./)).toHaveAttribute("role", "status");
    const saved = await listVocabulary();
    expect(saved.items.find((item) => item.phrase_normalized === "red ball footwork")?.canonical_id).toBe("tennis_side_to_side_drill");
  });

  it("does not remember the phrase when Remember this is switched off", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.click(within(dialog).getByRole("checkbox", { name: pickerRememberLabel("red-ball footwork") }));
    await user.click(await within(dialog).findByRole("button", { name: /Side-to-side groundstroke drill/ }));
    expect(await screen.findByText(/being refreshed\.$/)).toHaveAttribute("role", "status");
    expect(createVocabulary).not.toHaveBeenCalled();
  });

  it("shows the API's message when the phrase is reserved for repeating a session", async () => {
    const user = userEvent.setup();
    vi.mocked(createVocabulary).mockRejectedValueOnce(
      new ApiError({ status: 422, code: "reserved_phrase", message: "That phrase is used for repeating a session, so it can\'t be saved." }),
    );
    await renderBody();
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await user.click(await within(screen.getByRole("dialog", { name: PICKER_TITLE })).findByRole("button", { name: /Serve practice/ }));
    const notice = await screen.findByText(/That phrase is used for repeating a session, so it can't be saved\.$/);
    expect(notice).toHaveAttribute("role", "status");
    expect(notice).not.toHaveTextContent("couldn't be saved for next time");
  });

  it("keeps the match and says so when the phrase cannot be saved", async () => {
    const user = userEvent.setup();
    vi.mocked(createVocabulary).mockRejectedValueOnce(new TypeError("offline"));
    await renderBody();
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.click(await within(dialog).findByRole("button", { name: /Serve practice/ }));
    expect(await screen.findByText(/The phrase couldn't be saved for next time\./)).toHaveAttribute("role", "status");
    expect(patch).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(ALL_MATCHED_MESSAGE)).toBeInTheDocument();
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

    patch.mockRejectedValueOnce(validationFailure("canonical_id", "string_too_short", "String should have at least 1 character"));
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await user.click(await within(screen.getByRole("dialog")).findByRole("button", { name: /Serve practice/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Activity can't be empty.");
  });

  it("shows the stale notice for a stale week", async () => {
    await renderBody("start=2026-09-21");
    expect(screen.getByText(STALE_MESSAGE)).toBeInTheDocument();
    expect(screen.getByText("2 sessions will be refreshed.")).toBeInTheDocument();
  });

  it("shows no region deltas when the engine has no previous week, with one request and no error", async () => {
    const user = userEvent.setup();
    // The fixture week after the empty week (every region's change_vs_previous_week_pct is null),
    // with the week-level change null too and `previous_week.logged` false, as the engine sends it
    // when last week was not logged.
    const fixture = weekly.getMockImplementation()!;
    weekly.mockImplementationOnce(async (start: string) => {
      const week = await fixture(start);
      return { ...week, change_vs_previous_week_pct: null, previous_week: week.previous_week ? { ...week.previous_week, logged: false } : null };
    });
    await renderBody("start=2026-10-05");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    expect(weekly).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    expect(list).not.toHaveTextContent(/last week/);
  });

  it("shows the engine's region deltas vs last week in Detailed", async () => {
    const user = userEvent.setup();
    // The week after a repeat of the fixture week: every region with a value reads about the same.
    await renderBody("start=2026-10-12");
    await user.click(screen.getByRole("tab", { name: "Detailed" }));
    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    expect(within(list).getByRole("button", { name: /^Quadriceps/ })).toHaveTextContent("about the same as last week");
    expect(weekly).toHaveBeenCalledTimes(1);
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
    // Four full axe passes over the whole screen; under a parallel run they can exceed the 5s default.
  }, 20_000);
});
