import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { AreaGuidance, SorenessGuidance } from "@/lib/phase3/types";
import { runAxe } from "@/test/axe";
import { GUIDANCE_MESSAGE_FIXTURE, REASON_TEXT_FIXTURE, guidanceFor } from "@/test/phase3Fixtures";
import { BANNED_WORDING } from "@/test/wording";
import { GuidanceBox } from "./GuidanceBox";
import { GuidanceList, shownGuidance } from "./GuidanceList";

const NONE: SorenessGuidance = guidanceFor([]);

function row(area: string, area_name: string, side: AreaGuidance["side"], codes: string[]): AreaGuidance {
  return { ...guidanceFor(codes), area, area_name, side };
}

describe("GuidanceBox", () => {
  it("renders the API's message verbatim as a status, with every reason in the API's own words", async () => {
    const guidance = guidanceFor(["changed_training", "flag:swelling", "rated_high"]);
    const { container } = render(<GuidanceBox guidance={guidance} regionName="Shoulder, right" />);
    const box = screen.getByRole("status");
    expect(box).toHaveTextContent("Shoulder, right");
    expect(screen.getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
    const reasons = screen.getByTestId("guidance-reasons");
    expect(reasons).toHaveTextContent("Shown because:");
    const items = within(reasons).getAllByRole("listitem");
    // One list item per reason, in the API's order, each exactly its text.
    expect(items.map((item) => item.textContent)).toEqual([
      "You said it stopped or changed your training.",
      "You ticked: swollen.",
      "You rated it 7 or more.",
    ]);
    expect(items.map((item) => item.getAttribute("data-reason-code"))).toEqual(["changed_training", "flag:swelling", "rated_high"]);
    // An info tint, never an error colour.
    expect(box.className).toContain("bg-primary-soft");
    expect(box.className).not.toMatch(/error|red|danger/);
    expect(box.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("renders each of the backend's reason texts verbatim, and a text it has never seen as sent", () => {
    const codes = Object.keys(REASON_TEXT_FIXTURE);
    const { unmount } = render(<GuidanceBox guidance={guidanceFor(codes)} />);
    expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual(Object.values(REASON_TEXT_FIXTURE));
    for (const text of Object.values(REASON_TEXT_FIXTURE)) expect(text).not.toMatch(BANNED_WORDING);
    unmount();

    // The words are the API's: nothing is looked up by code in the client.
    const unknown: SorenessGuidance = {
      show: true,
      reasons: ["symptom:fever"],
      reason_details: [{ code: "symptom:fever", text: "You ticked: a new sentence from the server." }],
      message: "A new fixed sentence from the server.",
    };
    render(<GuidanceBox guidance={unknown} />);
    expect(screen.getByTestId("guidance-message").textContent).toBe("A new fixed sentence from the server.");
    expect(screen.getByRole("listitem").textContent).toBe("You ticked: a new sentence from the server.");
    expect(screen.getByRole("listitem")).toHaveAttribute("data-reason-code", "symptom:fever");
  });

  it("renders nothing when the API says not to show it or sends no message", () => {
    const { container, rerender } = render(<GuidanceBox guidance={NONE} regionName="Knee" />);
    expect(container).toBeEmptyDOMElement();
    // `show: false` wins even if a message and reasons came along.
    rerender(<GuidanceBox guidance={{ ...guidanceFor(["rated_high"]), show: false }} regionName="Knee" />);
    expect(container).toBeEmptyDOMElement();
    rerender(<GuidanceBox guidance={{ ...guidanceFor(["rated_high"]), message: null }} regionName="Knee" />);
    expect(container).toBeEmptyDOMElement();
    rerender(<GuidanceBox guidance={{ ...guidanceFor(["rated_high"]), message: "" }} regionName="Knee" />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows the message without a reasons block when the API sends no reason texts", () => {
    // What the component does today: `show` and `message` decide; an empty or missing
    // `reason_details` leaves out the "Shown because" block, and reason codes are never printed.
    const { rerender } = render(<GuidanceBox guidance={{ show: true, reasons: ["rated_high"], reason_details: [], message: GUIDANCE_MESSAGE_FIXTURE }} />);
    expect(screen.getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
    expect(screen.queryByTestId("guidance-reasons")).not.toBeInTheDocument();
    expect(screen.getByTestId("guidance-box")).not.toHaveTextContent("Shown because");
    expect(screen.getByTestId("guidance-box")).not.toHaveTextContent("rated_high");
    rerender(<GuidanceBox guidance={{ show: true, reasons: ["rated_high"], message: GUIDANCE_MESSAGE_FIXTURE }} />);
    expect(screen.getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
    expect(screen.queryByTestId("guidance-reasons")).not.toBeInTheDocument();
  });

  it("is not a live region when it is a persistent copy", () => {
    render(<GuidanceBox guidance={guidanceFor(["rated_high"])} live={false} />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByTestId("guidance-message")).toHaveTextContent(GUIDANCE_MESSAGE_FIXTURE);
  });
});

describe("GuidanceList", () => {
  const byArea: AreaGuidance[] = [
    row("shoulder", "Shoulder", null, ["rated_high"]),
    row("thigh", "Thigh", null, []),
    row("knee", "Knee", "left", ["several_days"]),
    row("knee", "Knee", "right", ["flag:swelling", "rated_high"]),
    row("lumbosacral", "Lower back", "centre", ["over_three_weeks"]),
    row("ankle", "Ankle", "both", ["changed_training"]),
  ];

  it("renders one box per area and side the API says to show, titled with the API's area name and the side", async () => {
    const { container } = render(<GuidanceList guidanceByArea={byArea} />);
    const boxes = screen.getAllByTestId("guidance-box");
    // The API's order; the thigh row (`show: false`) has no box; the two knees are two boxes.
    expect(boxes.map((box) => box.querySelector("p")?.textContent)).toEqual(["Shoulder", "Knee, left", "Knee, right", "Lower back, centre", "Ankle, both sides"]);
    for (const box of boxes) expect(within(box).getByTestId("guidance-message").textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
    // Each side carries its own reasons.
    expect(within(boxes[1]!).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Logged on 3 or more days this week."]);
    expect(within(boxes[2]!).getAllByRole("listitem").map((item) => item.textContent)).toEqual(["You ticked: swollen.", "You rated it 7 or more."]);
    expect(screen.getByTestId("soreness-guidance")).not.toHaveTextContent("Thigh");
    // Persistent copies: not announced again when the list reloads.
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("uses the area name the API sends, not one of its own", () => {
    render(<GuidanceList guidanceByArea={[row("knee", "Knee (API name)", "left", ["rated_high"])]} />);
    expect(screen.getByTestId("guidance-box").querySelector("p")?.textContent).toBe("Knee (API name), left");
  });

  it("renders nothing when no row shows, or there are no rows", () => {
    const { container, rerender } = render(<GuidanceList guidanceByArea={[row("thigh", "Thigh", null, [])]} leadIn="A lead-in." />);
    expect(container).toBeEmptyDOMElement();
    rerender(<GuidanceList guidanceByArea={[]} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<GuidanceList guidanceByArea={null} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<GuidanceList guidanceByArea={undefined} />);
    expect(container).toBeEmptyDOMElement();
    // A row marked `show` without a message is not shown either.
    rerender(<GuidanceList guidanceByArea={[{ ...row("knee", "Knee", null, ["rated_high"]), message: null }]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("puts a lead-in before the boxes only when one is shown, leaving the message verbatim", () => {
    const lead = "From their own entries, with the reason for each.";
    render(<GuidanceList guidanceByArea={byArea} leadIn={lead} />);
    const list = screen.getByTestId("soreness-guidance");
    expect(screen.getByTestId("guidance-lead-in")).toHaveTextContent(lead);
    expect(list.firstElementChild).toBe(screen.getByTestId("guidance-lead-in"));
    for (const message of screen.getAllByTestId("guidance-message")) expect(message.textContent).toBe(GUIDANCE_MESSAGE_FIXTURE);
  });

  it("shownGuidance keeps the rows to show, in the API's order", () => {
    expect(shownGuidance(byArea).map((item) => [item.area, item.side])).toEqual([
      ["shoulder", null],
      ["knee", "left"],
      ["knee", "right"],
      ["lumbosacral", "centre"],
      ["ankle", "both"],
    ]);
    expect(shownGuidance(undefined)).toEqual([]);
    expect(shownGuidance(null)).toEqual([]);
  });
});
