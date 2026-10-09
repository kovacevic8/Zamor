import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WEEKLY_LOAD_FIXTURE } from "@/lib/load/fixtures";
import { MAPPED_REGION_IDS } from "@/lib/load/regions";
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

  it("gives every region an accessible name with its value and confidence", () => {
    renderMap();

    const quads = screen.getByRole("button", { name: "Quadriceps: 412 AU estimated, medium confidence" });
    expect(quads).toHaveAttribute("data-region-id", "quadriceps");
    expect(quads).toHaveAttribute("tabindex", "0");
    expect(quads).toHaveAttribute("aria-pressed", "false");
    expect(
      screen.getByRole("button", { name: "Hamstrings: 160 AU estimated, medium confidence" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Chest: no estimate yet, Confidence not available" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("button").filter((b) => b.hasAttribute("data-region-id"))).toHaveLength(16);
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

  it("shows a legend that explains the shading and the numbers", () => {
    renderMap();
    expect(screen.getByText(/Every region shows its number in AU/)).toBeInTheDocument();
  });

  it("renders zeros everywhere for an empty week", () => {
    const { container } = render(<BodyMap regions={[]} selectedRegion={null} onSelect={vi.fn()} />);
    const texts = [...container.querySelectorAll("[data-testid^='region-label-']")].map((t) => t.textContent);
    expect(texts).toHaveLength(16);
    expect(new Set(texts)).toEqual(new Set(["0"]));
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0 AU");
  });
});
