import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { runAxe } from "@/test/axe";
import { COACH_FIXED_TEXTS } from "@/test/phase6Fixtures";
import { HelplineText } from "./HelplineText";

describe("HelplineText", () => {
  it("keeps every fixed text verbatim", () => {
    for (const text of Object.values(COACH_FIXED_TEXTS)) {
      const { container, unmount } = render(<HelplineText text={text} />);
      expect(container.textContent).toBe(text);
      unmount();
    }
  });

  it("links only exact helpline numbers", async () => {
    const { container } = render(<HelplineText text="Call 988 or 116 123. Not 9880, 1988 or 116 1234." />);
    const links = screen.getAllByRole("link");
    expect(links.map((link) => [link.getAttribute("aria-label"), link.getAttribute("href"), link.textContent])).toEqual([
      ["Call 988", "tel:988", "988"],
      ["Call Samaritans on 116 123", "tel:116123", "116 123"],
    ]);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("renders text without numbers as a plain paragraph", () => {
    render(<HelplineText text={COACH_FIXED_TEXTS.health} />);
    expect(screen.queryByRole("link")).toBeNull();
  });
});
