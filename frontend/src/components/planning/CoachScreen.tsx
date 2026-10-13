"use client";

import Link from "next/link";
import { useId, useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { EMAIL_NOT_VERIFIED, EmailGateNotice } from "@/components/auth/EmailGateNotice";
import { SHARING_LINK_CLASS } from "@/components/sharing/SharingScreen";
import { GATE_TITLE } from "@/lib/auth/copy";
import { Button, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { ApiError, isApiError } from "@/lib/api/client";
import { createGroupPlan } from "@/lib/api/endpoints";
import type { SharedAthleteOut } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import {
  ATHLETES_ERROR,
  CHOOSE_ATHLETES_HINT,
  CHOOSE_ATHLETES_LABEL,
  COACH_INTRO,
  COACH_TITLE,
  DIGEST_LINK_LABEL,
  GROUPS_HEADING,
  GROUP_FORM_HEADING,
  GROUP_TITLE_HINT,
  MINOR_PROPOSAL_NOTE,
  NO_ELIGIBLE_ATHLETES,
  NO_GROUPS,
  PROPOSAL_SENT_NOTICE,
  PROPOSAL_TITLES,
  PROPOSAL_TITLE_ERROR,
  PROPOSE_NOT_FOUND,
  isProposalTitle,
  proposeLabel,
} from "@/lib/planning/copy";
import { useGroupPlans } from "@/lib/planning/hooks";
import { useSharedAthletes } from "@/lib/sharing/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { GroupCard } from "./GroupCard";
import { PlanBuilder } from "./PlanBuilder";

/** Roles whose `training` grant lets the caller propose (docs/API.md "Planning", `authorize_proposal`). */
const PROPOSING_ROLES = new Set(["coach", "s_and_c"]);

/** Athletes the caller may propose to: a coach or S&C grant that includes Training. */
export function eligibleAthletes(athletes: readonly SharedAthleteOut[]): SharedAthleteOut[] {
  return athletes.filter((athlete) => PROPOSING_ROLES.has(athlete.role) && athlete.categories.includes("training"));
}

function AthletePicker({
  athletes,
  selected,
  onChange,
  error,
}: {
  athletes: readonly SharedAthleteOut[];
  selected: readonly string[];
  onChange: (next: string[]) => void;
  error?: string;
}) {
  const hintId = useId();
  const errorId = useId();
  return (
    <fieldset className="flex flex-col gap-2" aria-describedby={[hintId, error ? errorId : null].filter(Boolean).join(" ")} data-testid="athlete-picker">
      <legend className="text-sm font-medium">{CHOOSE_ATHLETES_LABEL}</legend>
      <p id={hintId} className="text-sm text-muted">
        {CHOOSE_ATHLETES_HINT}
      </p>
      {athletes.length === 0 ? <p className="text-sm">{NO_ELIGIBLE_ATHLETES}</p> : null}
      <ul className="flex flex-col gap-2">
        {athletes.map((athlete) => {
          const checked = selected.includes(athlete.athlete_id);
          const id = `athlete-${athlete.athlete_id}`;
          return (
            <li key={athlete.athlete_id}>
              <label
                htmlFor={id}
                className={cn(
                  "flex min-h-11 cursor-pointer items-center gap-3 rounded-card border px-3 py-2",
                  checked ? "border-primary bg-primary-soft" : "border-border bg-surface",
                )}
              >
                <input
                  id={id}
                  type="checkbox"
                  checked={checked}
                  data-athlete
                  onChange={() =>
                    onChange(checked ? selected.filter((value) => value !== athlete.athlete_id) : [...selected, athlete.athlete_id])
                  }
                  className="h-5 w-5 shrink-0 accent-[var(--primary)]"
                />
                <span className="text-sm font-semibold">{athlete.display_name}</span>
              </label>
            </li>
          );
        })}
      </ul>
      <p className="text-xs text-muted">{MINOR_PROPOSAL_NOTE}</p>
      {error ? (
        <p id={errorId} className="text-sm text-error">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

/**
 * Coach (`/coach`, Phase 5): propose a planned group session to athletes who share Training
 * with the caller as coach or S&C coach (others are not offered), follow each athlete's answer,
 * withdraw, compare planned vs logged where the athlete shares Load, and open the weekly
 * overview. Proposals are planned sessions, never messages: the title is picked from a fixed list,
 * so a coach sends no words of their own.
 */
export function CoachScreen() {
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const shared = useSharedAthletes();
  const groups = useGroupPlans();
  const [creating, setCreating] = useState(false);
  const [gated, setGated] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [athletesError, setAthletesError] = useState<string | undefined>(undefined);
  const [notice, setNotice] = useState<string | null>(null);

  const athletes = shared.data?.items ?? [];
  const eligible = eligibleAthletes(athletes);
  const chosen = selected.filter((id) => eligible.some((athlete) => athlete.athlete_id === id));
  const loadAthleteIds = new Set(athletes.filter((athlete) => athlete.categories.includes("load")).map((athlete) => athlete.athlete_id));
  const items = groups.data?.items ?? [];

  function validateAthletes(): boolean {
    if (chosen.length > 0) {
      setAthletesError(undefined);
      return true;
    }
    setAthletesError(ATHLETES_ERROR);
    document.querySelector<HTMLInputElement>("[data-athlete]")?.focus();
    return false;
  }

  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{COACH_TITLE}</PageTitle>
      <p className="text-sm text-muted">{COACH_INTRO}</p>
      <nav aria-label="Coach" className="flex flex-col gap-2">
        <Link href="/coach/digest" className={SHARING_LINK_CLASS}>
          <span>{DIGEST_LINK_LABEL}</span>
          <span aria-hidden="true">›</span>
        </Link>
      </nav>

      <section aria-labelledby="groups-heading" className="flex flex-col gap-3">
        <h2 id="groups-heading" className="text-lg font-bold">
          {GROUPS_HEADING}
        </h2>
        {notice ? (
          <p role="status" className="rounded-card bg-primary-soft px-3 py-2 text-sm" data-testid="proposal-notice">
            {notice}
          </p>
        ) : null}
        {creating && gated ? <EmailGateNotice /> : null}
        {creating && today ? (
          <PlanBuilder
            idPrefix="group-plan"
            heading={GROUP_FORM_HEADING}
            titleHint={GROUP_TITLE_HINT}
            titleOptions={PROPOSAL_TITLES}
            today={today}
            submitLabel={proposeLabel(chosen.length)}
            extra={
              shared.loading ? (
                <Spinner label="Fetching athletes" />
              ) : shared.error ? (
                <ErrorMessage>{shared.error}</ErrorMessage>
              ) : (
                <AthletePicker athletes={eligible} selected={chosen} onChange={setSelected} error={athletesError} />
              )
            }
            validateExtra={validateAthletes}
            describeError={(error) => (error.status === 404 ? PROPOSE_NOT_FOUND : error.code === EMAIL_NOT_VERIFIED ? GATE_TITLE : null)}
            onCancel={() => {
              setGated(false);
              setCreating(false);
            }}
            onSubmit={async (input) => {
              // The builder only offers the fixed titles; anything else never reaches the API.
              if (!isProposalTitle(input.title)) throw new ApiError({ status: 0, code: "unknown", message: PROPOSAL_TITLE_ERROR });
              setGated(false);
              try {
                await createGroupPlan({ ...input, title: input.title, athlete_ids: chosen });
              } catch (error) {
                // An unconfirmed email: the notice with "Resend" above the builder; the review keeps the plan.
                if (isApiError(error) && error.code === EMAIL_NOT_VERIFIED) setGated(true);
                throw error;
              }
              setCreating(false);
              setSelected([]);
              setNotice(PROPOSAL_SENT_NOTICE);
              groups.reload();
            }}
          />
        ) : (
          <div>
            <Button
              variant="secondary"
              disabled={today === null}
              onClick={() => {
                setNotice(null);
                setAthletesError(undefined);
                shared.reload();
                setCreating(true);
              }}
            >
              {GROUP_FORM_HEADING}
            </Button>
          </div>
        )}
        {groups.loading ? <Spinner label="Fetching your proposals" /> : null}
        {groups.error ? (
          <div className="flex flex-col gap-2">
            <ErrorMessage>{groups.error}</ErrorMessage>
            <div>
              <Button variant="secondary" onClick={groups.reload}>
                Try again
              </Button>
            </div>
          </div>
        ) : null}
        {groups.data && items.length === 0 && !creating ? <p className="text-sm">{NO_GROUPS}</p> : null}
        {items.length > 0 && hydrated && !creating ? (
          <ul className="flex flex-col gap-3" aria-label={GROUPS_HEADING}>
            {items.map((group) => (
              <GroupCard key={`${group.id}:${group.updated_at}`} group={group} loadAthleteIds={loadAthleteIds} onChanged={groups.reload} />
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}
