import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ConfidenceBadge, confidenceLabel } from "./ConfidenceBadge";

describe("confidenceLabel", () => {
  it("uses the README thresholds", () => {
    expect(confidenceLabel(1)).toBe("High");
    expect(confidenceLabel(0.8)).toBe("High");
    expect(confidenceLabel(0.79)).toBe("Medium");
    expect(confidenceLabel(0.5)).toBe("Medium");
    expect(confidenceLabel(0.49)).toBe("Low");
    expect(confidenceLabel(0)).toBe("Low");
  });
});

describe("ConfidenceBadge", () => {
  it("always shows the level as a word and exposes the number", () => {
    render(<ConfidenceBadge value={0.75} />);

    expect(screen.getByText("Medium confidence")).toBeInTheDocument();
    expect(screen.getByText("Confidence 75% (Medium)")).toHaveClass("sr-only");
    expect(screen.getByTitle("Confidence 75% (Medium)")).toBeInTheDocument();
  });

  it("clamps out-of-range values", () => {
    render(<ConfidenceBadge value={1.4} />);
    expect(screen.getByTitle("Confidence 100% (High)")).toBeInTheDocument();
  });
});
