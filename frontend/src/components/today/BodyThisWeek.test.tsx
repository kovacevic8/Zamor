import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getWeeklyLoad } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { EXPLAIN_TITLE } from "@/components/load/ExplainPanel";
import { EXPLAIN_BUTTON_LABEL } from "@/components/load/LoadStat";
import { ALL_REGIONS_HEADING, BodyThisWeek } from "./BodyThisWeek";

const weekly = vi.mocked(getWeeklyLoad);

describe("BodyThisWeek", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/today");
    resetFixtureState();
  });

  it("Simple: the overall load, the map coloured by level, the three stat cards linking to the region detail", async () => {
    const user = userEvent.setup();
    const { container } = render(<BodyThisWeek start="2026-10-05" mode="simple" panelId="panel" />);

    expect(await screen.findByText("Estimated weekly total")).toBeInTheDocument();
    expect(screen.getByRole("tabpanel", { name: "Simple view" })).toHaveAttribute("id", "panel");
    expect(screen.getByTestId("overall-change")).toHaveTextContent("Above last week · +40%");
    expect(screen.getByText("3 of 7 days logged")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Quadriceps: 412 AU estimated, very high, medium confidence" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Levels are relative to your other regions this week.")).toBeInTheDocument();
    const cards = within(screen.getByRole("list", { name: "Regions at a glance" })).getAllByRole("link");
    expect(cards.map((card) => card.getAttribute("href"))).toEqual([
      "/body?start=2026-10-05&region=quadriceps",
      "/body?start=2026-10-05&region=hip_glutes",
      "/body?start=2026-10-05&region=ankle_foot",
    ]);
    expect(screen.queryByRole("heading", { name: ALL_REGIONS_HEADING })).not.toBeInTheDocument();
    expect(weekly).toHaveBeenCalledWith("2026-10-05");
    // No second request for the deltas: the engine sends them on each region.
    expect(weekly).toHaveBeenCalledTimes(1);

    // Tapping a shape opens the region detail on /body.
    await user.click(screen.getByRole("button", { name: /^Shoulder:/ }));
    expect(router.push).toHaveBeenCalledWith("/body?start=2026-10-05&region=shoulder");

    // "How was this calculated?" on the total opens the weekly explanation (AC2.4).
    // The first explain button belongs to the Overall load card; the second to the whole-body stat.
    await user.click(screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL })[0]!);
    expect(within(screen.getByRole("dialog", { name: EXPLAIN_TITLE })).getByText("Weekly total")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Done" }));

    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("Detailed adds the full region list", async () => {
    const { container } = render(<BodyThisWeek start="2026-10-05" mode="detailed" panelId="panel" />);
    expect(await screen.findByRole("heading", { name: ALL_REGIONS_HEADING })).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Regions by estimated exposure" })).getAllByRole("button")).toHaveLength(16);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("waits for the week start, then shows an error with retry when the week fails", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<BodyThisWeek start={null} mode="simple" panelId="panel" />);
    expect(screen.getByRole("status", { name: "Fetching this week" })).toBeInTheDocument();
    expect(weekly).not.toHaveBeenCalled();

    weekly.mockRejectedValueOnce(new TypeError("offline"));
    rerender(<BodyThisWeek start="2026-10-05" mode="simple" panelId="panel" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't fetch your estimates. Please try again.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Estimated weekly total")).toBeInTheDocument();
  });
});
