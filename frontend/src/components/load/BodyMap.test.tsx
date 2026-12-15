import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { LEVEL_LEGEND_TEXT } from "@/lib/load/levels";
import { MAPPED_REGION_IDS } from "@/lib/load/regions";
import { runAxe } from "@/test/axe";
import { BodyMap, MAP_REGION_IDS } from "./BodyMap";

function renderMap(selected: string | null = null, onSelect = vi.fn()) {
  const utils = render(
    <BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={selected} onSelect={onSelect} />,
  );
  return { ...utils, onSelect };
}

describe("BodyMap", () => {
  it("draws the 21 knowledge-base regions and never the whole-body region as a shape", () => {
    expect([...MAP_REGION_IDS].sort()).toEqual([...MAPPED_REGION_IDS].sort());
    expect(MAP_REGION_IDS).not.toContain("whole_body");
  });

  it("renders 21 labelled values, one per region, and no whole-body stat (impl spec F1.7)", () => {
    const { container } = renderMap();

    const labelled = container.querySelectorAll("[data-region-id]");
    expect(labelled).toHaveLength(21);
    for (const element of labelled) {
      // Every drawn region conveys its value as visible text, never by colour alone (AC2.5).
      expect(element.textContent).toMatch(/\d/);
    }

    // 2026-12-02: the share of the reference to the nearest 5%, never an AU figure. Without a
    // reference from the API the week's own largest region (412) is the denominator.
    expect(screen.getByTestId("region-label-quadriceps")).toHaveTextContent(/^100%$/);
    expect(screen.getByTestId("region-label-shoulder")).toHaveTextContent(/^75%$/);
    expect(screen.getByTestId("region-label-chest")).toHaveTextContent(/^0%$/);
    expect(container.textContent).not.toMatch(/\bAU\b/);

    // The second "Whole body (systemic)" figure is gone: the weekly total is the whole-body measure.
    expect(container.querySelector('[data-region-id="whole_body"]')).toBeNull();
    expect(screen.queryByText(/Whole body \(systemic\)/)).not.toBeInTheDocument();
  });

  it("scales levels, colours and percentages against the athlete's recent weeks when the API sends a reference", () => {
    // The highest region of the last 4 weeks was 824: this week's largest (412) is half of it.
    const reference = { weeks: 4, region: 824, region_day: 400, whole_body: 1080, by_load_type: {}, whole_body_by_load_type: {} };
    const { container } = render(<BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={vi.fn()} reference={reference} />);
    const levelOf = (id: string) => container.querySelector(`[data-region-id="${id}"]`)!.closest("[data-level]")!.getAttribute("data-level");
    // The same cut-offs, a different denominator: no region of a lighter week reaches the top band.
    expect(levelOf("quadriceps")).toBe("high");
    expect(levelOf("shoulder")).toBe("moderate");
    expect(levelOf("hamstrings")).toBe("low");
    expect(container.querySelectorAll("[data-level='very_high']")).toHaveLength(0);
    expect(screen.getByTestId("region-label-quadriceps")).toHaveTextContent(/^50%$/);
    expect(screen.getByRole("button", { name: "Quadriceps: high, about 50%" })).toBeInTheDocument();
    // 2026-12-03: what a level is compared with is the map's accessible description, not a printed sentence.
    expect(screen.getByText("Body map. Each region shows its level this week, compared with your highest region in this week or the last 4 weeks.")).toHaveClass("sr-only");
    expect(screen.queryByText(/^Levels are/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("share-legend")).not.toBeInTheDocument();
    expect(screen.queryByTestId("no-full-week-note")).not.toBeInTheDocument();
    expect(container.querySelector('[data-region-id="whole_body"]')).toBeNull();
  });

  it("compares regions with each other while there is no full week, without a printed note", () => {
    const reference = { weeks: 0, region: 412, region_day: 300, whole_body: 540, by_load_type: {}, whole_body_by_load_type: {} };
    render(<BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={vi.fn()} reference={reference} />);
    expect(screen.queryByTestId("no-full-week-note")).not.toBeInTheDocument();
    expect(screen.queryByText(/until you have a full week logged/)).not.toBeInTheDocument();
    expect(screen.getByText(`Body map. Each region shows its level this week, ${LEVEL_LEGEND_TEXT}.`)).toHaveClass("sr-only");
    expect(screen.getByRole("button", { name: "Quadriceps: very high, about 100%" })).toBeInTheDocument();
  });

  it("gives every region an accessible name with its level in words and its share, and no confidence word", () => {
    renderMap();

    const quads = screen.getByRole("button", { name: "Quadriceps: very high, about 100%" });
    expect(quads).toHaveAttribute("data-region-id", "quadriceps");
    expect(quads).toHaveAttribute("tabindex", "0");
    expect(quads).toHaveAttribute("aria-pressed", "false");
    expect(
      screen.getByRole("button", { name: "Hamstrings: moderate, about 40%" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Chest: no estimate yet" }),
    ).toBeInTheDocument();
    // 2026-12-02: no Low / Medium / High word in any region's name (docs/DESIGN.md 16.10).
    for (const button of screen.getAllByRole("button").filter((b) => b.hasAttribute("data-region-id"))) {
      expect(button.getAttribute("aria-label")).not.toMatch(/confidence/i);
    }
    expect(screen.getAllByRole("button").filter((b) => b.hasAttribute("data-region-id"))).toHaveLength(21);
  });

  it("colours shapes by level relative to the largest region (section 1.4) and prints the number", () => {
    const { container } = renderMap();
    const levelOf = (id: string) =>
      container.querySelector(`[data-region-id="${id}"]`)!.closest("[data-level]")!.getAttribute("data-level");
    // 412 is the largest -> very high; 388 (94%) very high; 300 (73%) high; 160 (39%) moderate; 120 (29%) moderate; 0 rest.
    expect(levelOf("quadriceps")).toBe("very_high");
    expect(levelOf("hip_glutes")).toBe("very_high");
    expect(levelOf("shoulder")).toBe("high");
    expect(levelOf("hamstrings")).toBe("moderate");
    expect(levelOf("ankle_foot")).toBe("moderate");
    expect(levelOf("chest")).toBe("rest");
    // Fill comes from the ordinal `--load-*` tokens, never a red/green scale.
    const quadShape = container.querySelector('[data-region-id="quadriceps"] .body-region-shape') as SVGElement;
    expect(quadShape.style.fill).toBe("var(--load-very-high)");
  });

  it("filters to one load type when asked", () => {
    render(
      <BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={vi.fn()} loadType="rotational" />,
    );
    // Only the trunk has a rotational value (190); everything else reads 0.
    expect(screen.getByTestId("region-label-trunk_obliques")).toHaveTextContent(/^100%$/);
    expect(screen.getByTestId("region-label-quadriceps")).toHaveTextContent(/^0%$/);
    expect(
      screen.getByRole("button", { name: "Trunk and obliques: very high, about 100%" }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Whole body \(systemic\)/)).not.toBeInTheDocument();
  });

  it("selects on click and on Enter or Space, and marks the selection", async () => {
    const user = userEvent.setup();
    const { onSelect, rerender } = renderMap();

    await user.click(screen.getByRole("button", { name: /^Quadriceps:/ }));
    expect(onSelect).toHaveBeenLastCalledWith("quadriceps");

    fireEvent.keyDown(screen.getByRole("button", { name: /^Calves:/ }), { key: "Enter" });
    expect(onSelect).toHaveBeenLastCalledWith("calves");
    fireEvent.keyDown(screen.getByRole("button", { name: /^Knee/ }), { key: " " });
    expect(onSelect).toHaveBeenLastCalledWith("knee");

    rerender(<BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion="calves" onSelect={onSelect} />);
    expect(screen.getByRole("button", { name: /^Calves:/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /^Quadriceps:/ })).toHaveAttribute("aria-pressed", "false");
  });

  it("shows a legend of the level words only, with no explanatory sentence", () => {
    renderMap();
    const legend = screen.getByRole("list", { name: "Load levels" });
    expect(within(legend).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Low",
      "Moderate",
      "High",
      "Very high",
    ]);
    expect(screen.queryByText(/^Levels are/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("share-legend")).not.toBeInTheDocument();
    expect(screen.queryByText(/rounded to the nearest 5/)).not.toBeInTheDocument();
    // The comparison is still said to assistive technology.
    expect(screen.getByText(`Body map. Each region shows its level this week, ${LEVEL_LEGEND_TEXT}.`)).toHaveClass("sr-only");
  });

  it("renders zeros everywhere for an empty week, with no whole-body stat", () => {
    const { container } = render(<BodyMap regions={[]} selectedRegion={null} onSelect={vi.fn()} />);
    const texts = [...container.querySelectorAll("[data-testid^='region-label-']")].map((t) => t.textContent);
    expect(texts).toHaveLength(21);
    expect(new Set(texts)).toEqual(new Set(["0%"]));
    expect(container.querySelectorAll("[data-level='rest']")).toHaveLength(21);
    expect(screen.queryByTestId("load-stat")).not.toBeInTheDocument();
  });
});

describe("BodyMap figure (docs/DESIGN.md, front and back)", () => {
  it("draws a decorative anatomical outline per view and region shapes as paths, with no inline <style>", async () => {
    const { container } = renderMap();
    const views = screen.getAllByRole("group").filter((g) => /^(Front|Back) view$/.test(g.getAttribute("aria-label") ?? ""));
    expect(views.map((g) => g.getAttribute("aria-label"))).toEqual(["Front view", "Back view"]);
    for (const view of views) {
      const figure = view.querySelector(".body-figure")!;
      expect(figure).toHaveAttribute("aria-hidden", "true");
      // A smoothed outline (cubic segments), not boxes.
      expect(figure.querySelector("path")!.getAttribute("d")).toMatch(/^M [\d.-]+ [\d.-]+ C /);
    }
    const shapes = container.querySelectorAll(".body-region-shape");
    expect(shapes.length).toBeGreaterThanOrEqual(16);
    for (const shape of shapes) expect(["path", "ellipse"]).toContain(shape.tagName.toLowerCase());
    // CSP: class-based styles only (globals.css); a fill attribute per level is the one inline style.
    expect(container.querySelector("style")).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  });
});

describe("BodyMap markers (Phase 3)", () => {
  it("marks a region with a text marker and adds the marker's words to the region's name", () => {
    render(
      <BodyMap
        regions={WEEKLY_LOAD_FIXTURE.regions}
        selectedRegion={null}
        onSelect={vi.fn()}
        markers={{ shoulder: "see note below" }}
      />,
    );
    const marker = screen.getByTestId("region-marker-shoulder");
    // Inside the button the drawing is presentational: its words are in the button's name instead.
    expect(marker).toHaveAttribute("aria-hidden", "true");
    expect(marker).not.toHaveAttribute("role");
    // A neutral "i", never an exclamation mark (no alarm framing).
    expect(marker.textContent).toBe("i");
    expect(screen.getByRole("button", { name: "Shoulder: high, about 75%, see note below" })).toBeInTheDocument();
    expect(screen.queryByTestId("region-marker-quadriceps")).not.toBeInTheDocument();
  });

  it("keeps axe green with a marker inside a region button", async () => {
    const { container } = render(
      <main>
        <BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={vi.fn()} markers={{ shoulder: "see note below" }} />
      </main>,
    );
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
