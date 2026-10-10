import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { pickHighlights, rankRegions } from "@/lib/load/regionValues";
import { runAxe } from "@/test/axe";
import { NOTHING_YET_LABEL, REST_LABEL, RegionStatCards } from "./RegionStatCards";

const hrefFor = (id: string) => `/body?start=2026-10-05&region=${id}`;

describe("RegionStatCards", () => {
  it("links Most loaded, Next highest and Least loaded to the region detail, each with the estimate, confidence and its own level word", async () => {
    const { container } = render(
      <RegionStatCards highlights={pickHighlights(rankRegions(WEEKLY_LOAD_FIXTURE.regions))} hrefFor={hrefFor} />,
    );
    const list = screen.getByRole("list", { name: "Regions at a glance" });
    const cards = within(list).getAllByRole("link");
    expect(cards).toHaveLength(3);

    expect(cards[0]).toHaveAttribute("href", "/body?start=2026-10-05&region=quadriceps");
    expect(cards[0]).toHaveTextContent("Most loaded");
    expect(cards[0]).toHaveTextContent("Quadriceps");
    expect(cards[0]).toHaveTextContent("Estimated 412 AU");
    expect(cards[0]).toHaveTextContent("Medium confidence");
    expect(cards[0]).toHaveTextContent("Level: Very high");

    expect(cards[1]).toHaveAttribute("href", "/body?start=2026-10-05&region=hip_glutes");
    expect(cards[1]).toHaveTextContent("Next highest");
    expect(cards[1]).toHaveTextContent("Glutes and hip abductors");
    // The second card carries its real level (358 / 412 >= 75%), not a "High" label by position.
    expect(cards[1]).toHaveTextContent("Level: Very high");

    expect(cards[2]).toHaveAttribute("href", "/body?start=2026-10-05&region=ankle_foot");
    expect(cards[2]).toHaveTextContent("Least loaded");
    expect(cards[2]).toHaveTextContent("Ankle and foot");
    expect(cards[2]).toHaveTextContent("Estimated 120 AU");
    expect(cards[2]).toHaveTextContent("Level: Moderate");

    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows Rest / Nothing yet when the week is empty", () => {
    render(<RegionStatCards highlights={pickHighlights(rankRegions([]))} hrefFor={hrefFor} />);
    expect(screen.queryAllByRole("link")).toHaveLength(0);
    const items = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent(NOTHING_YET_LABEL);
    expect(items[1]).toHaveTextContent(NOTHING_YET_LABEL);
    expect(items[2]).toHaveTextContent(REST_LABEL);
  });
});
