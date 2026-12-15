"use client";

import { useState } from "react";
import { Button, Card, ErrorMessage, Spinner } from "@/components/ui";
import { acceptGuardianLink, cancelGuardianLink, createGuardianInvite } from "@/lib/api/endpoints";
import { EMAIL_NOT_VERIFIED, EmailGateNotice } from "@/components/auth/EmailGateNotice";
import type { GuardianInviteCreated, GuardianLinkOut } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ACCEPT_LINK_LABEL,
  ADD_GUARDIAN_LABEL,
  CANCEL_LINK_LABEL,
  COOLING_OFF_NOTE,
  GUARDIAN_CODE_HEADING,
  GUARDIAN_CODE_STEPS,
  GUARDIAN_CODE_ONCE,
  GUARDIAN_EXPLAINER,
  GUARDIAN_INVITE_ERROR,
  GUARDIAN_LINK_ERROR,
  GUARDIAN_SECTION_HEADING,
  KEEP_LINK_LABEL,
  NO_GUARDIAN_MESSAGE,
  activeFromText,
  cancelLinkQuestion,
  codeValidUntil,
  linkEndedText,
  wantsToLinkText,
} from "@/lib/sharing/copy";
import { useGuardianLinks } from "@/lib/sharing/hooks";
import { GUARDIAN_LINK_STATUS_LABELS } from "@/lib/labels";
import { InlineConfirm, StatusPill } from "./SharingParts";

function LinkRow({ link, onChanged }: { link: GuardianLinkOut; onChanged: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const accept = useMutation(acceptGuardianLink, GUARDIAN_LINK_ERROR);
  const cancel = useMutation(cancelGuardianLink, GUARDIAN_LINK_ERROR);
  const live = link.status === "pending_acceptance" || link.status === "cooling_off" || link.status === "active";
  const headingId = `link-${link.id}`;

  async function handleAccept() {
    if (await accept.run(link.id)) onChanged();
  }

  async function handleCancel() {
    if (await cancel.run(link.id)) {
      setConfirming(false);
      onChanged();
    }
  }

  return (
    <Card as="li" className="flex flex-col gap-2" aria-labelledby={headingId} data-testid="guardian-link" data-status={link.status}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 id={headingId} className="font-semibold">
          {link.guardian_display_name}
        </h3>
        <StatusPill tone={link.status === "active" ? "active" : live ? "waiting" : "ended"}>
          {live ? GUARDIAN_LINK_STATUS_LABELS[link.status] : linkEndedText(link.ended_reason)}
        </StatusPill>
      </div>
      {link.status === "pending_acceptance" ? <p className="text-sm">{wantsToLinkText(link.guardian_display_name)}</p> : null}
      {link.status === "cooling_off" && link.active_from ? (
        <p className="text-sm" data-testid="cooling-off-status">
          <span className="font-semibold">{activeFromText(formatDateTime(link.active_from))}</span>. {COOLING_OFF_NOTE}
        </p>
      ) : null}
      {confirming ? (
        <InlineConfirm
          question={cancelLinkQuestion(link.guardian_display_name)}
          confirmLabel={CANCEL_LINK_LABEL}
          cancelLabel={KEEP_LINK_LABEL}
          busy={cancel.busy}
          onConfirm={() => void handleCancel()}
          onCancel={() => setConfirming(false)}
        />
      ) : null}
      {accept.code === EMAIL_NOT_VERIFIED ? (
        <EmailGateNotice />
      ) : accept.error ?? cancel.error ? (
        <ErrorMessage>{accept.error ?? cancel.error}</ErrorMessage>
      ) : null}
      {live && !confirming ? (
        <div className="flex flex-wrap gap-2">
          {link.status === "pending_acceptance" ? (
            <Button loading={accept.busy} onClick={() => void handleAccept()} aria-label={`${ACCEPT_LINK_LABEL} ${link.guardian_display_name} as your guardian`}>
              {ACCEPT_LINK_LABEL}
            </Button>
          ) : null}
          <Button variant="ghost" onClick={() => setConfirming(true)} aria-label={`${CANCEL_LINK_LABEL} with ${link.guardian_display_name}`}>
            {CANCEL_LINK_LABEL}
          </Button>
        </div>
      ) : null}
    </Card>
  );
}

/**
 * The minor's side of the guardian link (decision 4): make a one-time code, see who redeemed it
 * and accept, the 48-hour waiting period ("Active from ..."), and cancel at any step. Says plainly
 * that a guardian sees nothing unless the athlete shares a category with them.
 */
export function GuardianLinkSection({ onChanged }: { onChanged?: () => void }) {
  const links = useGuardianLinks(true);
  const invite = useMutation(createGuardianInvite, GUARDIAN_INVITE_ERROR);
  const [code, setCode] = useState<GuardianInviteCreated | null>(null);

  async function handleInvite() {
    const created = await invite.run();
    if (created) setCode(created);
  }

  function handleChanged() {
    links.reload();
    onChanged?.();
  }

  const items = links.data?.items ?? [];
  const live = items.filter((link) => link.status !== "cancelled" && link.status !== "ended");
  const past = items.filter((link) => link.status === "cancelled" || link.status === "ended");

  return (
    <section aria-labelledby="guardian-section-heading" className="flex flex-col gap-3" data-testid="guardian-link-section">
      <h2 id="guardian-section-heading" className="text-lg font-bold">
        {GUARDIAN_SECTION_HEADING}
      </h2>
      <p className="text-sm text-muted">{GUARDIAN_EXPLAINER}</p>
      {links.loading ? <Spinner label="Fetching your guardian links" /> : null}
      {links.error ? <ErrorMessage>{links.error}</ErrorMessage> : null}
      {links.data && live.length === 0 ? <p className="text-sm">{NO_GUARDIAN_MESSAGE}</p> : null}
      {live.length > 0 ? (
        <ul className="flex flex-col gap-2" aria-label="Guardian links">
          {live.map((link) => (
            <LinkRow key={link.id} link={link} onChanged={handleChanged} />
          ))}
        </ul>
      ) : null}

      {code ? (
        <div className="flex flex-col gap-2 rounded-card bg-accent-soft px-4 py-3" role="status" data-testid="guardian-code">
          <p className="text-xs font-semibold tracking-wide text-muted uppercase">{GUARDIAN_CODE_HEADING}</p>
          <p className="font-mono text-2xl font-bold tracking-widest select-all" data-testid="guardian-code-value">
            {code.code}
          </p>
          <p className="text-sm">
            {codeValidUntil(formatDateTime(code.expires_at))} {GUARDIAN_CODE_ONCE}
          </p>
          <ol className="list-decimal pl-5 text-sm" data-testid="guardian-code-steps">
            {GUARDIAN_CODE_STEPS.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </div>
      ) : null}
      {invite.code === EMAIL_NOT_VERIFIED ? <EmailGateNotice /> : invite.error ? <ErrorMessage>{invite.error}</ErrorMessage> : null}
      <div>
        <Button variant="secondary" loading={invite.busy} onClick={() => void handleInvite()}>
          {ADD_GUARDIAN_LABEL}
        </Button>
      </div>

      {past.length > 0 ? (
        <ul className="flex flex-col gap-2" aria-label="Earlier guardian links">
          {past.map((link) => (
            <LinkRow key={link.id} link={link} onChanged={handleChanged} />
          ))}
        </ul>
      ) : null}
    </section>
  );
}
