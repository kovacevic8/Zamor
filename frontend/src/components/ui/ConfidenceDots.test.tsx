import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ConfidenceDots } from "./ConfidenceDots";

function filledDots(container: HTMLElement): number {
  return [...container.querySelectorAll("[aria-hidden='true']")].filter((dot) => dot.className.includes("bg-muted")).length;
}

describe("ConfidenceDots", () => {
  it("fills one, two or three dots by level and names the level for assistive tech", () => {
    const { container, rerender } = render(<ConfidenceDots value={0.9} />);
    expect(filledDots(container)).toBe(3);
    expect(screen.getByText("High confidence")).toHaveClass("sr-only");
    expect(screen.getByTestId("confidence-dots")).toHaveAttribute("title", "Confidence 90% (High)");

    rerender(<ConfidenceDots value={0.6} />);
    expect(filledDots(container)).toBe(2);
    expect(screen.getByText("Medium confidence")).toBeInTheDocument();

    rerender(<ConfidenceDots value={0.2} />);
    expect(filledDots(container)).toBe(1);
    expect(screen.getByText("Low confidence")).toBeInTheDocument();
  });

  it("reads 'Confidence not available' with no filled dot when there is no confidence", () => {
    const { container } = render(<ConfidenceDots value={null} />);
    expect(filledDots(container)).toBe(0);
    expect(screen.getByText("Confidence not available")).toBeInTheDocument();
  });
});
