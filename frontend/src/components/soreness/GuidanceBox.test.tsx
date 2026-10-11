import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { runAxe } from "@/test/axe";
import { GUIDANCE_MESSAGE_FIXTURE } from "@/test/phase3Fixtures";
import { GuidanceBox } from "./GuidanceBox";
import { GuidanceList, regionNamesOf, shownGuidanceRegions } from "./GuidanceList";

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

  it("is not a live region when it is a persistent copy", () => {
    render(<GuidanceBox guidance={{ show: true, reasons: ["severe"], message: GUIDANCE_MESSAGE_FIXTURE }} live={false} />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
  });
});

describe("GuidanceList", () => {
  const byRegion = {
    knee: { show: true, reasons: ["persistent" as const], message: GUIDANCE_MESSAGE_FIXTURE },
    quadriceps: { show: false, reasons: [], message: null },
    shoulder: { show: true, reasons: ["severe" as const], message: GUIDANCE_MESSAGE_FIXTURE },
  };

  it("renders one box per region the API says to show, with the region name and the message verbatim", async () => {
    const { container } = render(<GuidanceList guidanceByRegion={byRegion} names={{ shoulder: "Shoulder (API name)" }} />);
    const boxes = screen.getAllByTestId("guidance-box");
    expect(boxes).toHaveLength(2);
    expect(boxes[0]).toHaveTextContent("Knee (incl. patellar tendon)");
    expect(boxes[1]).toHaveTextContent("Shoulder (API name)");
    for (const box of boxes) expect(box).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("filters to one region, and renders nothing when none shows", () => {
    const { container, rerender } = render(<GuidanceList guidanceByRegion={byRegion} regionId="shoulder" />);
    expect(screen.getAllByTestId("guidance-box")).toHaveLength(1);
    rerender(<GuidanceList guidanceByRegion={byRegion} regionId="quadriceps" />);
    expect(container).toBeEmptyDOMElement();
    rerender(<GuidanceList guidanceByRegion={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("puts a lead-in before the boxes only when one is shown, leaving the message verbatim", () => {
    const lead = "They logged pain that has been severe or lasted several days.";
    const { container, rerender } = render(<GuidanceList guidanceByRegion={byRegion} leadIn={lead} />);
    expect(screen.getByTestId("guidance-lead-in")).toHaveTextContent(lead);
    for (const message of screen.getAllByTestId("guidance-message")) expect(message).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
    rerender(<GuidanceList guidanceByRegion={byRegion} regionId="quadriceps" leadIn={lead} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("lists the shown regions and maps entries to their names", () => {
    expect(shownGuidanceRegions(byRegion)).toEqual(["knee", "shoulder"]);
    expect(shownGuidanceRegions(undefined)).toEqual([]);
    expect(regionNamesOf([{ region_id: "knee", region_name: "Knee" }])).toEqual({ knee: "Knee" });
  });
});
