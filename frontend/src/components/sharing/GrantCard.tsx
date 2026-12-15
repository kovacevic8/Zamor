"use client";

import { useState, type FormEvent } from "react";
import { EMAIL_NOT_VERIFIED, EmailGateNotice } from "@/components/auth/EmailGateNotice";
import { Button, Card, ErrorMessage, Input } from "@/components/ui";
import { patchGrant, revokeGrant } from "@/lib/api/endpoints";
import type { GrantOut } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { toIsoDate } from "@/lib/load/week";
import { useMutation } from "@/lib/phase3/hooks";
import {
  CANCEL_LABEL,
  CATEGORIES_LABEL,
  DECLINED_NOTE,
  DIGEST_ON_NOTE,
  EDIT_GRANT_LABEL,
  END_DATE_LABEL,
  GRANT_REVOKE_ERROR,
  GRANT_SAVE_ERROR,
  KEEP_AS_IS_LABEL,
  KEEP_INVITATION_LABEL,
  KEEP_SHARING_LABEL,
  MINOR_WIDEN_NOTE,
  NEEDS_REVIEW_NOTE,
  PENDING_ACCEPTANCE_NOTE,
  PENDING_NOTE,
  PURPOSE_LABEL,
  SAVE_GRANT_LABEL,
  STOP_SHARING_LABEL,
  UNKNOWN_ROLE_NOTE,
  WITHDRAW_INVITATION_LABEL,
  WITHDRAW_LABEL,
  endsOnText,
  granteeLabel,
  grantDisplayStatus,
  grantRoleLine,
  grantStatusText,
  sharingSince,
  sharingSinceText,
  stopSharingQuestion,
  withdrawInvitationQuestion,
} from "@/lib/sharing/copy";
import {
  PURPOSE_MAX_LENGTH,
  editEndDateBounds,
  editWidens,
  grantEditPatch,
  grantToEditForm,
  offersDigest,
  validateGrantEdit,
  type GrantEditForm,
  type GrantFormErrors,
} from "@/lib/sharing/grantForm";
import { TEAM_SCOPED_NOTE } from "@/lib/sharing/copy";
import { CategoryChips, CategoryToggles, DigestToggle, InlineConfirm, StatusPill, type StatusTone } from "./SharingParts";

type GrantCardProps = {
  grant: GrantOut;
  today: string;
  isMinor: boolean;
  onChanged: (grant: GrantOut) => void;
};

function toneOf(grant: GrantOut): StatusTone {
  const status = grantDisplayStatus(grant);
  if (status === "active") return "active";
  if (status === "pending_guardian" || status === "pending_acceptance" || status === "needs_review") return "waiting";
  return "ended";
}

/** Statuses whose grant can still be changed or stopped (an unanswered invitation included). */
export function isLiveGrant(grant: Pick<GrantOut, "status">): boolean {
  return grant.status === "active" || grant.status === "pending_guardian" || grant.status === "pending_acceptance";
}

/**
 * One grant: who (the name once they accepted, before that the masked email), as what, which
 * categories, why, until when and its status in words; edit, review and stop (or withdraw an
 * invitation not answered yet).
 */
export function GrantCard({ grant, today, isMinor, onChanged }: GrantCardProps) {
  const live = grant.role !== null && isLiveGrant(grant);
  const name = granteeLabel(grant);
  const invitation = grant.status === "pending_acceptance";
  // A row with an unknown stored role allows nothing; the API still accepts a revoke, so offer only that.
  const unknownRole = grant.role === null;
  const canOnlyStop = unknownRole && grant.revoked_at === null;
  const [mode, setMode] = useState<"view" | "edit" | "confirm-stop">("view");
  const [form, setForm] = useState<GrantEditForm>(() => grantToEditForm(grant));
  const [errors, setErrors] = useState<GrantFormErrors>({});
  const save = useMutation(patchGrant, GRANT_SAVE_ERROR);
  const revoke = useMutation(revokeGrant, GRANT_REVOKE_ERROR);
  const headingId = `grant-${grant.id}-name`;
  const bounds = editEndDateBounds(grant, today);
  // An invitation not answered yet is approved (if at all) as it is once accepted: nothing to re-approve.
  const widens = isMinor && !invitation && grant.role !== null && grant.role !== "guardian" && editWidens(grant, form);

  function startEdit() {
    setForm(grantToEditForm(grant));
    setErrors({});
    save.clearError();
    setMode("edit");
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateGrantEdit(form, grant, today);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    const updated = await save.run(grant.id, grantEditPatch(grant, form, new Date()));
    if (updated) {
      setMode("view");
      onChanged(updated);
    }
  }

  async function handleKeep() {
    const updated = await save.run(grant.id, {});
    if (updated) onChanged(updated);
  }

  async function handleStop() {
    const updated = await revoke.run(grant.id);
    if (updated) {
      setMode("view");
      onChanged(updated);
    }
  }

  const status = grantDisplayStatus(grant);
  const ended = !live;
  const since = sharingSince(grant);

  return (
    <Card as="li" className="flex flex-col gap-3" aria-labelledby={headingId} data-testid="grant-card" data-status={status}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col">
          <h3 id={headingId} className="truncate font-semibold">
            {name}
          </h3>
          <p className="text-sm text-muted">{grantRoleLine(grant.role)}</p>
          {grant.team_id ? (
            <p className="text-xs text-muted" data-testid="grant-team-scope">
              {TEAM_SCOPED_NOTE}
            </p>
          ) : null}
        </div>
        <StatusPill tone={toneOf(grant)}>{grantStatusText(grant)}</StatusPill>
      </div>
      <CategoryChips categories={grant.categories} label={`Shared with ${name}`} />
      <p className="text-sm">
        <span className="text-muted">{PURPOSE_LABEL}: </span>
        {grant.purpose}
      </p>
      {live && since ? (
        <p className="text-sm text-muted" data-testid="grant-since">
          {sharingSinceText(formatDate(toIsoDate(new Date(since))))}
        </p>
      ) : null}
      {canOnlyStop ? null : <p className="text-sm text-muted">
        {endsOnText(formatDate(toIsoDate(new Date(grant.declined_at ?? grant.revoked_at ?? grant.ends_at))), ended)}
      </p>}
      {live && grant.digest && offersDigest(grant.role) ? <p className="text-sm">{DIGEST_ON_NOTE}</p> : null}

      {unknownRole ? <p className="text-sm">{UNKNOWN_ROLE_NOTE}</p> : null}
      {live && status === "pending_guardian" ? <p className="text-sm">{PENDING_NOTE}</p> : null}
      {live && invitation ? <p className="text-sm">{PENDING_ACCEPTANCE_NOTE}</p> : null}
      {status === "declined" ? <p className="text-sm">{DECLINED_NOTE}</p> : null}
      {live && status === "needs_review" ? <p className="text-sm">{NEEDS_REVIEW_NOTE}</p> : null}

      {mode === "edit" ? (
        <form onSubmit={(event) => void handleSave(event)} noValidate className="flex flex-col gap-3" aria-label={`${EDIT_GRANT_LABEL} ${name}`}>
          <CategoryToggles
            legend={CATEGORIES_LABEL}
            value={form.categories}
            error={errors.categories}
            role={grant.role ?? undefined}
            recordCategories={!isMinor}
            onChange={(categories) => setForm({ ...form, categories })}
          />
          {offersDigest(grant.role) ? (
            <DigestToggle checked={form.digest} isMinor={isMinor} onChange={(digest) => setForm({ ...form, digest })} />
          ) : null}
          <Input
            id={`grant-${grant.id}-purpose`}
            label={PURPOSE_LABEL}
            maxLength={PURPOSE_MAX_LENGTH}
            value={form.purpose}
            error={errors.purpose}
            onChange={(event) => setForm({ ...form, purpose: event.target.value })}
          />
          <Input
            id={`grant-${grant.id}-end`}
            type="date"
            label={END_DATE_LABEL}
            min={bounds.min}
            max={bounds.max}
            value={form.endDate}
            error={errors.endDate}
            onChange={(event) => setForm({ ...form, endDate: event.target.value })}
          />
          {widens ? <p className="rounded-card bg-primary-soft px-3 py-2 text-sm">{MINOR_WIDEN_NOTE}</p> : null}
          {save.code === EMAIL_NOT_VERIFIED ? <EmailGateNotice /> : save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" loading={save.busy}>
              {SAVE_GRANT_LABEL}
            </Button>
            <Button variant="secondary" disabled={save.busy} onClick={() => setMode("view")}>
              {CANCEL_LABEL}
            </Button>
          </div>
        </form>
      ) : null}

      {mode === "confirm-stop" ? (
        <InlineConfirm
          question={invitation ? withdrawInvitationQuestion(name) : stopSharingQuestion(name)}
          confirmLabel={invitation ? WITHDRAW_LABEL : STOP_SHARING_LABEL}
          cancelLabel={invitation ? KEEP_INVITATION_LABEL : KEEP_SHARING_LABEL}
          busy={revoke.busy}
          onConfirm={() => void handleStop()}
          onCancel={() => setMode("view")}
        />
      ) : null}
      {revoke.error ? <ErrorMessage>{revoke.error}</ErrorMessage> : null}
      {mode === "view" && save.error && save.code !== EMAIL_NOT_VERIFIED ? <ErrorMessage>{save.error}</ErrorMessage> : null}

      {canOnlyStop && mode === "view" ? (
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={() => setMode("confirm-stop")} aria-label={`${STOP_SHARING_LABEL} with ${name}`}>
            {STOP_SHARING_LABEL}
          </Button>
        </div>
      ) : null}
      {live && mode === "view" ? (
        <div className="flex flex-wrap gap-2">
          {status === "needs_review" ? (
            <Button variant="secondary" loading={save.busy} onClick={() => void handleKeep()}>
              {KEEP_AS_IS_LABEL}
            </Button>
          ) : null}
          <Button variant="secondary" onClick={startEdit} aria-label={`${EDIT_GRANT_LABEL} sharing with ${name}`}>
            {EDIT_GRANT_LABEL}
          </Button>
          {invitation ? (
            <Button variant="ghost" onClick={() => setMode("confirm-stop")} aria-label={`${WITHDRAW_INVITATION_LABEL} to ${name}`}>
              {WITHDRAW_INVITATION_LABEL}
            </Button>
          ) : (
            <Button variant="ghost" onClick={() => setMode("confirm-stop")} aria-label={`${STOP_SHARING_LABEL} with ${name}`}>
              {STOP_SHARING_LABEL}
            </Button>
          )}
        </div>
      ) : null}
    </Card>
  );
}
