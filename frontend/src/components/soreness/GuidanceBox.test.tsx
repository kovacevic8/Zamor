import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { runAxe } from "@/test/axe";
import { GUIDANCE_MESSAGE_FIXTURE } from "@/test/phase3Fixtures";
import { GuidanceBox } from "./GuidanceBox";

describe("GuidanceBox", () => {
  it("renders the API's message verbatim as a status with the reasons in plain words", async () => {
    const { container } = render(
      <GuidanceBox guidance={{ show: true, reasons: ["severe", "persistent"], message: GUIDANCE_MESSAGE_FIXTURE }} regionName="Shoulder" />,
    );
    const box = screen.getByRole("status");
    expect(box).toHaveTextContent("Shoulder");
    expect(screen.getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(screen.getByTestId("guidance-reasons")).toHaveTextContent("Shown because of severe pain and pain on 3 or more consecutive days.");
    expect(box.className).toContain("bg-primary-soft");
    expect(box.className).not.toMatch(/error/);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("renders nothing when the API says not to show it or sends no message", () => {
    const { container, rerender } = render(<GuidanceBox guidance={{ show: false, reasons: [], message: null }} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<GuidanceBox guidance={{ show: true, reasons: ["severe"], message: null }} />);
    expect(container).toBeEmptyDOMElement();
  });
});
