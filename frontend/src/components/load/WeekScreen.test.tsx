import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { mondayOf } from "@/lib/load/week";
import { navigationMock, resetNavigation, router, setPathname, setSearch } from "@/test/navigation";
import { runAxe } from "@/test/axe";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { EXPLAIN_TITLE } from "./ExplainPanel";
import { EXPLAIN_BUTTON_LABEL } from "./LoadStat";
import { STALE_MESSAGE } from "./StaleNotice";
import { WeekScreen } from "./WeekScreen";

describe("WeekScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/week");
  });

  it("replaces the URL with Monday of the current week when ?start= is missing", async () => {
    setSearch("");
    render(<WeekScreen />);

    expect(screen.getByRole("heading", { level: 1, name: "Week" })).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Fetching this week" })).toBeInTheDocument();
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith(`/week?start=${mondayOf(new Date())}`));
  });

  it("renders the fixture week with the strip, the summary and week navigation", async () => {
    setSearch("start=2026-10-05");
    render(<WeekScreen />);

    expect(await screen.findByText("Estimated weekly total")).toBeInTheDocument();
    expect(screen.getByTestId("week-range")).toHaveTextContent("Mon 5 Oct – Sun 11 Oct 2026");
    expect(screen.getByRole("link", { name: "Previous week" })).toHaveAttribute("href", "/week?start=2026-09-28");
    expect(screen.getByRole("link", { name: "Next week" })).toHaveAttribute("href", "/week?start=2026-10-12");
    expect(screen.getAllByTestId("day-value").map((el) => el.textContent)).toEqual(["360", "–", "630", "–", "–", "375", "–"]);
    expect(screen.getByText("3 of 7 days logged")).toBeInTheDocument();
    expect(screen.getByText("About 40% above your previous week.")).toBeInTheDocument();
    expect(screen.getByText("Knowledge base version 0.1.0 · Engine version 0.2.2")).toBeInTheDocument();
    expect(screen.getAllByText("Reported by you")).toHaveLength(5);
    expect(screen.queryByText(STALE_MESSAGE)).not.toBeInTheDocument();
  });

  it("shows the selected day's detail and a link to log on empty days", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<WeekScreen />);
    await screen.findByText("Estimated weekly total");

    await user.click(screen.getByRole("button", { name: "Wed 7 Oct: 630 AU estimated, 1 session" }));
    expect(screen.getByRole("status")).toHaveTextContent("Wed 7 Oct: 630 AU estimated · 1 session");

    await user.click(screen.getByRole("button", { name: "Thu 8 Oct: not logged" }));
    expect(screen.getByRole("status")).toHaveTextContent("Thu 8 Oct: nothing logged.");
    expect(within(screen.getByRole("status")).getByRole("link", { name: "Log a session" })).toHaveAttribute("href", "/today");
  });

  it("opens How was this calculated? for the weekly total (AC2.4)", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    render(<WeekScreen />);
    await screen.findByText("Estimated weekly total");

    await user.click(screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL })[0]!);
    const dialog = screen.getByRole("dialog", { name: EXPLAIN_TITLE });
    expect(within(dialog).getByText("Weekly total")).toBeInTheDocument();
    expect(within(dialog).getByText(/Session load = duration \(minutes\) x session RPE/)).toBeInTheDocument();
    expect(within(dialog).getByTestId("explain-versions")).toHaveTextContent("Knowledge base version 0.1.0 · Engine version 0.2.2");
    expect(within(dialog).getByText("3 of 7 days logged. Days with nothing logged count as 0.")).toBeInTheDocument();
    expect(
      within(dialog).getByText(
        "The confidence shown is for the knowledge-base matching of this week's activities. Session loads use the durations and RPEs you logged.",
      ),
    ).toBeInTheDocument();
    expect(within(dialog).getByText("red-ball footwork")).toBeInTheDocument();

    // The sessions behind the number, each linking to its detail screen.
    const sessions = within(dialog).getByRole("list", { name: "Sessions this week" });
    const links = within(sessions).getAllByRole("link");
    expect(links).toHaveLength(3);
    expect(links[0]).toHaveTextContent("Mon 5 Oct · Tennis");
    expect(links[0]).toHaveAttribute("href", "/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a01");
    expect(within(sessions).getAllByRole("listitem")[1]).toHaveTextContent(
      "630 AU estimated · medium confidence · Reported by you · 1 not matched",
    );
  });

  it("shows the stale notice and recomputes", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-09-21");
    render(<WeekScreen />);

    expect(await screen.findByText(STALE_MESSAGE)).toBeInTheDocument();
    expect(screen.getByText("2 sessions will be refreshed.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Recompute" }));
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "Recompute" })).toBeEnabled());
    expect(screen.getByText("Estimated weekly total")).toBeInTheDocument();
  });

  it("has no axe violations with the fixture week, including the open explanation", async () => {
    const user = userEvent.setup();
    setSearch("start=2026-10-05");
    const { container } = render(
      <main>
        <WeekScreen />
      </main>,
    );
    await screen.findByText("Estimated weekly total");
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(screen.getAllByRole("button", { name: EXPLAIN_BUTTON_LABEL })[1]!);
    await screen.findByRole("dialog");
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("has no axe violations for an empty week", async () => {
    setSearch("start=2026-09-28");
    const { container } = render(
      <main>
        <WeekScreen />
      </main>,
    );
    expect(await screen.findByText("0 of 7 days logged")).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });
});
