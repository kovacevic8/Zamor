"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { EMAIL_NOT_VERIFIED, EmailGateNotice } from "@/components/auth/EmailGateNotice";
import { useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { Button, Card, ErrorMessage, Input, PageTitle, Select, Spinner } from "@/components/ui";
import {
  acceptMembershipInvitation,
  createOrganization,
  createTeam,
  declineMembershipInvitation,
} from "@/lib/api/endpoints";
import type { MembershipInvitationOut, OrganizationOut } from "@/lib/api/types";
import { formatInstantDate } from "@/lib/format";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ACCEPT_TEAM_LABEL,
  ADULTS_ONLY_TEAMS,
  CREATE_ORG_HEADING,
  CREATE_ORG_INTRO,
  CREATE_ORG_LABEL,
  CREATE_TEAM_HEADING,
  CREATE_TEAM_LABEL,
  DECLINE_TEAM_LABEL,
  FIRST_TEAM_LABEL,
  MEMBERSHIP_STATUS_LABELS,
  MY_TEAMS_EMPTY,
  MY_TEAMS_HEADING,
  NAME_NOT_ALLOWED,
  NAME_REQUIRED,
  ORG_CREATED,
  ORG_NAME_LABEL,
  TEAMS_INTRO,
  TEAMS_TITLE,
  TEAM_ACCEPTED,
  TEAM_ALREADY_MEMBER,
  TEAM_CREATED,
  TEAM_DECLINED,
  TEAM_INVITATIONS_EMPTY,
  TEAM_INVITATIONS_HEADING,
  TEAM_INVITATION_GONE,
  TEAM_NAME_LABEL,
  TRANSITIONS_EMPTY,
  TRANSITIONS_HEADING,
  TRANSITIONS_INTRO,
  VIEW_REPORT_LABEL,
  expiresLine,
  reportIntro,
  roleLabel,
  teamInvitationText,
} from "@/lib/teams/copy";
import { notifyTeamsChanged, useMembershipInvitations, useOrganizations, useTeams, useTransitionReports } from "@/lib/teams/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { ROW_LINK_CLASS, SectionHeading, StatusNote } from "./parts";

const ACTION_ERROR = "Couldn't do that. Please try again.";

function describeInvitationError(status: number, code: string): string | null {
  if (status === 404 || (status === 409 && code === "invalid_membership_state")) return TEAM_INVITATION_GONE;
  if (status === 409 && code === "membership_exists") return TEAM_ALREADY_MEMBER;
  return null;
}

function describeNameError(_status: number, code: string): string | null {
  return code === "name_not_allowed" ? NAME_NOT_ALLOWED : null;
}

function InvitationRow({
  invitation,
  hydrated,
  onDone,
}: {
  invitation: MembershipInvitationOut;
  hydrated: boolean;
  onDone: (message: string) => void;
}) {
  const accept = useMutation(acceptMembershipInvitation, ACTION_ERROR, describeInvitationError);
  const decline = useMutation(declineMembershipInvitation, ACTION_ERROR, describeInvitationError);
  const gated = accept.code === EMAIL_NOT_VERIFIED || decline.code === EMAIL_NOT_VERIFIED;
  const error = accept.error ?? decline.error;
  return (
    <Card as="li" className="flex flex-col gap-2" data-testid="team-invitation">
      <p className="text-sm">{teamInvitationText(invitation.role, invitation.team_name, invitation.organization_name, invitation.invited_by_display_name)}</p>
      {hydrated ? <p className="text-xs text-muted">{expiresLine(formatInstantDate(invitation.expires_at))}</p> : null}
      {gated ? <EmailGateNotice /> : error ? <ErrorMessage>{error}</ErrorMessage> : null}
      <div className="flex flex-wrap gap-2">
        <Button
          loading={accept.busy}
          disabled={decline.busy}
          onClick={() => {
            void accept.run(invitation.id).then((result) => {
              if (result) onDone(TEAM_ACCEPTED);
            });
          }}
        >
          {ACCEPT_TEAM_LABEL}
        </Button>
        <Button
          variant="secondary"
          loading={decline.busy}
          disabled={accept.busy}
          onClick={() => {
            void decline.run(invitation.id).then((result) => {
              if (result) onDone(TEAM_DECLINED);
            });
          }}
        >
          {DECLINE_TEAM_LABEL}
        </Button>
      </div>
    </Card>
  );
}

function CreateOrganizationForm({ onCreated }: { onCreated: () => void }) {
  const [name, setName] = useState("");
  const [team, setTeam] = useState("");
  const [nameError, setNameError] = useState<string | undefined>(undefined);
  const save = useMutation(createOrganization, ACTION_ERROR, describeNameError);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (name.trim().length === 0) {
      setNameError(NAME_REQUIRED);
      document.getElementById("org-name")?.focus();
      return;
    }
    setNameError(undefined);
    const created = await save.run({ name: name.trim(), first_team_name: team.trim() === "" ? null : team.trim() });
    if (created) {
      setName("");
      setTeam("");
      onCreated();
    }
  }

  return (
    <form noValidate onSubmit={(event) => void handleSubmit(event)} aria-labelledby="create-org-heading" className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card">
      <SectionHeading id="create-org-heading">{CREATE_ORG_HEADING}</SectionHeading>
      <p className="text-sm text-muted">{CREATE_ORG_INTRO}</p>
      <Input id="org-name" label={ORG_NAME_LABEL} maxLength={120} value={name} error={nameError} onChange={(event) => setName(event.target.value)} />
      <Input id="org-first-team" label={FIRST_TEAM_LABEL} maxLength={80} value={team} onChange={(event) => setTeam(event.target.value)} />
      {save.code === EMAIL_NOT_VERIFIED ? <EmailGateNotice /> : save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
      <div>
        <Button type="submit" loading={save.busy}>
          {CREATE_ORG_LABEL}
        </Button>
      </div>
    </form>
  );
}

function CreateTeamForm({ organizations, onCreated }: { organizations: OrganizationOut[]; onCreated: () => void }) {
  const [orgId, setOrgId] = useState(organizations[0]?.id ?? "");
  const [name, setName] = useState("");
  const [nameError, setNameError] = useState<string | undefined>(undefined);
  const save = useMutation((id: string, teamName: string) => createTeam(id, { name: teamName }), ACTION_ERROR, describeNameError);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (name.trim().length === 0) {
      setNameError(NAME_REQUIRED);
      document.getElementById("team-name")?.focus();
      return;
    }
    setNameError(undefined);
    const created = await save.run(orgId, name.trim());
    if (created) {
      setName("");
      onCreated();
    }
  }

  return (
    <form noValidate onSubmit={(event) => void handleSubmit(event)} aria-labelledby="create-team-heading" className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card">
      <SectionHeading id="create-team-heading">{CREATE_TEAM_HEADING}</SectionHeading>
      {organizations.length > 1 ? (
        <Select
          id="team-org"
          label={ORG_NAME_LABEL}
          options={organizations.map((org) => ({ value: org.id, label: org.name }))}
          value={orgId}
          onChange={(event) => setOrgId(event.target.value)}
        />
      ) : null}
      <Input id="team-name" label={TEAM_NAME_LABEL} maxLength={80} value={name} error={nameError} onChange={(event) => setName(event.target.value)} />
      {save.code === EMAIL_NOT_VERIFIED ? <EmailGateNotice /> : save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
      <div>
        <Button type="submit" loading={save.busy}>
          {CREATE_TEAM_LABEL}
        </Button>
      </div>
    </form>
  );
}

/**
 * `/teams` (Phase 7b): team invitations to accept or decline (the team-invitation email links
 * here, P7-D24), the caller's teams, creating an organization or a team, and the transition
 * reports of ended memberships. Adults only: a minor sees one plain line and nothing is fetched.
 */
export function TeamsScreen() {
  const hydrated = useHydrated();
  const athlete = useOptionalAthlete();
  const adult = athlete !== null && !athlete.is_minor;
  const teams = useTeams(adult);
  const organizations = useOrganizations(adult);
  const invitations = useMembershipInvitations(adult);
  const reports = useTransitionReports(adult);
  const [notice, setNotice] = useState<string | null>(null);

  if (athlete === null) return <Spinner label="Fetching your teams" />;
  if (!adult) {
    return (
      <div className="flex flex-col gap-4">
        <PageTitle>{TEAMS_TITLE}</PageTitle>
        <p className="text-sm text-muted">{ADULTS_ONLY_TEAMS}</p>
      </div>
    );
  }

  const adminOrgs = (organizations.data?.items ?? []).filter((org) => org.is_admin);
  const invitationItems = invitations.data?.items ?? [];
  const teamItems = teams.data?.items ?? [];
  const reportItems = reports.data?.items ?? [];

  function refreshAll(message?: string) {
    if (message) setNotice(message);
    teams.reload();
    organizations.reload();
    invitations.reload();
    notifyTeamsChanged();
  }

  return (
    <div className="flex flex-col gap-5">
      <PageTitle>{TEAMS_TITLE}</PageTitle>
      <p className="text-sm text-muted">{TEAMS_INTRO}</p>
      {notice ? <StatusNote testId="teams-notice">{notice}</StatusNote> : null}

      <section aria-labelledby="team-invitations-heading" className="flex flex-col gap-2">
        <SectionHeading id="team-invitations-heading">{TEAM_INVITATIONS_HEADING}</SectionHeading>
        {invitations.loading ? <Spinner label="Fetching invitations" /> : null}
        {invitations.error ? <ErrorMessage>{invitations.error}</ErrorMessage> : null}
        {invitations.data && invitationItems.length === 0 ? <p className="text-sm text-muted">{TEAM_INVITATIONS_EMPTY}</p> : null}
        {invitationItems.length > 0 ? (
          <ul className="flex flex-col gap-2" aria-label={TEAM_INVITATIONS_HEADING}>
            {invitationItems.map((invitation) => (
              <InvitationRow key={invitation.id} invitation={invitation} hydrated={hydrated} onDone={(message) => refreshAll(message)} />
            ))}
          </ul>
        ) : null}
      </section>

      <section aria-labelledby="my-teams-heading" className="flex flex-col gap-2">
        <SectionHeading id="my-teams-heading">{MY_TEAMS_HEADING}</SectionHeading>
        {teams.loading ? <Spinner label="Fetching your teams" /> : null}
        {teams.error ? <ErrorMessage>{teams.error}</ErrorMessage> : null}
        {teams.data && teamItems.length === 0 ? <p className="text-sm text-muted">{MY_TEAMS_EMPTY}</p> : null}
        {teamItems.length > 0 ? (
          <ul className="flex flex-col gap-2" aria-label={MY_TEAMS_HEADING}>
            {teamItems.map((team) => (
              <li key={team.id}>
                <Link href={`/teams/${team.id}`} className={ROW_LINK_CLASS} data-testid="team-row">
                  <span className="flex min-w-0 flex-col">
                    <span className="truncate">{team.name}</span>
                    <span className="truncate text-xs font-normal text-muted">
                      {team.organization_name}
                      {team.my_role ? ` · ${roleLabel(team.my_role)}` : ""}
                      {team.my_status && team.my_status !== "active" ? ` · ${MEMBERSHIP_STATUS_LABELS[team.my_status]}` : ""}
                    </span>
                  </span>
                  <span aria-hidden="true">›</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      {adminOrgs.length > 0 ? <CreateTeamForm organizations={adminOrgs} onCreated={() => refreshAll(TEAM_CREATED)} /> : null}
      <CreateOrganizationForm onCreated={() => refreshAll(ORG_CREATED)} />

      <section aria-labelledby="transitions-heading" className="flex flex-col gap-2">
        <SectionHeading id="transitions-heading">{TRANSITIONS_HEADING}</SectionHeading>
        <p className="text-sm text-muted">{TRANSITIONS_INTRO}</p>
        {reports.error ? <ErrorMessage>{reports.error}</ErrorMessage> : null}
        {reports.data && reportItems.length === 0 ? <p className="text-sm text-muted">{TRANSITIONS_EMPTY}</p> : null}
        {reportItems.length > 0 ? (
          <ul className="flex flex-col gap-2" aria-label={TRANSITIONS_HEADING}>
            {reportItems.map((report) => (
              <li key={report.membership_id}>
                <Link href={`/teams/transitions/${report.membership_id}`} className={ROW_LINK_CLASS} data-testid="transition-row">
                  <span className="flex min-w-0 flex-col">
                    <span>{reportIntro(report.team_name, report.organization_name, report.you_left, report.member_display_name)}</span>
                    {hydrated ? <span className="text-xs font-normal text-muted">{formatInstantDate(report.ended_at)}</span> : null}
                  </span>
                  <span className="shrink-0 text-xs text-primary">{VIEW_REPORT_LABEL}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}
