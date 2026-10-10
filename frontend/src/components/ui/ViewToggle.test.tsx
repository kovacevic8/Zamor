import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { ViewToggle } from "./ViewToggle";

describe("ViewToggle", () => {
  it("is a 44px tablist with Simple and Detailed tabs and marks the selected one", async () => {
    const onChange = vi.fn();
    render(<ViewToggle mode="simple" onChange={onChange} panelId="panel" />);

    const tablist = screen.getByRole("tablist", { name: "View" });
    expect(tablist.className).toContain("h-11");
    const simple = screen.getByRole("tab", { name: "Simple" });
    const detailed = screen.getByRole("tab", { name: "Detailed" });
    expect(simple).toHaveAttribute("aria-selected", "true");
    expect(detailed).toHaveAttribute("aria-selected", "false");
    expect(simple).toHaveAttribute("aria-controls", "panel");
    expect(simple).toHaveAttribute("tabindex", "0");
    expect(detailed).toHaveAttribute("tabindex", "-1");

    const user = userEvent.setup();
    await user.click(detailed);
    expect(onChange).toHaveBeenCalledWith("detailed");
  });

  it("moves with the arrow keys, Home and End", async () => {
    const onChange = vi.fn();
    render(<ViewToggle mode="simple" onChange={onChange} />);
    const user = userEvent.setup();
    screen.getByRole("tab", { name: "Simple" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenLastCalledWith("detailed");
    await user.keyboard("{ArrowLeft}");
    expect(onChange).toHaveBeenLastCalledWith("detailed"); // wraps from simple
    await user.keyboard("{End}");
    expect(onChange).toHaveBeenLastCalledWith("detailed");
    await user.keyboard("{Home}");
    expect(onChange).toHaveBeenLastCalledWith("simple");
  });

  it("has no axe violations", async () => {
    const { container } = render(
      <>
        <ViewToggle mode="detailed" onChange={vi.fn()} panelId="panel" />
        <div id="panel" role="tabpanel" aria-label="Detailed view" />
      </>,
    );
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
