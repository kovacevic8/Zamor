import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { runAxe } from "@/test/axe";
import { SAFETY_NOTES_FIXTURE } from "@/test/phase3Fixtures";
import { BANNED_WORDING } from "@/test/wording";
import { SafetyNote } from "./SafetyNote";

const HEAD = SAFETY_NOTES_FIXTURE.items.find((item) => item.id === "head_knock")!;
const EXERTION = SAFETY_NOTES_FIXTURE.items.find((item) => item.id === "exertion_symptoms")!;

describe("SafetyNote", () => {
  it("shows a note at once with the API's title and text, verbatim, in neutral ink", async () => {
    const { container } = render(<SafetyNote note={HEAD} />);
    const note = screen.getByRole("note", { name: "A knock to the head" });
    expect(note).toHaveAttribute("data-testid", "safety-note-head_knock");
    expect(screen.getByTestId("safety-note-text").textContent).toBe(HEAD.text);
    // Title and text, nothing added by the client.
    expect(note.textContent).toBe(`${HEAD.title}${HEAD.text}`);
    expect(container.querySelector("details")).toBeNull();
    // Not an alert, not a live region, no alarm colour.
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(note.className).not.toMatch(/error|red|danger|warning/);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("collapsed, is a disclosure named by the API's title that opens to the verbatim text", async () => {
    const user = userEvent.setup();
    const { container } = render(<SafetyNote note={EXERTION} collapsed />);
    const details = screen.getByTestId("safety-note-exertion_symptoms");
    expect(details.tagName).toBe("DETAILS");
    expect(details).not.toHaveAttribute("open");
    const summary = details.querySelector("summary")!;
    expect(summary.textContent).toBe("Symptoms during exercise");
    // A 44px target.
    expect(summary.className).toContain("min-h-11");
    expect(screen.getByTestId("safety-note-text").textContent).toBe(EXERTION.text);
    expect(details.textContent).toBe(`${EXERTION.title}${EXERTION.text}`);
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(summary);
    expect(details).toHaveAttribute("open");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("renders whatever the API sends: a changed title or text is shown as sent", () => {
    render(<SafetyNote note={{ id: "head_knock", title: "A new title", text: "A new text from the server.", shown_when: "area_head" }} />);
    expect(screen.getByRole("note", { name: "A new title" })).toBeInTheDocument();
    expect(screen.getByTestId("safety-note-text").textContent).toBe("A new text from the server.");
  });

  it("the server's two notes pass the client's wording rule as they are", () => {
    for (const note of SAFETY_NOTES_FIXTURE.items) {
      expect(note.title).not.toMatch(BANNED_WORDING);
      expect(note.text).not.toMatch(BANNED_WORDING);
    }
  });
});
