import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LOAD_LEVEL_LABELS } from "@/lib/load/levels";
import { rankRegions } from "@/lib/load/regionValues";
import { regionShortName } from "@/lib/load/regions";
import { runAxe } from "@/test/axe";
import { EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { CARRYING_MOST_COUNT, CARRYING_MOST_EMPTY, CARRYING_MOST_LABEL, CarryingMost, OPEN_BODY_LABEL, matchedNote } from "./CarryingMost";

describe("CarryingMost", () => {
  const ranked = rankRegions(WEEKLY_LOAD_FIXTURE.regions, { start: WEEKLY_LOAD_FIXTURE.start });

  it("names the four regions with the most load, in the map's own ranking, each with its level word", () => {
    render(<CarryingMost ranked={ranked} bodyHref="/body?start=2026-10-05" />);
    const rows = within(screen.getByRole("list", { name: CARRYING_MOST_LABEL })).getAllByRole("listitem");
    const expected = ranked.filter((row) => row.value > 0).slice(0, CARRYING_MOST_COUNT);
    expect(rows).toHaveLength(expected.length);
    rows.forEach((row, index) => {
      const region = expected[index]!;
      expect(row).toHaveAttribute("data-carrying", region.id);
      expect(row).toHaveTextContent(regionShortName(region.id));
      // The level is a word, never colour alone.
      expect(row).toHaveTextContent(LOAD_LEVEL_LABELS[region.level]);
    });
    expect(screen.getByRole("link", { name: OPEN_BODY_LABEL })).toHaveAttribute("href", "/body?start=2026-10-05");
  });

  it("invents nothing: no numbers of its own, and no sentence beside the level words (2026-12-03)", () => {
    const { container } = render(<CarryingMost ranked={ranked} bodyHref="/body" />);
    expect(container.querySelector("[data-load-number]")).toBeNull();
    expect(container.textContent).not.toMatch(/\d/);
    expect(container.textContent).not.toMatch(/Each level is|relative to|compared with/);
    // Labels only: no full stop anywhere.
    expect(container.textContent).not.toMatch(/\./);
    expect(container.textContent).not.toMatch(BANNED_WORDING);
  });

  it("says so when nothing is logged yet, and has no accessibility violations", async () => {
    const empty = rankRegions(EMPTY_WEEKLY_LOAD_FIXTURE.regions, { start: EMPTY_WEEKLY_LOAD_FIXTURE.start });
    const { container } = render(<CarryingMost ranked={empty} bodyHref="/body" />);
    expect(screen.getByText(CARRYING_MOST_EMPTY)).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("says how much of the week the picture is built from as a short label, only when an activity is not matched", () => {
    expect(matchedNote(1, 6)).toBe("1 of 6 activities matched");
    expect(matchedNote(3, 4)).toBe("3 of 4 activities matched");
    expect(matchedNote(4, 4)).toBeNull();
    expect(matchedNote(null, null)).toBeNull();
    expect(matchedNote(0, 0)).toBeNull();
    const { unmount } = render(<CarryingMost ranked={ranked} bodyHref="/body" matched={1} activities={6} />);
    expect(screen.getByTestId("carrying-matched-note")).toHaveTextContent("1 of 6 activities matched");
    unmount();
    render(<CarryingMost ranked={ranked} bodyHref="/body" matched={6} activities={6} />);
    expect(screen.queryByTestId("carrying-matched-note")).not.toBeInTheDocument();
  });
});
