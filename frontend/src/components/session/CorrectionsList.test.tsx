import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { CorrectionOut } from "@/lib/api/types";
import { CorrectionsList } from "./CorrectionsList";

function correction(overrides: Partial<CorrectionOut>): CorrectionOut {
  return {
    id: "c1",
    activity_id: "a1",
    activity_position: 0,
    field: "duration_min",
    before: 45,
    after: 50,
    created_at: "2026-09-28T10:05:00Z",
    ...overrides,
  };
}

describe("CorrectionsList", () => {
  it("shows an empty message when there are no corrections", () => {
    render(<CorrectionsList corrections={[]} />);
    expect(screen.getByText("No corrections yet.")).toBeInTheDocument();
  });

  it("labels the field in plain words and keeps the API name only in data-field", () => {
    render(
      <CorrectionsList
        corrections={[
          correction({ id: "c1", field: "duration_min", before: 45, after: 50 }),
          correction({ id: "c2", field: "load_kg", before: null, after: 60, activity_position: 1 }),
          correction({ id: "c3", field: "canonical_id", before: "back_squat", after: null }),
        ]}
      />,
    );

    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Activity 1 Duration (min) 45 -> 50");
    expect(items[1]).toHaveTextContent("Activity 2 Weight lifted (kg) empty -> 60");
    expect(items[2]).toHaveTextContent("Activity 1 Matched activity back_squat -> empty");
    expect(screen.getByText("Duration (min)")).toHaveAttribute("data-field", "duration_min");
    expect(screen.getByText("Weight lifted (kg)")).toHaveAttribute("data-field", "load_kg");
    // Never "load" on screen (AC1.11): the raw field name lives only in data-field, never in a
    // title attribute (which would surface as a hover tooltip).
    expect(screen.queryByTitle("load_kg")).not.toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Corrections" }).textContent).not.toMatch(/load/i);
  });

  it("falls back to a readable name for a field the client does not know", () => {
    render(<CorrectionsList corrections={[correction({ field: "some_new_field", before: 1, after: 2 })]} />);
    expect(screen.getByText("Some new field")).toHaveAttribute("data-field", "some_new_field");
  });
});
