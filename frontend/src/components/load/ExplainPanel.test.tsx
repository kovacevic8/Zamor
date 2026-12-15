import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { explainSession } from "@/lib/load/explain";
import { SCIENCE_LINK_LABEL } from "@/lib/load/method";
import { SESSION_LOAD_EXPLANATION_FIXTURE } from "@/test/loadFixtures";
import { EXPLAIN_TITLE, ExplainPanel } from "./ExplainPanel";
import { EXPLAIN_BUTTON_LABEL, LoadStat } from "./LoadStat";

/** A LoadStat whose explain button opens the panel, as the screens do. */
function Harness() {
  const [open, setOpen] = useState(false);
  return (
    <main>
      <LoadStat label="Session load" value={630} confidence={0.66} onExplain={() => setOpen(true)} />
      <ExplainPanel
        open={open}
        content={explainSession(SESSION_LOAD_EXPLANATION_FIXTURE)}
        onClose={() => setOpen(false)}
      />
    </main>
  );
}

describe("ExplainPanel", () => {
  it("opens from a LoadStat and lists activities, the rule in one line, versions and the Science link", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));

    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(within(dialog).getByText("This session")).toBeInTheDocument();

    // Activities: raw name, matched name, factors, assumptions; unmapped reason.
    expect(within(dialog).getByText("side to side 20 min hard")).toBeInTheDocument();
    expect(within(dialog).getByText("Matched to Side-to-side groundstroke drill")).toBeInTheDocument();
    expect(within(dialog).getByText("Amount: 20 minutes")).toBeInTheDocument();
    expect(within(dialog).getAllByText("Intensity: Hard (from what you logged), x1.3")).toHaveLength(2);
    expect(within(dialog).getByText("Used the session RPE (7) as the intensity.")).toBeInTheDocument();
    // Once as an activity row, once under "Not included".
    expect(within(dialog).getAllByText("red-ball footwork")).toHaveLength(2);
    expect(within(dialog).getByText("Not matched: We couldn't match this to an activity we know.")).toBeInTheDocument();

    // The rule in one short line (2026-12-03) and the versions.
    expect(within(dialog).getByTestId("explain-rule")).toHaveTextContent("Session load = minutes × session RPE (0–10).");
    expect(within(dialog).queryByText("The rule")).not.toBeInTheDocument();
    expect(within(dialog).getByTestId("explain-versions")).toHaveTextContent(
      "Knowledge base version 0.1.0 · Engine version 0.2.4",
    );
    // The generic method sentences are on the Science page, one link away; a session with nothing missing lists no details.
    expect(within(dialog).queryByText("Knowledge-base weights are expert estimates, not measurements.")).not.toBeInTheDocument();
    expect(within(dialog).queryByText(/does not measure how accurate/)).not.toBeInTheDocument();
    expect(within(dialog).queryByTestId("explain-facts")).not.toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: SCIENCE_LINK_LABEL })).toHaveAttribute("href", "/science#session-load");
    expect(within(dialog).getByText("Medium confidence")).toBeInTheDocument();
    // The engine's own formula text, verbatim.
    expect(within(dialog).getByTestId("explain-formula")).toHaveTextContent(SESSION_LOAD_EXPLANATION_FIXTURE.formula);
    // A session explanation lists no sessions.
    expect(within(dialog).queryByRole("list", { name: "Sessions this week" })).not.toBeInTheDocument();
  });

  it("moves focus into the sheet, traps Tab, closes on Escape and restores focus", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    const opener = screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL });
    await user.click(opener);
    const dialog = screen.getByRole("dialog");
    const close = within(dialog).getByRole("button", { name: "Close" });
    expect(close).toHaveFocus();

    // Shift+Tab from the first focusable wraps to the last one (Done).
    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(within(dialog).getByRole("button", { name: "Done" })).toHaveFocus();
    await user.keyboard("{Tab}");
    expect(close).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it("closes with the Done button and the backdrop", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    await user.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: EXPLAIN_BUTTON_LABEL }));
    await user.click(screen.getByTestId("sheet-backdrop"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("renders nothing without content", () => {
    render(<ExplainPanel open content={null} onClose={() => undefined} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
