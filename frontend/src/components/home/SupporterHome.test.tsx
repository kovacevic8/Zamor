/**
 * Phase 7b AC7b.12 (unit side): the supporter home lists the athletes who share with the caller
 * (role, categories, end date), invitations, the caller's teams, restriction summaries addressed
 * to a staff account, the weekly overview (staff) or the guardian page (parents), and a link to
 * the account's own log. The bottom navigation leads with Home for supporters and keeps the +;
 * athletes keep Today, Body, Trends and History. `/you` lets an adult change how they use Zamor.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import { navigationMock, resetNavigation, setPathname } from "@/test/navigation";
import { BANNED_WORDING } from "@/test/wording";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { BottomNav, LOG_SESSION_LABEL } from "@/components/layout/BottomNav";
import { PrimaryUseSetting } from "@/components/you/PrimaryUseSetting";
import { listReceivedSummaries, updateProfile } from "@/lib/api/endpoints";
import { PRIMARY_USE_ADULTS_ONLY } from "@/lib/auth/copy";
import { resetFixtureState, setFixtureMinor, setFixturePrimaryUse } from "@/test/fixtureEndpoints";
import { SupporterHome } from "./SupporterHome";

function withShell(node: React.ReactNode) {
  return render(
    <AthleteProvider>
      <main>{node}</main>
    </AthleteProvider>,
  );
}

describe("SupporterHome", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/home");
    resetFixtureState();
    setFixturePrimaryUse("staff");
  });

  it("shows my athletes, invitations, my teams, summaries for me, the weekly overview and my own log", async () => {
    const { container } = withShell(<SupporterHome />);
    expect(await screen.findByRole("heading", { level: 1, name: "Hi, Sam" })).toBeInTheDocument();
    const athletes = await screen.findAllByTestId("home-athlete");
    expect(athletes[0]).toHaveTextContent("Mia");
    expect(athletes[0]).toHaveTextContent("Coach");
    expect(athletes[0]).toHaveAttribute("href", expect.stringMatching(/^\/shared\//));
    expect(await screen.findByTestId("home-team-invitations")).toHaveTextContent("1 team invitation waiting");
    expect(within(await screen.findByRole("list", { name: "Your teams" })).getByRole("link", { name: /Riverside U18/ })).toBeInTheDocument();
    expect(await screen.findByTestId("home-summary")).toHaveTextContent("No overhead serving");
    expect(screen.getByRole("link", { name: "Open the weekly overview" })).toHaveAttribute("href", "/coach/digest");
    expect(screen.getByTestId("home-own-log")).toHaveAttribute("href", "/today#log");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("points a parent or guardian at the guardian page and asks for no restriction summaries", async () => {
    setFixturePrimaryUse("guardian");
    withShell(<SupporterHome />);
    expect(await screen.findByRole("link", { name: "Your linked athletes" })).toHaveAttribute("href", "/guardian");
    await screen.findAllByTestId("home-athlete");
    expect(listReceivedSummaries).not.toHaveBeenCalled();
  });
});

describe("BottomNav by primary_use", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("leads with Home for a supporter and keeps Today and the + for their own log", async () => {
    setFixturePrimaryUse("staff");
    setPathname("/home");
    render(
      <AthleteProvider>
        <BottomNav />
      </AthleteProvider>,
    );
    const nav = screen.getByRole("navigation", { name: "Primary" });
    // 2026-12-04: the + is a button that opens the log dock (it was a link); same slots, same order.
    await waitFor(() => expect([...nav.querySelectorAll("a, button")].map((slot) => slot.textContent || slot.getAttribute("aria-label"))).toEqual(["Home", "Today", LOG_SESSION_LABEL, "Teams", "History", "Ask Zamor"]));
    expect(within(nav).getByRole("button", { name: LOG_SESSION_LABEL })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  });

  it("keeps the athlete navigation for an athlete", async () => {
    setPathname("/today");
    render(
      <AthleteProvider>
        <BottomNav />
      </AthleteProvider>,
    );
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect([...screen.getByRole("navigation", { name: "Primary" }).querySelectorAll("a, button")].map((slot) => slot.textContent || slot.getAttribute("aria-label"))).toEqual([
      "Today",
      "Body",
      LOG_SESSION_LABEL,
      "Trends",
      "History",
      "Ask Zamor",
    ]);
  });
});

describe("PrimaryUseSetting (/you)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("changes how an adult uses Zamor through PATCH /auth/profile", async () => {
    const user = userEvent.setup();
    withShell(<PrimaryUseSetting />);
    const group = await screen.findByRole("radiogroup", { name: "How will you use Zamor?" });
    expect(within(group).getByRole("radio", { name: "As an athlete" })).toHaveAttribute("aria-checked", "true");
    await user.click(within(group).getByRole("radio", { name: "As a coach or staff member" }));
    expect(updateProfile).toHaveBeenCalledWith({ primary_use: "staff" });
    await waitFor(() => expect(within(group).getByRole("radio", { name: "As a coach or staff member" })).toHaveAttribute("aria-checked", "true"));
  });

  it("is not offered under 18", async () => {
    setFixtureMinor(true);
    withShell(<PrimaryUseSetting />);
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.queryByTestId("primary-use-setting")).toBeNull();
    expect(PRIMARY_USE_ADULTS_ONLY).toMatch(/18 or over/);
  });
});
