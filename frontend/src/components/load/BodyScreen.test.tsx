import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { patchActivity } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { PICKER_TITLE } from "./ActivityPicker";
import { BodyScreen, PICK_SAVE_ERROR } from "./BodyScreen";
import { EXPLAIN_TITLE } from "./ExplainPanel";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { PICK_A_REGION_MESSAGE } from "./RegionBreakdown";
import { STALE_MESSAGE } from "./StaleNotice";
import { ALL_MATCHED_MESSAGE } from "./UnmappedList";

const patch = vi.mocked(patchActivity);

async function renderBody(start = "2026-10-05") {
  setSearch(`start=${start}`);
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
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the map, the list, the whole-body stat and the unmatched activity", async () => {
    await renderBody();

    expect(screen.getByRole("heading", { level: 1, name: "Body" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Previous week" })).toHaveAttribute("href", "/body?start=2026-09-28");
    expect(screen.getByRole("button", { name: "Quadriceps: 412 AU estimated, medium confidence" })).toBeInTheDocument();
    expect(screen.getByText("Estimated whole body (systemic)")).toBeInTheDocument();
    expect(screen.getByText(PICK_A_REGION_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Regions by estimated exposure" })).toBeInTheDocument();
    expect(screen.getByText("red-ball footwork")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: PICKER_TITLE })).toBeInTheDocument();
  });

  it("selecting a region on the map shows its breakdown and marks it in the list", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: /^Quadriceps: 412 AU/ }));
    expect(screen.getByRole("heading", { level: 2, name: "Quadriceps" })).toBeInTheDocument();
    expect(screen.getByText("190 AU · 46%")).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    expect(within(list).getByRole("button", { name: /^Quadriceps/ })).toHaveAttribute("aria-pressed", "true");

    // A region with no estimate still opens, with zeros.
    await user.click(screen.getByRole("button", { name: /^Chest:/ }));
    expect(screen.getByRole("heading", { level: 2, name: "Chest" })).toBeInTheDocument();
    expect(screen.getByText("No matched activities contributed.")).toBeInTheDocument();
  });

  it("opens How was this calculated? for a region and for the whole body", async () => {
    const user = userEvent.setup();
    await renderBody();

    await user.click(screen.getByRole("button", { name: /^Hamstrings:/ }));
    const breakdown = screen.getByRole("heading", { level: 2, name: "Hamstrings" }).closest("section")!;
    await user.click(within(breakdown).getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    let dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByText("Hamstrings")).toBeInTheDocument();
    expect(within(dialog).getByText("Romanian deadlift")).toBeInTheDocument();
    expect(within(dialog).getByText("Contributed 72 AU (45% of this region)")).toBeInTheDocument();
    expect(within(dialog).getByTestId("explain-versions")).toHaveTextContent("Knowledge base version 0.1.0");
    await user.click(within(dialog).getByRole("button", { name: "Done" }));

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
    await renderBody("2026-09-21");
    expect(screen.getByText(STALE_MESSAGE)).toBeInTheDocument();
    expect(screen.getByText("2 sessions will be refreshed.")).toBeInTheDocument();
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

  it("has no axe violations, with a region selected and the picker open", async () => {
    const user = userEvent.setup();
    const { container } = await renderBody();
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("button", { name: /^Quadriceps: 412 AU/ }));
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    await within(screen.getByRole("dialog")).findByRole("list", { name: "Activities" });
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
