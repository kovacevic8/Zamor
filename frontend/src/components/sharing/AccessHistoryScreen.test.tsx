import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { BANNED_WORDING } from "@/test/wording";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getAccessLog } from "@/lib/api/endpoints";
import { HISTORY_EMPTY_TITLE } from "@/lib/sharing/copy";
import { resetFixtureState, setFixtureAccessLog } from "@/test/fixtureEndpoints";
import { ACCESS_LIST_LABEL, AccessHistoryScreen } from "./AccessHistoryScreen";

describe("AccessHistoryScreen", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/you/sharing/history");
    resetFixtureState();
  });

  it("lists who viewed what, newest first, with role, category and time", async () => {
    const { container } = render(
      <main>
        <AccessHistoryScreen />
      </main>,
    );
    const list = await screen.findByRole("list", { name: ACCESS_LIST_LABEL });
    const rows = within(list).getAllByTestId("access-row");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("Coach Kim");
    expect(rows[0]).toHaveTextContent("Coach · Load");
    expect(rows[0]).toHaveTextContent("9 Oct 2026");
    expect(rows[2]).toHaveTextContent("An account that no longer exists");
    expect(rows[2]).toHaveTextContent("Physio · Soreness and pain");
    expect(screen.getByRole("link", { name: /Back to Sharing/ })).toHaveAttribute("href", "/you/sharing");
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("has a plain empty state", async () => {
    setFixtureAccessLog([]);
    const { container } = render(
      <main>
        <AccessHistoryScreen />
      </main>,
    );
    expect(await screen.findByText(HISTORY_EMPTY_TITLE)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("pages with Show more", async () => {
    const user = userEvent.setup();
    setFixtureAccessLog(
      Array.from({ length: 60 }, (_, index) => ({
        id: `ac000000-0000-4000-8000-${String(index).padStart(12, "0")}`,
        viewer_display_name: "Coach Kim",
        role: "coach" as const,
        category: "load" as const,
        viewed_at: "2026-10-09T17:30:00Z",
      })),
    );
    render(<AccessHistoryScreen />);
    const list = await screen.findByRole("list", { name: ACCESS_LIST_LABEL });
    expect(within(list).getAllByTestId("access-row")).toHaveLength(50);
    await user.click(screen.getByRole("button", { name: "Show more" }));
    expect(getAccessLog).toHaveBeenLastCalledWith(50, 50);
    await waitFor(() => expect(within(list).getAllByTestId("access-row")).toHaveLength(60));
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });
});
