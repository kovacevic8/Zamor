import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { PICK_A_REGION_MESSAGE, RegionBreakdown } from "./RegionBreakdown";
import { RegionList, sortedRegions } from "./RegionList";
import { STALE_MESSAGE, StaleNotice } from "./StaleNotice";

describe("RegionList", () => {
  it("sorts regions largest first, leaves out the whole-body stat and names the rest", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(<RegionList regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion="shoulder" onSelect={onSelect} />);

    const names = sortedRegions(WEEKLY_LOAD_FIXTURE.regions).map((r) => r.region_id);
    expect(names[0]).toBe("quadriceps");
    expect(names).not.toContain("whole_body");
    expect(names).toHaveLength(9);

    const list = screen.getByRole("list", { name: "Regions by estimated exposure" });
    const buttons = within(list).getAllByRole("button");
    expect(buttons).toHaveLength(9);
    expect(buttons[0]).toHaveTextContent("Quadriceps");
    expect(buttons[0]).toHaveTextContent("412 AU");
    expect(buttons[0]).toHaveTextContent("Medium confidence");
    expect(buttons[0]).toHaveTextContent("2 sessions");
    expect(within(list).getByRole("button", { name: /^Shoulder/ })).toHaveAttribute("aria-pressed", "true");

    await user.click(buttons[1]!);
    expect(onSelect).toHaveBeenCalledWith("hip_glutes");

    expect(screen.getByText(/No estimated exposure this week:/)).toHaveTextContent(
      "Elbow, Forearm and wrist, Upper back and scapular muscles, Chest, Lower back, Hip flexors, Achilles tendon",
    );
  });

  it("has an empty state", () => {
    render(<RegionList regions={[]} selectedRegion={null} onSelect={vi.fn()} />);
    expect(screen.getByText(/No matched activities this week/)).toBeInTheDocument();
  });
});

describe("RegionBreakdown", () => {
  it("asks for a region when none is selected", () => {
    render(<RegionBreakdown region={null} onExplain={vi.fn()} />);
    expect(screen.getByText(PICK_A_REGION_MESSAGE)).toBeInTheDocument();
  });

  it("shows the total with confidence, the split by load type and the contributors with percentages", async () => {
    const user = userEvent.setup();
    const onExplain = vi.fn();
    const quads = WEEKLY_LOAD_FIXTURE.regions.find((r) => r.region_id === "quadriceps")!;
    render(<RegionBreakdown region={quads} onExplain={onExplain} />);

    expect(screen.getByRole("heading", { level: 2, name: "Quadriceps" })).toBeInTheDocument();
    expect(screen.getByText("From 2 sessions this week.")).toBeInTheDocument();
    expect(screen.getByText("Estimated region total")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("412 AU");
    expect(screen.getByText("Medium confidence")).toBeInTheDocument();

    expect(screen.getByText("Muscular")).toBeInTheDocument();
    expect(screen.getByText("236 AU · 57%")).toBeInTheDocument();
    expect(screen.getByText("Deceleration")).toBeInTheDocument();
    expect(screen.getByText("146 AU · 35%")).toBeInTheDocument();

    expect(screen.getByText("Side-to-side groundstroke drill")).toBeInTheDocument();
    expect(screen.getByText("190 AU · 46%")).toBeInTheDocument();
    expect(screen.getByText("Back squat")).toBeInTheDocument();
    expect(screen.getByText("132 AU · 32%")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    expect(onExplain).toHaveBeenCalledTimes(1);
  });
});

describe("StaleNotice", () => {
  it("renders nothing when nothing is stale", () => {
    const { container } = render(<StaleNotice count={0} onRecompute={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("explains and offers Recompute", async () => {
    const user = userEvent.setup();
    const onRecompute = vi.fn();
    render(<StaleNotice count={2} onRecompute={onRecompute} />);

    expect(screen.getByRole("status")).toHaveTextContent(STALE_MESSAGE);
    expect(screen.getByText("2 sessions will be refreshed.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Recompute" }));
    expect(onRecompute).toHaveBeenCalledTimes(1);
  });

  it("shows a busy state and an error", () => {
    render(<StaleNotice count={1} onRecompute={vi.fn()} recomputing error="Couldn't refresh." />);
    expect(screen.getByRole("button", { name: /Recompute/ })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't refresh.");
    expect(screen.getByText("1 session will be refreshed.")).toBeInTheDocument();
  });
});
