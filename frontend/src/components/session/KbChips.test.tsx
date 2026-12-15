import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { KBActivitiesResponse } from "@/lib/api/types";
import type { AsyncState } from "@/lib/load/hooks";
import { navigationMock, resetNavigation } from "@/test/navigation";
import { KB_ACTIVITIES_FIXTURE } from "@/test/loadFixtures";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { PICKER_TITLE } from "@/components/load/ActivityPicker";
import { KbChips, NOT_RECOGNISED_YET, kbEntry } from "./KbChips";

function state(overrides: Partial<AsyncState<KBActivitiesResponse>> = {}): AsyncState<KBActivitiesResponse> {
  return { data: KB_ACTIVITIES_FIXTURE, loading: false, error: null, reload: vi.fn(), ...overrides };
}

describe("KbChips", () => {
  beforeEach(() => resetNavigation());

  it("shows grey movement chips and body-part chips tinted by weight, without whole body", async () => {
    const { container } = render(<KbChips canonicalId="tennis_serve_practice" nameRaw="serves" kb={state()} />);

    const movements = screen.getByRole("list", { name: "Serve practice: movements" });
    expect(within(movements).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Overhead serve / throw",
      "Trunk rotation",
      "Jump",
      "Landing",
      "Shoulder internal/external rotation",
    ]);
    const parts = screen.getByRole("list", { name: "Serve practice: body parts" });
    const items = within(parts).getAllByRole("listitem");
    // Sorted by weight desc then id, whole_body left out; two tiers, never the level words.
    expect(items.map((li) => li.getAttribute("data-tier"))).toEqual(["primary", "primary", "primary", "secondary", "secondary", "secondary"]);
    expect(items[0]).toHaveTextContent("Shoulder (primary)");
    expect(items[0]).toHaveAttribute("title", "Shoulder: primary body part");
    expect(items[2]).toHaveTextContent("Elbow (primary)");
    expect(items[3]).toHaveTextContent("Forearm and wrist (secondary)");
    expect(within(parts).queryByText(/Whole body/)).not.toBeInTheDocument();
    expect(items[0]!.className).toContain("bg-primary ");
    expect(items[3]!.className).toContain("bg-primary-soft");
    expect(parts.textContent).not.toMatch(/very high|moderate|\blow\b/i);
    // No sentence under the chips (trim of 2026-12-03); the tier words stay for assistive technology.
    expect(screen.queryByText(/Body parts come from the knowledge-base entry/)).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("says Not recognised yet for an unmatched activity and lets the athlete pick from the knowledge base", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn();
    render(<KbChips canonicalId={null} nameRaw="red-ball footwork" kb={state()} onPick={onPick} />);

    expect(screen.getByText(NOT_RECOGNISED_YET)).toBeInTheDocument();
    // The paragraph on what "not recognised" affects moved to /science (trim of 2026-12-03).
    expect(screen.queryByTestId("not-recognised-effect")).toBeNull();
    expect(screen.queryByText(/It is kept with the session/)).toBeNull();
    await user.click(screen.getByRole("button", { name: PICKER_TITLE }));
    const dialog = screen.getByRole("dialog", { name: PICKER_TITLE });
    await user.click(await within(dialog).findByRole("button", { name: /Tennis footwork drill/ }));
    expect(onPick).toHaveBeenCalledWith(expect.objectContaining({ id: "tennis_footwork_drill" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("reserves one row while the list loads, and renders nothing for an id the list does not know", () => {
    const { rerender } = render(<KbChips canonicalId="back_squat" nameRaw="squats" kb={state({ data: null, loading: true })} />);
    const placeholder = screen.getByTestId("kb-chips");
    expect(placeholder).toHaveAttribute("aria-busy", "true");
    expect(placeholder).toBeEmptyDOMElement();
    expect(placeholder.className).toContain("min-h-7");

    rerender(<KbChips canonicalId="back_squat" nameRaw="squats" kb={state()} />);
    expect(screen.getByRole("list", { name: "Back squat: movements" })).toHaveTextContent("Squat");

    rerender(<KbChips canonicalId="made_up_id" nameRaw="x" kb={state()} />);
    expect(screen.getByTestId("kb-chips")).toBeEmptyDOMElement();
    expect(kbEntry(KB_ACTIVITIES_FIXTURE, "made_up_id")).toBeNull();
    expect(kbEntry(null, "back_squat")).toBeNull();

    rerender(<KbChips canonicalId="back_squat" nameRaw="squats" kb={state({ data: null, error: "offline" })} />);
    expect(screen.getByTestId("kb-chips")).toBeEmptyDOMElement();
  });
});
