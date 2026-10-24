"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { useAthleteCapabilities, useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { SessionReview } from "@/components/session/SessionReview";
import { Button, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { ApiError, isApiError } from "@/lib/api/client";
import { acceptProposal, createOwnPlan } from "@/lib/api/endpoints";
import type { PlannedSessionOut, SessionCreateRequest } from "@/lib/api/types";
import {
  ACCEPT_AND_LOG_LABEL,
  ACCEPT_REVIEW_INTRO,
  ACCEPT_REVIEW_TITLE,
  BACK_TO_PLANS,
  LOGGED_NOTICE,
  LOG_PLAN_LABEL,
  LOG_PLAN_REVIEW_TITLE,
  MINOR_GUARDIAN_SEES_PROPOSALS,
  NO_PLANS,
  NO_PROPOSALS,
  OPEN_LOGGED_SESSION,
  PLAN_A_SESSION,
  PLAN_FORM_HEADING,
  PLAN_SAVED_NOTICE,
  PLANS_INTRO,
  PLANS_TITLE,
  PROPOSALS_HEADING,
  SAVE_PLAN_LABEL,
  YOUR_PLANS_HEADING,
  YOUR_PLANS_RANGE_NOTE,
  planTitleHint,
} from "@/lib/planning/copy";
import { usePlans, useProposals } from "@/lib/planning/hooks";
import { isMinorOn } from "@/lib/sharing/age";
import { useHydrated } from "@/lib/useHydrated";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { PlanBuilder } from "./PlanBuilder";
import { PlanCard, describeAnswerError } from "./PlanCard";

function Retry({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col gap-2">
      <ErrorMessage>{message}</ErrorMessage>
      <div>
        <Button variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      </div>
    </div>
  );
}

/**
 * Plans (`/plans`, Phase 5): open proposals from coaches (accept after reviewing, accept as
 * planned, or decline), the athlete's own plans and answered proposals, and "Plan a session".
 * Accepting creates a normal session in the athlete's own log, with its estimate. For an athlete
 * under 18 the screen says that their guardian can see proposals sent to them.
 */
export function PlansScreen() {
  const router = useRouter();
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const athlete = useOptionalAthlete();
  // Phase 7: the title hint's example is a tennis one only with the `serve_counts` capability.
  const capabilities = useAthleteCapabilities();
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const isMinor = athlete ? isMinorOn(athlete, today) : false;
  const proposals = useProposals();
  const plans = usePlans(today);
  const [creating, setCreating] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState<PlannedSessionOut | null>(null);
  /** The session just logged with "Accept as planned" (its card moves to "Your plans"). */
  const [loggedId, setLoggedId] = useState<string | null>(null);

  function reloadAll(loggedSessionId?: string) {
    setLoggedId(loggedSessionId ?? null);
    proposals.reload();
    plans.reload();
  }

  async function handleAccept(request: SessionCreateRequest): Promise<{ id: string } | void> {
    if (!reviewing) return;
    try {
      const result = await acceptProposal(reviewing.id, { adjustments: request.session, session_date: request.session.session_date });
      return result.session;
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      if (isApiError(error)) {
        const message = describeAnswerError(error.status) ?? error.message;
        throw new ApiError({ status: error.status, code: error.code, message });
      }
      throw error;
    }
  }

  if (reviewing) {
    return (
      <SessionReview
        key={reviewing.id}
        draft={reviewing.plan}
        text={`Planned session: ${reviewing.title}`}
        parseRunId={null}
        onClarify={() => undefined}
        onBack={() => setReviewing(null)}
        onSave={handleAccept}
        onSaved={(sessionId) => router.push(`/sessions/${sessionId}`)}
        variant={{
          kind: "accept",
          title: reviewing.is_own ? LOG_PLAN_REVIEW_TITLE : ACCEPT_REVIEW_TITLE,
          intro: `${reviewing.title} · ${ACCEPT_REVIEW_INTRO}`,
          submitLabel: reviewing.is_own ? LOG_PLAN_LABEL : ACCEPT_AND_LOG_LABEL,
          backLabel: BACK_TO_PLANS,
        }}
      />
    );
  }

  const open = proposals.data?.items ?? [];
  const listed = (plans.data?.items ?? []).filter((plan) => plan.is_own || plan.status !== "proposed");

  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{PLANS_TITLE}</PageTitle>
      <div className="flex flex-col gap-2">
        <p className="text-sm text-muted">{PLANS_INTRO}</p>
        {isMinor ? (
          <p className="rounded-card bg-primary-soft px-3 py-2 text-sm" data-testid="guardian-sees-proposals">
            {MINOR_GUARDIAN_SEES_PROPOSALS}
          </p>
        ) : null}
      </div>

      <section aria-labelledby="proposals-heading" className="flex flex-col gap-3">
        <h2 id="proposals-heading" className="text-lg font-bold">
          {PROPOSALS_HEADING}
        </h2>
        {loggedId ? (
          <div role="status" className="flex flex-col gap-1 rounded-card bg-primary-soft px-3 py-2 text-sm" data-testid="logged-notice">
            <p>{LOGGED_NOTICE}</p>
            <Link href={`/sessions/${loggedId}`} className="inline-flex min-h-11 items-center self-start font-semibold text-primary underline-offset-2 hover:underline">
              {OPEN_LOGGED_SESSION}
            </Link>
          </div>
        ) : null}
        {proposals.loading ? <Spinner label="Fetching proposals" /> : null}
        {proposals.error ? <Retry message={proposals.error} onRetry={proposals.reload} /> : null}
        {proposals.data && open.length === 0 ? <p className="text-sm">{NO_PROPOSALS}</p> : null}
        {open.length > 0 && hydrated ? (
          <ul className="flex flex-col gap-3" aria-label={PROPOSALS_HEADING}>
            {open.map((plan) => (
              <PlanCard key={`${plan.id}:${plan.updated_at}`} plan={plan} onReview={setReviewing} onChanged={reloadAll} />
            ))}
          </ul>
        ) : null}
      </section>

      <section aria-labelledby="own-plans-heading" className="flex flex-col gap-3">
        <div>
          <h2 id="own-plans-heading" className="text-lg font-bold">
            {YOUR_PLANS_HEADING}
          </h2>
          <p className="text-xs text-muted">{YOUR_PLANS_RANGE_NOTE}</p>
        </div>
        {notice ? (
          <p role="status" className="rounded-card bg-primary-soft px-3 py-2 text-sm">
            {notice}
          </p>
        ) : null}
        {creating && today ? (
          <PlanBuilder
            idPrefix="own-plan"
            heading={PLAN_FORM_HEADING}
            titleHint={planTitleHint(capabilities.serve_counts)}
            today={today}
            submitLabel={SAVE_PLAN_LABEL}
            onCancel={() => setCreating(false)}
            onSubmit={async (input) => {
              await createOwnPlan(input);
              setCreating(false);
              setNotice(PLAN_SAVED_NOTICE);
              plans.reload();
            }}
          />
        ) : (
          <div>
            <Button
              variant="secondary"
              disabled={today === null}
              onClick={() => {
                setNotice(null);
                setCreating(true);
              }}
            >
              {PLAN_A_SESSION}
            </Button>
          </div>
        )}
        {plans.loading ? <Spinner label="Fetching your plans" /> : null}
        {plans.error ? <Retry message={plans.error} onRetry={plans.reload} /> : null}
        {plans.data && listed.length === 0 && !creating ? <p className="text-sm">{NO_PLANS}</p> : null}
        {listed.length > 0 && !creating ? (
          <ul className="flex flex-col gap-3" aria-label={YOUR_PLANS_HEADING}>
            {listed.map((plan) => (
              <PlanCard key={`${plan.id}:${plan.updated_at}`} plan={plan} onReview={setReviewing} onChanged={reloadAll} />
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}
