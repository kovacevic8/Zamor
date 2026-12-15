/**
 * Phase 7b team screens on the fixture API: `/teams` (invitations to accept or decline, the
 * caller's teams, creating an organization, transition reports), `/teams/[id]` (roster by role,
 * an athlete member's limited view, manager actions, invitations and seasons) and the
 * transition report shown at once when the athlete leaves (AC7b.6, unit side). Adults only: a
 * minor sees one plain line and nothing is fetched. No banned wording, axe clean.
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
import { TeamSwitcher } from "@/components/layout/TeamSwitcher";
import { createOrganization, endMembership, inviteToTeam, listTeams, suspendMembership } from "@/lib/api/endpoints";
import { formatDate, formatInstantDate } from "@/lib/format";
import { ADULTS_ONLY_TEAMS, ATHLETE_ROSTER_NOTE, LEAVE_LABEL, ROSTER_NOTE } from "@/lib/teams/copy";
import { TEAM_IDS, TRANSITION_REPORT_FIXTURE, resetFixtureState, setFixtureMinor, setFixtureTeamRole } from "@/test/fixtureEndpoints";
import { TeamScreen } from "./TeamScreen";
import { TeamsScreen } from "./TeamsScreen";
import { TransitionReportView } from "./TransitionReport";

function withShell(node: React.ReactNode) {
  return render(
    <AthleteProvider>
      <main>{node}</main>
    </AthleteProvider>,
  );
}

describe("Teams (/teams)", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/teams");
    resetFixtureState();
  });

  it("lists my teams and the invitation waiting, and joining adds the team", async () => {
    const user = userEvent.setup();
    const { container } = withShell(<TeamsScreen />);
    const invitation = await screen.findByTestId("team-invitation");
    expect(invitation).toHaveTextContent("Jo invited you to join Harbour Seniors (Harbour Academy) as a coach.");
    expect(screen.getAllByTestId("team-row")).toHaveLength(1);
    expect(screen.getByTestId("team-row")).toHaveAttribute("href", `/teams/${TEAM_IDS.team}`);
    expect(screen.getByTestId("team-row")).toHaveTextContent("Riverside U18Riverside Club · Athlete");
    expect(await runAxe(container)).toHaveNoViolations();

    await user.click(within(invitation).getByRole("button", { name: "Join team" }));
    expect(await screen.findByTestId("teams-notice")).toHaveTextContent("You joined the team. It sees your name and role, nothing else.");
    await waitFor(() => expect(screen.getAllByTestId("team-row")).toHaveLength(2));
    expect(screen.queryByTestId("team-invitation")).toBeNull();
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("creates an organization with its first team; a name with contact details is refused in plain words", async () => {
    const user = userEvent.setup();
    withShell(<TeamsScreen />);
    await screen.findAllByTestId("team-row");
    await user.click(screen.getByRole("button", { name: "Create organization" }));
    expect(await screen.findByText("Enter a name.")).toBeInTheDocument();
    expect(createOrganization).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Organization name"), "kim@example.com");
    await user.click(screen.getByRole("button", { name: "Create organization" }));
    expect(await screen.findByText(/Names can't include contact details/)).toBeInTheDocument();

    await user.clear(screen.getByLabelText("Organization name"));
    await user.type(screen.getByLabelText("Organization name"), "Harbour Club");
    await user.type(screen.getByLabelText("First team name (optional)"), "Harbour U16");
    await user.click(screen.getByRole("button", { name: "Create organization" }));
    expect(await screen.findByTestId("teams-notice")).toHaveTextContent("Organization created.");
    expect(createOrganization).toHaveBeenLastCalledWith({ name: "Harbour Club", first_team_name: "Harbour U16" });
    await waitFor(() => expect(screen.getByRole("list", { name: "Your teams" })).toHaveTextContent("Harbour U16"));
    // Now an admin: the "Add a team" form appears.
    expect(await screen.findByRole("form", { name: "Add a team" })).toBeInTheDocument();
  });

  it("shows a minor one plain line and fetches nothing", async () => {
    setFixtureMinor(true);
    withShell(<TeamsScreen />);
    expect(await screen.findByText(ADULTS_ONLY_TEAMS)).toBeInTheDocument();
    expect(listTeams).not.toHaveBeenCalled();
  });
});

describe("One team (/teams/[id])", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname(`/teams/${TEAM_IDS.team}`);
    resetFixtureState();
  });

  it("shows an athlete member the staff and themselves only, with names, roles and statuses", async () => {
    const { container } = withShell(<TeamScreen teamId={TEAM_IDS.team} />);
    expect(await screen.findByRole("heading", { level: 1, name: "Riverside U18" })).toBeInTheDocument();
    expect(screen.getByText(ATHLETE_ROSTER_NOTE)).toBeInTheDocument();
    const staff = within(screen.getByRole("list", { name: "Staff" })).getAllByTestId("roster-member");
    expect(staff).toHaveLength(1);
    expect(staff[0]).toHaveTextContent("Kim Coach · Active");
    // Membership is not consent: no pause, remove or invite for an athlete; only "Leave team" on their own row.
    expect(within(staff[0]!).queryByRole("button")).toBeNull();
    expect(screen.queryByRole("form", { name: "Invite someone" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Seasons" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: LEAVE_LABEL })).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("leaving shows the transition report at once: what was shared, with whom, until when (AC7b.6)", async () => {
    const user = userEvent.setup();
    withShell(<TeamScreen teamId={TEAM_IDS.team} />);
    await user.click(await screen.findByRole("button", { name: LEAVE_LABEL }));
    const confirm = screen.getByRole("group", { name: /Leave this team\?/ });
    expect(confirm).toHaveTextContent("Anything you shared through this team stops at once. Your own records stay with you.");
    await user.click(within(confirm).getByRole("button", { name: LEAVE_LABEL }));
    expect(endMembership).toHaveBeenCalledWith(TEAM_IDS.samMembership);
    expect(await screen.findByTestId("team-ended-notice")).toHaveTextContent("1 sharing through this team ended.");
    const report = screen.getByTestId("transition-report");
    expect(report).toHaveTextContent("You left Riverside U18 (Riverside Club).");
    const grant = within(report).getByTestId("report-grant");
    expect(grant).toHaveTextContent("Kim · Coach");
    expect(grant).toHaveTextContent("Training, Restriction summaries");
    expect(grant).toHaveTextContent(`Was shared until ${formatInstantDate("2027-01-31T23:59:00Z")}.`);
    expect(within(report).getByTestId("report-summary")).toHaveTextContent(`KimWas visible until ${formatDate("2026-10-24")}.`);
    expect(within(report).getByTestId("report-records-note")).toHaveTextContent(TRANSITION_REPORT_FIXTURE.records_note);
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
  });

  it("lets a team manager invite by role, see invitations waiting, pause a member and add a season", async () => {
    setFixtureTeamRole("team_manager");
    const user = userEvent.setup();
    const { container } = withShell(<TeamScreen teamId={TEAM_IDS.team} />);
    expect(await screen.findByText(ROSTER_NOTE)).toBeInTheDocument();
    const invite = screen.getByRole("form", { name: "Invite someone" });
    expect(within(invite).getAllByRole("option").map((option) => option.textContent)).toContain("Sport psychologist");
    expect(within(invite).getAllByRole("option").map((option) => option.textContent)).not.toContain("Organization admin");
    await user.click(within(invite).getByRole("button", { name: "Send invitation" }));
    expect(await within(invite).findByText("Enter their email address.")).toBeInTheDocument();
    await user.type(within(invite).getByLabelText("Their email"), "ben@example.com");
    await user.selectOptions(within(invite).getByLabelText("Role"), "physio");
    await user.click(within(invite).getByRole("button", { name: "Send invitation" }));
    expect(inviteToTeam).toHaveBeenCalledWith(TEAM_IDS.team, { email: "ben@example.com", role: "physio" });
    expect(await screen.findByTestId("sent-invitation")).toHaveTextContent("b***@example.com");

    const kim = within(screen.getByRole("list", { name: "Staff" })).getAllByTestId("roster-member")[0]!;
    await user.click(within(kim).getByRole("button", { name: "Pause" }));
    expect(suspendMembership).toHaveBeenCalledWith(TEAM_IDS.kimMembership);
    expect(await within(kim).findByRole("button", { name: "Resume" })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Season name"), "Winter 2026");
    await user.click(screen.getByRole("button", { name: "Add season" }));
    expect(await screen.findByText("Winter 2026")).toBeInTheDocument();
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("answers an unknown team with the calm not-found state", async () => {
    withShell(<TeamScreen teamId="0b000000-0000-4000-8000-0000000000ff" />);
    expect(await screen.findByTestId("team-not-found")).toHaveTextContent("This team isn't available to you.");
  });
});

describe("TransitionReportView", () => {
  it("names who, which categories and until when, without banned wording", async () => {
    const { container } = render(<main><TransitionReportView report={TRANSITION_REPORT_FIXTURE} /></main>);
    expect(screen.getByRole("list", { name: "Sharing that ended" })).toHaveTextContent("Kim · Coach");
    expect(screen.getByRole("list", { name: "Restriction summaries no longer visible" })).toHaveTextContent("Kim");
    expect(document.body.textContent).not.toMatch(BANNED_WORDING);
    expect(await runAxe(container)).toHaveNoViolations();
  });
});

describe("TeamSwitcher", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname(`/teams/${TEAM_IDS.team}`);
    resetFixtureState();
  });

  it("names the current team, lists the teams and closes on Escape with focus back", async () => {
    const user = userEvent.setup();
    withShell(<TeamSwitcher />);
    const button = await screen.findByRole("button", { name: "Switch team: Riverside U18" });
    await user.click(button);
    const menu = screen.getByRole("list", { name: "Switch team" });
    expect(within(menu).getByRole("link", { name: /Riverside U18/ })).toHaveAttribute("aria-current", "page");
    expect(within(menu).getByRole("link", { name: "All teams" })).toHaveAttribute("href", "/teams");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("list", { name: "Switch team" })).toBeNull();
    expect(button).toHaveFocus();
  });

  it("is absent for a minor", async () => {
    setFixtureMinor(true);
    withShell(<TeamSwitcher />);
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.queryByTestId("team-switcher")).toBeNull();
    expect(listTeams).not.toHaveBeenCalled();
  });
});
