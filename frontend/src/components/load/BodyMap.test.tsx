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
  it("draws the 16 knowledge-base regions and never the whole-body region as a shape", () => {
    expect([...MAP_REGION_IDS].sort()).toEqual([...MAPPED_REGION_IDS].sort());
    expect(MAP_REGION_IDS).not.toContain("whole_body");
  });

  it("renders 17 labelled values: 16 regions plus the whole-body stat", () => {
    const { container } = renderMap();

    const labelled = container.querySelectorAll("[data-region-id]");
    expect(labelled).toHaveLength(17);
    for (const element of labelled) {
      // Every region conveys its value as visible text, never by colour alone (AC2.5).
      expect(element.textContent).toMatch(/\d/);
    }

    expect(screen.getByTestId("region-label-quadriceps")).toHaveTextContent("412");
    expect(screen.getByTestId("region-label-shoulder")).toHaveTextContent("300");
    expect(screen.getByTestId("region-label-chest")).toHaveTextContent("0");

    const wholeBody = container.querySelector('[data-region-id="whole_body"]')!;
    expect(wholeBody.tagName).not.toBe("g");
    expect(within(wholeBody as HTMLElement).getByText("Estimated whole body (systemic)")).toBeInTheDocument();
    expect(within(wholeBody as HTMLElement).getByTestId("load-stat-value")).toHaveTextContent("540 AU");
  });

  it("gives every region an accessible name with its value, level and confidence", () => {
    renderMap();

    const quads = screen.getByRole("button", { name: "Quadriceps: 412 AU estimated, very high, medium confidence" });
    expect(quads).toHaveAttribute("data-region-id", "quadriceps");
    expect(quads).toHaveAttribute("tabindex", "0");
    expect(quads).toHaveAttribute("aria-pressed", "false");
    expect(
      screen.getByRole("button", { name: "Hamstrings: 160 AU estimated, moderate, medium confidence" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Chest: no estimate yet, Confidence not available" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("button").filter((b) => b.hasAttribute("data-region-id"))).toHaveLength(16);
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
    expect(screen.getByTestId("region-label-trunk_obliques")).toHaveTextContent("190");
    expect(screen.getByTestId("region-label-quadriceps")).toHaveTextContent("0");
    expect(
      screen.getByRole("button", { name: "Trunk and obliques: 190 AU estimated, very high, medium confidence" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Estimated whole body (systemic), rotational")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0 AU");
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

  it("shows a legend with the level words, the relative-to-you sentence and the numbers rule", () => {
    renderMap();
    const legend = screen.getByRole("list", { name: "Load levels" });
    expect(within(legend).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Low",
      "Moderate",
      "High",
      "Very high",
    ]);
    expect(screen.getByText(`Levels are ${LEVEL_LEGEND_TEXT}.`)).toBeInTheDocument();
    expect(screen.getByText(/Every region shows its number in AU/)).toBeInTheDocument();
  });

  it("renders zeros everywhere for an empty week, and can hide the whole-body stat", () => {
    const { container, rerender } = render(<BodyMap regions={[]} selectedRegion={null} onSelect={vi.fn()} />);
    const texts = [...container.querySelectorAll("[data-testid^='region-label-']")].map((t) => t.textContent);
    expect(texts).toHaveLength(16);
    expect(new Set(texts)).toEqual(new Set(["0"]));
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0 AU");
    expect(container.querySelectorAll("[data-level='rest']")).toHaveLength(16);

    rerender(<BodyMap regions={[]} selectedRegion={null} onSelect={vi.fn()} showWholeBody={false} />);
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
    expect(screen.getByRole("button", { name: "Shoulder: 300 AU estimated, high, medium confidence, see note below" })).toBeInTheDocument();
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
