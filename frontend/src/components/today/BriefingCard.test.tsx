import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { formatSessionCount } from "@/lib/load/format";
import { runAxe } from "@/test/axe";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { BRIEFING_EMPTY, BRIEFING_LABEL, BRIEFING_LINK, BRIEFING_THIS_WEEK, BriefingCard, briefingLatest } from "./BriefingCard";

describe("BriefingCard", () => {
  it("states the week's sessions as a count and links to Trends", () => {
    render(<BriefingCard week={WEEKLY_LOAD_FIXTURE} />);
    const card = screen.getByRole("region", { name: BRIEFING_LABEL });
    expect(within(card).getByText(formatSessionCount(WEEKLY_LOAD_FIXTURE.sessions.length))).toBeInTheDocument();
    expect(card).toHaveTextContent(`3 sessions ${BRIEFING_THIS_WEEK}`);
    expect(card).toHaveTextContent(briefingLatest(WEEKLY_LOAD_FIXTURE) ?? "");
    expect(within(card).getByRole("link", { name: BRIEFING_LINK })).toHaveAttribute("href", "/trends");
  });

  it("carries no load number: those stay on the Overall load card with their info control", () => {
    const { container } = render(<BriefingCard week={WEEKLY_LOAD_FIXTURE} />);
    expect(container.querySelector("[data-load-number]")).toBeNull();
    expect(container.textContent).not.toMatch(/\bAU\b/);
    expect(container.textContent).not.toMatch(/estimated/i);
  });

  it("says so plainly when nothing is logged yet", () => {
    render(<BriefingCard week={{ ...WEEKLY_LOAD_FIXTURE, sessions: [], days_logged: 0 }} />);
    expect(screen.getByText(BRIEFING_EMPTY)).toBeInTheDocument();
    // One line, not two (2026-12-03).
    expect(screen.queryByText(/will show up here/)).not.toBeInTheDocument();
  });

  it("does not repeat the days logged: that is stated once, with the weekly total (2026-12-02)", () => {
    render(<BriefingCard week={WEEKLY_LOAD_FIXTURE} />);
    expect(screen.getByRole("region", { name: BRIEFING_LABEL }).textContent).not.toMatch(/\bdays?\b/);
  });

  it("is a plain tile (no photo since the handoff restyle) with no accessibility violations", async () => {
    const { container } = render(<BriefingCard week={WEEKLY_LOAD_FIXTURE} />);
    expect(container.querySelector("img")).toBeNull();
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
