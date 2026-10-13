"use client";

import { Button, Spinner } from "@/components/ui";
import { NETWORK_ERROR_MESSAGE } from "@/lib/api/client";
import { verifyEmail } from "@/lib/api/endpoints";
import {
  CONTINUE_LABEL,
  LINK_INVALID_TEXT,
  LINK_INVALID_TITLE,
  VERIFY_ASK_NEW,
  VERIFY_BUTTON,
  VERIFY_CHECKING,
  VERIFY_DONE_TEXT,
  VERIFY_DONE_TITLE,
  VERIFY_INTRO,
  VERIFY_TITLE,
} from "@/lib/auth/copy";
import { LinkResult } from "./LinkResult";
import { useEmailLinkAction } from "./useEmailLink";

/**
 * `/verify-email#token=...` (docs/API.md "Email links"): confirms the account's email when the
 * athlete taps "Confirm my email" (never on open: mail scanners can run page scripts). Works
 * signed in or out. Any unusable link (unknown, expired, used, missing) gets one answer and the
 * way to ask for a new link (Settings on /you, which signs in first when needed).
 */
export function VerifyEmailScreen() {
  const { state, confirm } = useEmailLinkAction((token) => verifyEmail({ token }));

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
      <LinkResult title={VERIFY_TITLE} testId="verify-ready">
        <p>{VERIFY_INTRO}</p>
        <div className="mt-4">
          <Button loading={working} onClick={confirm}>
            {VERIFY_BUTTON}
          </Button>
        </div>
        {working ? (
          <p role="status" className="sr-only">
            {VERIFY_CHECKING}
          </p>
        ) : null}
      </LinkResult>
    );
  }
  if (state.kind === "done") {
    return (
      <LinkResult title={VERIFY_DONE_TITLE} action={{ href: "/today", label: CONTINUE_LABEL }} testId="verify-done">
        <p>{VERIFY_DONE_TEXT}</p>
      </LinkResult>
    );
  }
  if (state.code === "network_error") {
    return (
      <LinkResult title={VERIFY_TITLE} tone="error" testId="verify-failed">
        <p>{NETWORK_ERROR_MESSAGE}</p>
      </LinkResult>
    );
  }
  return (
    <LinkResult title={LINK_INVALID_TITLE} tone="error" action={{ href: "/you#account", label: VERIFY_ASK_NEW }} testId="verify-failed">
      <p>{LINK_INVALID_TEXT}</p>
    </LinkResult>
  );
}
