import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { WEEKLY_LOAD_FIXTURE, withPreviousWeekTotals } from "@/test/loadFixtures";
import { biggestChanges, rankRegions } from "@/lib/load/regionValues";
import { BIGGEST_CHANGES_HEADING, BiggestChanges, NO_CHANGES_MESSAGE, NO_PREVIOUS_WEEK_CHANGES } from "./BiggestChanges";

/** The engine's deltas against a week with quadriceps 300, hamstrings 200 and every other region unchanged. */
const WITH_DELTAS = withPreviousWeekTotals(WEEKLY_LOAD_FIXTURE.regions, {
  ...Object.fromEntries(WEEKLY_LOAD_FIXTURE.regions.map((region) => [region.region_id, region.total])),
  quadriceps: 300,
  hamstrings: 200,
});
const hrefFor = (id: string) => `/body?region=${id}`;

describe("BiggestChanges", () => {
  it("lists up to three regions with neutral signed changes and their estimates", () => {
    const rows = biggestChanges(rankRegions(WITH_DELTAS));
    render(<BiggestChanges rows={rows} hadPrevious hrefFor={hrefFor} />);

    expect(screen.getByRole("heading", { name: BIGGEST_CHANGES_HEADING })).toBeInTheDocument();
    const items = within(screen.getByRole("list", { name: BIGGEST_CHANGES_HEADING })).getAllByRole("link");
    // Only meaningful changes: the third-largest change rounds to 0% and is left out.
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Quadriceps");
    expect(items[0]).toHaveTextContent("+35% vs last week");
    expect(items[0]).toHaveTextContent("Estimated 412 AU");
    expect(items[0]).toHaveAttribute("href", "/body?region=quadriceps");
    expect(items[1]).toHaveTextContent("Hamstrings");
    expect(items[1]).toHaveTextContent("−20% vs last week");
    expect(screen.queryByText(/^0%/)).not.toBeInTheDocument();
    for (const pct of screen.getAllByTestId("change-pct")) {
      expect(pct.className).not.toMatch(/red|green|orange|error/);
    }
  });

  it("explains an empty list", () => {
    const { rerender } = render(<BiggestChanges rows={[]} hadPrevious={false} hrefFor={hrefFor} />);
    expect(screen.getByText(NO_PREVIOUS_WEEK_CHANGES)).toBeInTheDocument();
    rerender(<BiggestChanges rows={[]} hadPrevious hrefFor={hrefFor} />);
    expect(screen.getByText(NO_CHANGES_MESSAGE)).toBeInTheDocument();
  });
});
