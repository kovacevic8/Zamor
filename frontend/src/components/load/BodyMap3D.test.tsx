import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";

const avatar = {
  setValues: vi.fn(),
  setLook: vi.fn(),
  select: vi.fn(),
  view: vi.fn(),
  zoom: vi.fn(),
  autoRotate: vi.fn(() => false),
  reset: vi.fn(),
  snapshot: vi.fn(() => ""),
  destroy: vi.fn(),
};
let onSelectFromMesh: ((region: string | null) => void) | undefined;

// A browser with WebGL: the real renderer needs a GPU, so the module is replaced by a recorder.
vi.mock("@/lib/body3d/avatar3d", () => ({
  webglAvailable: () => true,
  mountAvatar: vi.fn((_host: HTMLElement, options: { onSelect?: (region: string | null) => void }) => {
    onSelectFromMesh = options.onSelect;
    return Promise.resolve(avatar);
  }),
}));

import { BodyMap, MAP_REGION_IDS } from "./BodyMap";
import { MESH_REGION_FOR } from "./Body3D";

describe("BodyMap with the 3D body", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.sessionStorage.clear();
  });

  it("shows the 3D body and every region as a control with its level, share and confidence", async () => {
    const { container } = render(<BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={() => {}} />);
    expect(await screen.findByTestId("body-3d")).toBeInTheDocument();
    // 2026-12-03: no hint sentence under the body.
    expect(screen.queryByText(/Drag to turn the body/)).toBeNull();
    expect(container.querySelector("svg[role='group']")).toBeNull();

    const controls = container.querySelectorAll<HTMLElement>("[role='button'][data-region-id]");
    expect(controls).toHaveLength(MAP_REGION_IDS.length);
    for (const control of controls) {
      expect(control).toHaveAttribute("tabindex", "0");
      // 2026-12-02: the level in words and the share of the reference; never an AU figure.
      expect(control.getAttribute("aria-label")).toMatch(/(rest|low|moderate|high|very high), (about \d+%|under 5%)|: 0%|no estimate yet/i);
      expect(control.getAttribute("aria-label")).not.toMatch(/\bAU\b/);
      const id = control.getAttribute("data-region-id") ?? "";
      expect(control.querySelector(`[data-testid="region-label-${id}"]`)?.textContent).toMatch(/\d/);
    }
    // One labelled value per mapped region; no whole-body stat any more (review 2.2, 2026-12-04).
    expect(container.querySelectorAll("[data-region-id]")).toHaveLength(MAP_REGION_IDS.length);
    expect(container.querySelector('[data-region-id="whole_body"]')).toBeNull();
  });

  it("paints the heat map with every Zamor region the mesh has, relative to the largest", async () => {
    render(<BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={() => {}} />);
    await waitFor(() => expect(avatar.setValues).toHaveBeenCalled());
    const [values, labels] = avatar.setValues.mock.calls.at(-1) as [Record<string, number>, Record<string, string>];

    // Every drawn region reaches the mesh: none is silently dropped by the id mapping.
    for (const id of MAP_REGION_IDS) expect(MESH_REGION_FOR[id], id).toBeDefined();
    expect(Object.keys(values).sort()).toEqual(MAP_REGION_IDS.map((id) => MESH_REGION_FOR[id]).sort());
    expect(Math.max(...Object.values(values))).toBe(1);
    expect(Object.values(values).every((value) => value >= 0 && value <= 1)).toBe(true);
    // The tooltip names the level and the share, never an AU figure.
    expect(Object.values(labels).every((label) => /\u00b7 (None|Low|Moderate|High|Very high), (about \d+%|under 5%|0%)$/.test(label))).toBe(true);
    expect(Object.values(labels).some((label) => /\bAU\b/.test(label))).toBe(false);
  });

  it("selects a region from its control with the keyboard and from a tap on the body", async () => {
    const onSelect = vi.fn();
    render(<BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={onSelect} />);
    await screen.findByTestId("body-3d");
    const user = userEvent.setup();

    const shoulder = screen.getByRole("button", { name: /^Shoulder/ });
    shoulder.focus();
    await user.keyboard("{Enter}");
    expect(onSelect).toHaveBeenLastCalledWith("shoulder");

    onSelectFromMesh?.("quad");
    expect(onSelect).toHaveBeenLastCalledWith("quadriceps");
    // A part of the mesh with no Zamor region (the head) selects nothing.
    onSelect.mockClear();
    onSelectFromMesh?.("head");
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("falls back to the drawn figures when a frame is too slow to draw", async () => {
    const now = vi.spyOn(performance, "now");
    let clock = 0;
    now.mockImplementation(() => clock);
    avatar.snapshot.mockImplementation(() => {
      clock += 400;
      return "";
    });
    const { container } = render(<BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion={null} onSelect={() => {}} />);
    await waitFor(() => expect(container.querySelector("svg[role='group']")).not.toBeNull());
    expect(avatar.destroy).toHaveBeenCalled();
    expect(screen.queryByTestId("body-3d")).toBeNull();
    now.mockRestore();
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<BodyMap regions={WEEKLY_LOAD_FIXTURE.regions} selectedRegion="shoulder" onSelect={() => {}} />);
    await screen.findByTestId("body-3d");
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
