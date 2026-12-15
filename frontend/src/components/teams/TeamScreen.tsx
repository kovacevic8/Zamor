"use client";

import { useState, type FormEvent } from "react";
import { EMAIL_NOT_VERIFIED, EmailGateNotice } from "@/components/auth/EmailGateNotice";
import { todayIso, validateEmail } from "@/components/auth/validation";
import { InlineConfirm } from "@/components/sharing/SharingParts";
import { Button, Card, EmptyState, ErrorMessage, Input, PageTitle, Select, Spinner } from "@/components/ui";
import {
  createSeason,
  endMembership,
  inviteToTeam,
  reinstateMembership,
  suspendMembership,
  withdrawTeamInvitation,
} from "@/lib/api/endpoints";
import type { MembershipEndResponse, RosterMemberOut, TeamOut, TeamRole } from "@/lib/api/types";
import { formatDate, formatInstantDate } from "@/lib/format";
import { addDays } from "@/lib/load/week";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ADD_SEASON_LABEL,
  ATHLETES_HEADING,
  ATHLETE_ROSTER_NOTE,
  BACK_TO_TEAMS,
  INVITE_EMAIL_ERROR,
  INVITE_EMAIL_HINT,
  INVITE_EMAIL_LABEL,
  INVITE_EXISTS,
  INVITE_HEADING,
  INVITE_RATE_LIMITED,
  INVITE_ROLE_LABEL,
  INVITE_SENT,
  KEEP_LABEL,
  LAST_ADMIN_MESSAGE,
  LEAVE_LABEL,
  LEAVE_QUESTION,
  MEMBERSHIP_ACTION_ERROR,
  MEMBERSHIP_STATUS_LABELS,
  NAME_REQUIRED,
  DELETED_MEMBER_NAME,
  PENDING_NAME,
  REINSTATE_LABEL,
  REMOVE_LABEL,
  ROSTER_EMPTY,
  ROSTER_HEADING,
  ROSTER_NOTE,
  SEASONS_EMPTY,
  SEASONS_HEADING,
  SEASON_ADDED,
  SEASON_DATES_ERROR,
  SEASON_ENDS_LABEL,
  SEASON_NAME_LABEL,
  SEASON_STARTS_LABEL,
  SENT_INVITATIONS_EMPTY,
  SENT_INVITATIONS_HEADING,
  STAFF_HEADING,
  SUSPEND_LABEL,
  TEAM_NOT_FOUND_TEXT,
  TEAM_NOT_FOUND_TITLE,
  WITHDRAWN,
  WITHDRAW_LABEL,
  YOU_SUFFIX,
  endedSharingLine,
  expiresLine,
  removeQuestion,
  roleLabel,
} from "@/lib/teams/copy";
import { notifyTeamsChanged, invitableRoles, managesTeam, seesSeasons, seesSentInvitations, useRoster, useSeasons, useSentInvitations, useTeam } from "@/lib/teams/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { BackLink, SectionHeading, StatusNote } from "./parts";
import { TransitionReportView } from "./TransitionReport";

const ACTION_ERROR = "Couldn't do that. Please try again.";

function describeMembershipError(status: number, code: string): string | null {
  if (code === "last_org_admin") return LAST_ADMIN_MESSAGE;
  if (status === 404 || status === 409) return MEMBERSHIP_ACTION_ERROR;
  return null;
}

type Pending = { membershipId: string; kind: "end" } | null;

function MemberRow({
  member,
  team,
  pending,
  setPending,
  onChanged,
  onEnded,
}: {
  member: RosterMemberOut;
  team: TeamOut;
  pending: Pending;
  setPending: (pending: Pending) => void;
  onChanged: () => void;
  onEnded: (response: MembershipEndResponse, own: boolean) => void;
}) {
  const suspend = useMutation(suspendMembership, MEMBERSHIP_ACTION_ERROR, describeMembershipError);
  const reinstate = useMutation(reinstateMembership, MEMBERSHIP_ACTION_ERROR, describeMembershipError);
  const end = useMutation(endMembership, MEMBERSHIP_ACTION_ERROR, describeMembershipError);
  const manager = managesTeam(team) && !member.is_you && member.role !== "org_admin";
  const live = member.status === "active" || member.status === "suspended";
  const canLeave = member.is_you && live;
  const name = member.display_name ?? (member.status === "invited" ? PENDING_NAME : DELETED_MEMBER_NAME);
  const confirming = pending?.membershipId === member.membership_id;
  const error = suspend.error ?? reinstate.error ?? end.error;

  return (
    <li className="flex flex-col gap-2 rounded-card bg-surface p-4 shadow-card" data-testid="roster-member" data-role={member.role}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-semibold">
          {name} {member.is_you ? <span className="font-normal text-muted">{YOU_SUFFIX}</span> : null}
        </span>
        <span className="text-xs text-muted">
          {roleLabel(member.role)} · {MEMBERSHIP_STATUS_LABELS[member.status]}
        </span>
      </div>
      {member.email_hint ? <span className="text-xs text-muted">{member.email_hint}</span> : null}
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}
      {confirming ? (
        <InlineConfirm
          question={member.is_you ? LEAVE_QUESTION : removeQuestion(name)}
          confirmLabel={member.is_you ? LEAVE_LABEL : REMOVE_LABEL}
          cancelLabel={KEEP_LABEL}
          busy={end.busy}
          onCancel={() => setPending(null)}
          onConfirm={() => {
            void end.run(member.membership_id).then((response) => {
              setPending(null);
              if (response) onEnded(response, member.is_you);
            });
          }}
        />
      ) : (
        <div className="flex flex-wrap gap-2">
          {manager && member.status === "active" ? (
            <Button variant="secondary" loading={suspend.busy} onClick={() => void suspend.run(member.membership_id).then((r) => r && onChanged())}>
              {SUSPEND_LABEL}
            </Button>
          ) : null}
          {manager && member.status === "suspended" ? (
            <Button variant="secondary" loading={reinstate.busy} onClick={() => void reinstate.run(member.membership_id).then((r) => r && onChanged())}>
              {REINSTATE_LABEL}
            </Button>
          ) : null}
          {manager && live ? (
            <Button variant="secondary" onClick={() => setPending({ membershipId: member.membership_id, kind: "end" })}>
              {REMOVE_LABEL}
            </Button>
          ) : null}
          {canLeave ? (
            <Button variant="secondary" onClick={() => setPending({ membershipId: member.membership_id, kind: "end" })}>
              {LEAVE_LABEL}
            </Button>
          ) : null}
        </div>
      )}
    </li>
  );
}

function InviteForm({ teamId, roles, onSent }: { teamId: string; roles: TeamRole[]; onSent: () => void }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<TeamRole>(roles[0] ?? "athlete");
  const [emailError, setEmailError] = useState<string | undefined>(undefined);
  const save = useMutation((id: string, body: { email: string; role: TeamRole }) => inviteToTeam(id, body), ACTION_ERROR, (status, code) => {
    if (status === 409 && code === "membership_exists") return INVITE_EXISTS;
    if (status === 429) return INVITE_RATE_LIMITED;
    return null;
  });

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (validateEmail(email) !== undefined) {
      setEmailError(INVITE_EMAIL_ERROR);
      document.getElementById("invite-email")?.focus();
      return;
    }
    setEmailError(undefined);
    const sent = await save.run(teamId, { email: email.trim(), role });
    if (sent) {
      setEmail("");
      onSent();
    }
  }

  return (
    <form noValidate onSubmit={(event) => void handleSubmit(event)} aria-labelledby="invite-heading" className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card">
      <SectionHeading id="invite-heading">{INVITE_HEADING}</SectionHeading>
      <Input id="invite-email" type="email" inputMode="email" autoComplete="off" label={INVITE_EMAIL_LABEL} hint={INVITE_EMAIL_HINT} value={email} error={emailError} onChange={(event) => setEmail(event.target.value)} />
      <Select
        id="invite-role"
        label={INVITE_ROLE_LABEL}
        options={roles.map((value) => ({ value, label: roleLabel(value) }))}
        value={role}
        onChange={(event) => setRole(event.target.value as TeamRole)}
      />
      {save.code === EMAIL_NOT_VERIFIED ? <EmailGateNotice /> : save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
      <div>
        <Button type="submit" loading={save.busy}>
          Send invitation
        </Button>
      </div>
    </form>
  );
}

function SentInvitations({ teamId, onWithdrawn }: { teamId: string; onWithdrawn: () => void }) {
  const hydrated = useHydrated();
  const sent = useSentInvitations(teamId);
  const withdraw = useMutation((id: string) => withdrawTeamInvitation(teamId, id), ACTION_ERROR);
  const items = sent.data?.items ?? [];
  return (
    <section aria-labelledby="sent-heading" className="flex flex-col gap-2">
      <SectionHeading id="sent-heading">{SENT_INVITATIONS_HEADING}</SectionHeading>
      {sent.error ? <ErrorMessage>{sent.error}</ErrorMessage> : null}
      {withdraw.error ? <ErrorMessage>{withdraw.error}</ErrorMessage> : null}
      {sent.data && items.length === 0 ? <p className="text-sm text-muted">{SENT_INVITATIONS_EMPTY}</p> : null}
      {items.length > 0 ? (
        <ul className="flex flex-col gap-2" aria-label={SENT_INVITATIONS_HEADING}>
          {items.map((item) => (
            <Card as="li" key={item.id} className="flex flex-wrap items-center justify-between gap-2" data-testid="sent-invitation">
              <span className="flex flex-col text-sm">
                <span className="font-semibold">{item.email_hint}</span>
                <span className="text-muted">
                  {roleLabel(item.role)}
                  {hydrated ? ` · ${expiresLine(formatInstantDate(item.expires_at))}` : ""}
                </span>
              </span>
              <Button
                variant="secondary"
                loading={withdraw.busy}
                onClick={() => {
                  void withdraw.run(item.id).then((result) => {
                    if (result) {
                      sent.reload();
                      onWithdrawn();
                    }
                  });
                }}
              >
                {WITHDRAW_LABEL}
              </Button>
            </Card>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

function Seasons({ team, canAdd, onAdded }: { team: TeamOut; canAdd: boolean; onAdded: () => void }) {
  const hydrated = useHydrated();
  const seasons = useSeasons(team.id);
  const today = hydrated ? todayIso() : "";
  const [name, setName] = useState("");
  const [starts, setStarts] = useState("");
  const [ends, setEnds] = useState("");
  const [errors, setErrors] = useState<{ name?: string; dates?: string }>({});
  const save = useMutation((id: string, body: { name: string; starts_on: string; ends_on: string }) => createSeason(id, body), ACTION_ERROR);
  const items = seasons.data?.items ?? [];

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const startsOn = starts || today;
    const endsOn = ends || addDays(startsOn, 180);
    const found: { name?: string; dates?: string } = {};
    if (name.trim() === "") found.name = NAME_REQUIRED;
    if (endsOn < startsOn || endsOn > addDays(startsOn, 366)) found.dates = SEASON_DATES_ERROR;
    setErrors(found);
    if (found.name || found.dates) return;
    const created = await save.run(team.id, { name: name.trim(), starts_on: startsOn, ends_on: endsOn });
    if (created) {
      setName("");
      seasons.reload();
      onAdded();
    }
  }

  return (
    <section aria-labelledby="seasons-heading" className="flex flex-col gap-2">
      <SectionHeading id="seasons-heading">{SEASONS_HEADING}</SectionHeading>
      {seasons.error ? <ErrorMessage>{seasons.error}</ErrorMessage> : null}
      {seasons.data && items.length === 0 ? <p className="text-sm text-muted">{SEASONS_EMPTY}</p> : null}
      {items.length > 0 ? (
        <ul className="flex flex-col gap-1" aria-label={SEASONS_HEADING}>
          {items.map((season) => (
            <li key={season.id} className="flex flex-wrap justify-between gap-2 rounded-card bg-surface px-4 py-3 text-sm shadow-card">
              <span className="font-semibold">{season.name}</span>
              {hydrated ? (
                <span className="text-muted">
                  {formatDate(season.starts_on)} – {formatDate(season.ends_on)}
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      {canAdd ? (
        <form noValidate onSubmit={(event) => void handleSubmit(event)} className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card" aria-label={ADD_SEASON_LABEL}>
          <Input id="season-name" label={SEASON_NAME_LABEL} maxLength={60} value={name} error={errors.name} onChange={(event) => setName(event.target.value)} />
          <Input id="season-starts" type="date" label={SEASON_STARTS_LABEL} value={starts || today} onChange={(event) => setStarts(event.target.value)} />
          <Input id="season-ends" type="date" label={SEASON_ENDS_LABEL} value={ends || (today ? addDays(starts || today, 180) : "")} error={errors.dates} onChange={(event) => setEnds(event.target.value)} />
          {save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
          <div>
            <Button type="submit" loading={save.busy}>
              {ADD_SEASON_LABEL}
            </Button>
          </div>
        </form>
      ) : null}
    </section>
  );
}

/**
 * `/teams/[id]` (Phase 7b): the roster (names, roles, statuses only; an athlete member sees the
 * staff and themselves), inviting (by role, P7-D7), invitations waiting with withdraw, seasons,
 * pausing / resuming / removing members (admins and managers, never their own row) and leaving.
 * When the athlete leaves, the transition report from the same response is shown at once (AC7b.6).
 */
export function TeamScreen({ teamId }: { teamId: string }) {
  const team = useTeam(teamId);
  const roster = useRoster(teamId);
  const [pending, setPending] = useState<Pending>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [ended, setEnded] = useState<MembershipEndResponse | null>(null);
  const [inviteRound, setInviteRound] = useState(0);

  if (team.loading) return <Spinner label="Fetching the team" />;
  if (team.error) {
    return (
      <div className="flex flex-col gap-3">
        <BackLink href="/teams">{BACK_TO_TEAMS}</BackLink>
        <ErrorMessage>{team.error}</ErrorMessage>
      </div>
    );
  }
  if (ended && ended.membership.team_id === teamId && (ended.transition_report || ended.membership.status === "ended")) {
    return (
      <div className="flex flex-col gap-4">
        <BackLink href="/teams">{BACK_TO_TEAMS}</BackLink>
        <StatusNote testId="team-ended-notice">{endedSharingLine(ended.grants_ended_count)}</StatusNote>
        {ended.transition_report ? <TransitionReportView report={ended.transition_report} /> : null}
      </div>
    );
  }
  if (!team.data) {
    return (
      <div className="flex flex-col gap-4" data-testid="team-not-found">
        <BackLink href="/teams">{BACK_TO_TEAMS}</BackLink>
        <PageTitle>{TEAM_NOT_FOUND_TITLE}</PageTitle>
        <EmptyState title={TEAM_NOT_FOUND_TITLE} description={TEAM_NOT_FOUND_TEXT} />
      </div>
    );
  }

  const current = team.data;
  const members = roster.data?.items ?? [];
  const staff = members.filter((member) => member.role !== "athlete");
  const athletes = members.filter((member) => member.role === "athlete");
  const roles = current.my_status === "active" ? invitableRoles(current.my_role) : [];
  const isAthleteMember = current.my_role === "athlete";

  const renderRows = (rows: RosterMemberOut[]) =>
    rows.map((member) => (
      <MemberRow
        key={member.membership_id}
        member={member}
        team={current}
        pending={pending}
        setPending={setPending}
        onChanged={() => roster.reload()}
        onEnded={(response, own) => {
          if (own) {
            setEnded(response);
            notifyTeamsChanged();
          } else {
            setNotice(endedSharingLine(response.grants_ended_count));
            roster.reload();
          }
        }}
      />
    ));

  return (
    <div className="flex flex-col gap-5">
      <BackLink href="/teams">{BACK_TO_TEAMS}</BackLink>
      <PageTitle eyebrow={current.organization_name}>{current.name}</PageTitle>
      {current.my_role ? (
        <p className="text-sm text-muted">
          {roleLabel(current.my_role)}
          {current.my_status && current.my_status !== "active" ? ` · ${MEMBERSHIP_STATUS_LABELS[current.my_status]}` : ""}
        </p>
      ) : null}
      {notice ? <StatusNote testId="team-notice">{notice}</StatusNote> : null}

      <section aria-labelledby="roster-heading" className="flex flex-col gap-3">
        <SectionHeading id="roster-heading">{ROSTER_HEADING}</SectionHeading>
        <p className="text-sm text-muted">{isAthleteMember ? ATHLETE_ROSTER_NOTE : ROSTER_NOTE}</p>
        {roster.loading ? <Spinner label="Fetching the people" /> : null}
        {roster.error ? <ErrorMessage>{roster.error}</ErrorMessage> : null}
        {roster.data && members.length === 0 ? <p className="text-sm text-muted">{ROSTER_EMPTY}</p> : null}
        {staff.length > 0 ? (
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold text-muted">{STAFF_HEADING}</h3>
            <ul className="flex flex-col gap-2" aria-label={STAFF_HEADING}>
              {renderRows(staff)}
            </ul>
          </div>
        ) : null}
        {athletes.length > 0 ? (
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold text-muted">{ATHLETES_HEADING}</h3>
            <ul className="flex flex-col gap-2" aria-label={ATHLETES_HEADING}>
              {renderRows(athletes)}
            </ul>
          </div>
        ) : null}
      </section>

      {roles.length > 0 ? (
        <InviteForm
          teamId={current.id}
          roles={roles}
          onSent={() => {
            setNotice(INVITE_SENT);
            setInviteRound((n) => n + 1);
            roster.reload();
          }}
        />
      ) : null}
      {seesSentInvitations(current) ? <SentInvitations key={inviteRound} teamId={current.id} onWithdrawn={() => {
        setNotice(WITHDRAWN);
        roster.reload();
      }} /> : null}
      {seesSeasons(current) ? <Seasons team={current} canAdd={managesTeam(current)} onAdded={() => setNotice(SEASON_ADDED)} /> : null}
    </div>
  );
}
