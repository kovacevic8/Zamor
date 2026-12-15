import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { formatRatio } from "@/lib/load/format";
import { ESTIMATE_NOTE, METHODS, SCIENCE_LINK_LABEL, loadInfoLabel } from "@/lib/load/method";
import { runAxe } from "@/test/axe";
import { CompactLoadValue, EXPLAIN_BUTTON_LABEL, LoadStat } from "./LoadStat";

/**
 * Phase 7b (AC7b.13): a load number shows its label, value and AU without the word "Estimated",
 * and an info control that opens how it is worked out, its confidence and its source. These
 * replace the Phase 2 "always shows Estimated" assertions; the unit and confidence assertions
 * are unchanged.
 */
describe("LoadStat", () => {
  it("shows the label, the unit and what the number rests on, and never the word Estimated or a confidence word", () => {
    render(<LoadStat label="Weekly total" value={1365.4} confidence={0.62} basis="Stated: duration, effort rating." />);

    expect(screen.getByText("Weekly total")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("1,365 AU");
    // 2026-12-02: a statement of facts in place of the Low / Medium / High badge (DESIGN.md 16.10).
    expect(screen.getByTestId("load-stat-basis")).toHaveTextContent("Stated: duration, effort rating.");
    expect(screen.getByTestId("load-stat")).not.toHaveTextContent(/confidence/i);
    expect(screen.getByTestId("load-stat")).not.toHaveTextContent(/estimated/i);
    expect(screen.queryByRole("button", { name: EXPLAIN_BUTTON_LABEL })).not.toBeInTheDocument();
  });

  it("shows where the inputs came from when a source is given", () => {
    render(<LoadStat label="Session load" value={270} confidence={null} source="reported" />);
    expect(screen.getByText("Reported by you")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat")).not.toHaveTextContent(/confidence/i);
  });

  it("shows no statement when none applies, and a missing value reads Not available", () => {
    render(<LoadStat label="Session load" value={null} confidence={null} />);

    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("Not available");
    expect(screen.queryByTestId("load-stat-basis")).not.toBeInTheDocument();
    expect(screen.getByTestId("load-stat")).not.toHaveTextContent(/confidence/i);
  });

  it("accepts another formatter for ratios, still without Estimated", () => {
    render(<LoadStat label="Monotony" value={0.815} format={formatRatio} confidence={0.6} hint="How even the week was." />);

    expect(screen.getByText("Monotony")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat-value")).toHaveTextContent("0.8");
    expect(screen.getByText("How even the week was.")).toBeInTheDocument();
    expect(screen.getByTestId("load-stat")).not.toHaveTextContent(/estimated/i);
  });

  it("offers How was this calculated? when an explain handler is given", async () => {
    const user = userEvent.setup();
    const onExplain = vi.fn();
    render(<LoadStat label="Weekly total" value={100} confidence={0.9} onExplain={onExplain} />);

    const button = screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL });
    expect(button).toHaveAccessibleDescription("Weekly total");
    await user.click(button);
    expect(onExplain).toHaveBeenCalledTimes(1);
  });

  it("has an info control that opens the method in one sentence, the source and the Science link, from the keyboard too (AC7b.13)", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <LoadStat label="Weekly total" method={METHODS.weeklyTotal} value={1240} confidence="logged" source="reported" />
      </main>,
    );
    const info = screen.getByRole("button", { name: loadInfoLabel("Weekly total") });
    expect(info).toHaveAttribute("aria-expanded", "false");
    const panel = document.getElementById(info.getAttribute("aria-controls")!)!;
    expect(panel).not.toBeVisible();

    info.focus();
    await user.keyboard("{Enter}");
    expect(info).toHaveAttribute("aria-expanded", "true");
    expect(panel).toBeVisible();
    // 2026-12-03: two short sentences, no headings; the method in full is on the Science page.
    expect(panel).not.toHaveTextContent("How it's worked out");
    expect(panel).toHaveTextContent(METHODS.weeklyTotal);
    expect(info).toHaveAccessibleName("About Weekly total: how it is worked out, what it rests on and source");
    expect(panel).not.toHaveTextContent("What it rests on");
    expect(within(panel).queryByTestId("load-info-basis")).not.toBeInTheDocument();
    expect(panel).not.toHaveTextContent(/(low|medium|high) confidence/i);
    expect(panel).toHaveTextContent("Reported by you");
    expect(panel).toHaveTextContent(ESTIMATE_NOTE);
    // A number built from the log links to the session-load section.
    expect(within(panel).getByRole("link", { name: SCIENCE_LINK_LABEL })).toHaveAttribute("href", "/science#session-load");
    expect(await runAxe(container)).toHaveNoViolations();

    await user.keyboard("{Escape}");
    expect(info).toHaveAttribute("aria-expanded", "false");
    expect(info).toHaveFocus();
    expect(panel).not.toBeVisible();
  });
});

describe("CompactLoadValue", () => {
  it("prints the value in AU, or the given share, with no confidence dots and no Estimated", () => {
    const { rerender } = render(<CompactLoadValue value={412} confidence={0.6} />);
    expect(screen.getByTestId("compact-load-value")).toHaveTextContent("412 AU");
    expect(screen.getByTestId("compact-load-value")).not.toHaveTextContent(/confidence/i);
    rerender(<CompactLoadValue value={412} confidence={0.6} display="about 60%" />);
    expect(screen.getByTestId("compact-load-value")).toHaveTextContent(/^about 60%$/);
    expect(screen.getByTestId("compact-load-value")).not.toHaveTextContent(/estimated/i);
  });

  it("can carry its own info control with the method, the source and the Science link", async () => {
    const user = userEvent.setup();
    render(<CompactLoadValue value={412} confidence={0.6} info={{ name: "Quadriceps", method: METHODS.region, source: "ai_estimated" }} />);
    await user.click(screen.getByRole("button", { name: loadInfoLabel("Quadriceps") }));
    const panel = screen.getByTestId("load-info-panel");
    expect(panel).toHaveTextContent(METHODS.region);
    expect(panel).toHaveTextContent(ESTIMATE_NOTE);
    expect(within(panel).getByRole("link", { name: SCIENCE_LINK_LABEL })).toHaveAttribute("href", "/science#body-regions");
    expect(panel).not.toHaveTextContent(/(low|medium|high) confidence/i);
    expect(panel).toHaveTextContent("Filled in by AI");
  });
});
