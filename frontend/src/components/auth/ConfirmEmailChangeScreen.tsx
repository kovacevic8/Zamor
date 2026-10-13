"use client";

import { Button, Spinner } from "@/components/ui";
import { NETWORK_ERROR_MESSAGE } from "@/lib/api/client";
import { confirmEmailChange } from "@/lib/api/endpoints";
import {
  CONFIRM_CHANGE_BUTTON,
  CONFIRM_CHANGE_CHECKING,
  CONFIRM_CHANGE_DONE_TEXT,
  CONFIRM_CHANGE_DONE_TITLE,
  CONFIRM_CHANGE_INTRO,
  CONFIRM_CHANGE_TAKEN,
  CONFIRM_CHANGE_TITLE,
  GO_TO_ACCOUNT,
  LINK_INVALID_TEXT,
  LINK_INVALID_TITLE,
} from "@/lib/auth/copy";
import { LinkResult } from "./LinkResult";
import { useEmailLinkAction } from "./useEmailLink";

const ACCOUNT = { href: "/you#account", label: GO_TO_ACCOUNT };

/**
 * `/confirm-email-change#token=...`: makes the new address the account's email when the athlete
 * taps "Confirm new email" (never on open). `409 email_taken` (another account took it
 * meanwhile; the link stays unused) and any unusable link each get their own plain answer.
 */
export function ConfirmEmailChangeScreen() {
  const { state, confirm } = useEmailLinkAction((token) => confirmEmailChange({ token }));

  if (state.kind === "reading") {
    return (
      <div className="flex justify-center py-6">
        <Spinner label="Opening your link" />
      </div>
    );
  }
  if (state.kind === "ready" || state.kind === "working") {
    const working = state.kind === "working";
    return (
      <LinkResult title={CONFIRM_CHANGE_TITLE} testId="change-ready">
        <p>{CONFIRM_CHANGE_INTRO}</p>
        <div className="mt-4">
          <Button loading={working} onClick={confirm}>
            {CONFIRM_CHANGE_BUTTON}
          </Button>
        </div>
        {working ? (
          <p role="status" className="sr-only">
            {CONFIRM_CHANGE_CHECKING}
          </p>
        ) : null}
      </LinkResult>
    );
  }
  if (state.kind === "done") {
    return (
      <LinkResult title={CONFIRM_CHANGE_DONE_TITLE} action={ACCOUNT} testId="change-done">
        <p>{CONFIRM_CHANGE_DONE_TEXT}</p>
      </LinkResult>
    );
  }
  if (state.code === "email_taken") {
    return (
      <LinkResult title={CONFIRM_CHANGE_TITLE} tone="error" action={ACCOUNT} testId="change-failed">
        <p>{CONFIRM_CHANGE_TAKEN}</p>
      </LinkResult>
    );
  }
  if (state.code === "network_error") {
    return (
      <LinkResult title={CONFIRM_CHANGE_TITLE} tone="error" testId="change-failed">
        <p>{NETWORK_ERROR_MESSAGE}</p>
      </LinkResult>
    );
  }
  return (
    <LinkResult title={LINK_INVALID_TITLE} tone="error" action={ACCOUNT} testId="change-failed">
      <p>{LINK_INVALID_TEXT}</p>
    </LinkResult>
  );
}
