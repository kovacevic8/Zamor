"use client";

import { useRef, useState } from "react";
import { EMAIL_NOT_VERIFIED, EmailGateNotice } from "@/components/auth/EmailGateNotice";
import { Button, Card, ErrorMessage } from "@/components/ui";
import { acceptInvitation, declineInvitation } from "@/lib/api/endpoints";
import type { InvitationOut } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { toIsoDate } from "@/lib/load/week";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ACCEPT_INVITATION_LABEL,
  DECLINE_INVITATION_LABEL,
  INVITATIONS_HEADING,
  INVITATIONS_INTRO,
  INVITATION_ACCEPTED_MESSAGE,
  INVITATION_ACTION_ERROR,
  INVITATION_CHANGED_MESSAGE,
  INVITATION_DECLINED_MESSAGE,
  INVITATION_DIGEST_NOTE,
  INVITATION_DUPLICATE_MESSAGE,
  INVITATION_GONE_MESSAGE,
  KEEP_DECIDING_LABEL,
  declineInvitationQuestion,
  invitationText,
} from "@/lib/sharing/copy";
import { useInvitations } from "@/lib/sharing/hooks";
import { InlineConfirm } from "./SharingParts";

/** Maps the answer errors of `POST /sharing/invitations/{id}/accept|decline` to calm words. */
function describeAnswerError(status: number, code: string, message: string): string | null {
  // Accept "as seen": the athlete changed it after the list was read; it still waits, fetched again.
  // (`invalid_grant_state` with the same words: a backend from before the dedicated code.)
  if (status === 409 && (code === "invitation_changed" || (code === "invalid_grant_state" && message === INVITATION_CHANGED_MESSAGE))) {
    return INVITATION_CHANGED_MESSAGE;
  }
  if (status === 404 || (status === 409 && code === "invalid_grant_state")) return INVITATION_GONE_MESSAGE;
  if (status === 409 && code === "grant_exists") return INVITATION_DUPLICATE_MESSAGE;
  return null;
}

function InvitationCard({
  invitation,
  hydrated,
  onAnswered,
  onChanged,
}: {
  invitation: InvitationOut;
  hydrated: boolean;
  onAnswered: (id: string, message: string) => void;
  onChanged: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const outcome = useRef<"gone" | "changed" | null>(null);
  const describe = (status: number, code: string, error: { message: string }) => {
    const message = describeAnswerError(status, code, error.message);
    outcome.current = message === INVITATION_GONE_MESSAGE ? "gone" : message === INVITATION_CHANGED_MESSAGE ? "changed" : null;
    return message;
  };
  const accept = useMutation(acceptInvitation, INVITATION_ACTION_ERROR, describe);
  const decline = useMutation(declineInvitation, INVITATION_ACTION_ERROR, describe);
  const name = invitation.owner_display_name;
  const headingId = `invitation-${invitation.id}`;
  const until = hydrated ? formatDate(toIsoDate(new Date(invitation.ends_at))) : "";

  async function answer(kind: "accept" | "decline") {
    outcome.current = null;
    const other = kind === "accept" ? decline : accept;
    other.clearError();
    // Accept repeats what this card shows, so the athlete can't widen it in between unseen.
    const result =
      kind === "accept"
        ? await accept.run(invitation.id, { role: invitation.role, categories: invitation.categories, digest: invitation.digest, ends_at: invitation.ends_at })
        : await decline.run(invitation.id);
    if (result) {
      onAnswered(invitation.id, kind === "accept" ? INVITATION_ACCEPTED_MESSAGE : INVITATION_DECLINED_MESSAGE);
    } else if (outcome.current === "gone") {
      // Withdrawn, expired or already answered: say so where the list is, and fetch it again.
      onAnswered(invitation.id, INVITATION_GONE_MESSAGE);
    } else if (outcome.current === "changed") {
      // The card stays with its message; the list is fetched again so it shows the new version.
      setConfirming(false);
      onChanged();
    }
  }

  const error = accept.error ?? decline.error;
  const gated = accept.code === EMAIL_NOT_VERIFIED || decline.code === EMAIL_NOT_VERIFIED;
  return (
    <Card as="li" className="flex flex-col gap-3" aria-labelledby={headingId} data-testid="invitation">
      <h3 id={headingId} className="font-semibold">
        {name}
      </h3>
      <p className="text-sm" data-testid="invitation-text">
        {invitationText(name, invitation.role, invitation.categories, until)}
      </p>
      {invitation.digest ? <p className="text-sm text-muted">{INVITATION_DIGEST_NOTE}</p> : null}
      {confirming ? (
        <InlineConfirm
          question={declineInvitationQuestion(name)}
          confirmLabel={DECLINE_INVITATION_LABEL}
          cancelLabel={KEEP_DECIDING_LABEL}
          busy={decline.busy}
          onConfirm={() => void answer("decline")}
          onCancel={() => setConfirming(false)}
        />
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button loading={accept.busy} onClick={() => void answer("accept")} aria-label={`${ACCEPT_INVITATION_LABEL} ${name}'s invitation`}>
            {ACCEPT_INVITATION_LABEL}
          </Button>
          <Button
            variant="secondary"
            disabled={accept.busy}
            onClick={() => {
              accept.clearError();
              setConfirming(true);
            }}
            aria-label={`${DECLINE_INVITATION_LABEL} ${name}'s invitation`}
          >
            {DECLINE_INVITATION_LABEL}
          </Button>
        </div>
      )}
      {gated ? <EmailGateNotice /> : error ? <ErrorMessage>{error}</ErrorMessage> : null}
    </Card>
  );
}

/**
 * Invitations (top of `/shared`, launch final L3): athletes who would like to share with the
 * caller, each with what and until when, to accept or decline (decline asks first). Nothing is
 * shown when there are none. After accepting, the shared list is fetched again; the athlete
 * appears there once sharing is active, which may need a guardian's approval first, so the
 * words never say which (that would reveal that the athlete is under 18). An unconfirmed email
 * sees the confirm-email notice instead (the API answers `403 email_not_verified`).
 */
export function InvitationsSection({ hydrated, onAccepted }: { hydrated: boolean; onAccepted: () => void }) {
  const invitations = useInvitations();
  const [answered, setAnswered] = useState<readonly string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const result = invitations.data;
  const gated = result?.gated === true;
  const items = result && !result.gated ? result.data.items.filter((item) => !answered.includes(item.id)) : [];

  function handleAnswered(id: string, message: string) {
    setAnswered((current) => [...current, id]);
    setNotice(message);
    invitations.reload();
    if (message === INVITATION_ACCEPTED_MESSAGE) onAccepted();
  }

  const visible = gated || items.length > 0 || invitations.error !== null;
  return (
    <>
      <div role="status" className="empty:hidden">
        {notice ? (
          <p className="rounded-card bg-primary-soft px-3 py-2 text-sm font-semibold" data-testid="invitation-notice">
            {notice}
          </p>
        ) : null}
      </div>
      {visible ? (
        <section aria-labelledby="invitations-heading" className="flex flex-col gap-3" data-testid="invitations">
          <h2 id="invitations-heading" className="text-lg font-bold">
            {INVITATIONS_HEADING}
          </h2>
          {gated ? (
            <EmailGateNotice />
          ) : invitations.error ? (
            <div className="flex flex-col gap-2">
              <ErrorMessage>{invitations.error}</ErrorMessage>
              <div>
                <Button variant="secondary" onClick={invitations.reload}>
                  Try again
                </Button>
              </div>
            </div>
          ) : items.length > 0 ? (
            <>
              <p className="text-sm text-muted">{INVITATIONS_INTRO}</p>
              <ul className="flex flex-col gap-3" aria-label={INVITATIONS_HEADING}>
                {items.map((invitation) => (
                  <InvitationCard
                    key={invitation.id}
                    invitation={invitation}
                    hydrated={hydrated}
                    onAnswered={handleAnswered}
                    onChanged={invitations.reload}
                  />
                ))}
              </ul>
            </>
          ) : null}
        </section>
      ) : null}
    </>
  );
}
