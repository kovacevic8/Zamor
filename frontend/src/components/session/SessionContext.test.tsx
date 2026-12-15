import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SESSION_CONTEXT_LABEL } from "@/lib/session/context";
import { runAxe } from "@/test/axe";
import { BANNED_WORDING } from "@/test/wording";
import { SessionContext } from "./SessionContext";

const NOTHING = { temperature_band: null, humidity_band: null, indoor: null, hours_since_previous_session: null, avg_hr_pct_of_max: null };

describe("SessionContext (beside effort and load)", () => {
  it("lists the conditions tag, the hours since the previous session and the average heart rate", async () => {
    const { container } = render(
      <main>
        <SessionContext session={{ temperature_band: "hot", humidity_band: "high", indoor: false, hours_since_previous_session: 18.2, avg_hr_pct_of_max: 78 }} />
      </main>,
    );
    const list = screen.getByRole("list", { name: SESSION_CONTEXT_LABEL });
    expect(within(list).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "Hot · humid · outdoors",
      "18 h after your previous session",
      "Average heart rate: 78% of your entered maximum",
    ]);
    // Descriptions only: no multiplier, zone, level or advice.
    expect(list.textContent).not.toMatch(/zone|×|multipl|drink|careful|too |high load|low load/i);
    expect(list.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("shows only what the session carries", () => {
    render(<SessionContext session={{ ...NOTHING, indoor: true }} />);
    expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Indoors"]);
  });

  it("renders nothing when the session carries none of it (fields absent from an older API included)", () => {
    const { container, rerender } = render(<SessionContext session={NOTHING} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<SessionContext session={{ temperature_band: null, humidity_band: null, indoor: null }} />);
    expect(container).toBeEmptyDOMElement();
  });
});
